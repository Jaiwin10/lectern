"""Word and PowerPoint files that teachers can edit.

Uses the same parser, equations and diagrams as the PDFs, so a lesson looks alike everywhere.
"""

from __future__ import annotations

import re
from io import BytesIO
from typing import Any

import numpy as np
import pypdfium2 as pdfium
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from latex2mathml.converter import convert as to_mathml
from mathml2omml import convert as to_omml
from pptx import Presentation
from pptx.dml.color import RGBColor as SlideColour
from PIL import Image as Pil
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches
from pptx.util import Pt as SlidePt
from reportlab.pdfgen.canvas import Canvas

from .db import clean
from . import pdf_art as art
from .export import references_md
from .locale_data import RIGHT_TO_LEFT
from .pdf import _for_teacher
from .pdf_media import diagram, diagram_lines, equation, fetch
from .pdf_text import _MARK, CITE, Node, displayed, parse, tidy
from .pdf_words import words
from .scan import PDFIUM
from .timing import estimate

RED, INK, SOFT = "8A0B1F", "1B0C0F", "64505A"
TINT, CODE_TINT = "FBE7E4", "F5EEED"
FONT, MONO = "Calibri", "Consolas"
# Faces that come with Word and have these letters, so nothing has to be installed.
SCRIPT_FONTS = {"hi": "Nirmala UI", "ar": "Arial", "zh": "Microsoft YaHei"}
_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
TEXT_WIDTH_CM = 17.0
MATH_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def diagram_png(source: str, width: float = 460) -> tuple[bytes, float, float] | None:
    """(PNG, width, height in points) for a Mermaid diagram, or None if it can't be drawn."""
    flow = diagram(source)
    if flow is None:
        return None
    w, h = flow.wrap(width, 700)
    if w <= 0 or h <= 0:
        return None
    page = BytesIO()
    c = Canvas(page, pagesize=(w + 12, h + 12))
    flow.drawOn(c, 6, 6)
    c.save()
    with PDFIUM:
        doc = pdfium.PdfDocument(page.getvalue())
        image = doc[0].render(scale=3).to_pil()
        doc.close()
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue(), w + 12, h + 12


# ---------------------------------------------------------------- Word

def _shade(element: Any, colour: str) -> None:
    shd = OxmlElement("w:shd")
    for key, value in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", colour)):
        shd.set(qn(key), value)
    element.append(shd)


# Only these become editable equations. Others look right in Word but wrong in LibreOffice, which reads
# "|" as "or" and breaks on unmatched brackets, so P(A|B) would become P(A or B). Those stay pictures.
_SAFE_COMMANDS = set("""frac dfrac tfrac times cdot div pm sqrt text mathrm mathbf left right quad qquad
    alpha beta gamma delta epsilon varepsilon theta lambda mu nu pi rho sigma tau phi omega Delta Gamma Theta Lambda Sigma Phi Omega
    sin cos tan log ln exp sum int infty approx neq ne leq le geq ge to rightarrow circ degree angle""".split())


def _editable(latex: str) -> bool:
    if re.search(r"[|\[\]&]|\\[{}|]|\\\\|\\(?:left|right)\s*[^()]", latex) or latex.count("(") != latex.count(")"):
        return False
    return set(re.findall(r"\\([A-Za-z]+)", latex)) <= _SAFE_COMMANDS and not re.search(r"(^|[({=,+\s])[_^]", latex)


def word_equation(latex: str) -> Any | None:
    """A real Word equation that teachers can edit, or None if a picture is safer.

    Matrices and case brackets can't be drawn as pictures, and convert well, so they are kept too.
    """
    grid = re.search(r"\\begin\{(?:[pbv]?matrix|cases)\}", latex) and "|" not in latex
    if not _editable(latex) and not grid:
        return None
    try:
        omml = to_omml(to_mathml(latex))
        return parse_xml(omml.replace("<m:oMath>", f'<m:oMath xmlns:m="{MATH_NS}">', 1) if "xmlns:m=" not in omml else omml)
    except Exception:  # the converters raise many kinds of error for LaTeX they don't know
        return None


class _Word:
    def __init__(self, title: str, lang: str, student: bool) -> None:
        self.doc = Document()
        self.student, self.lang = student, lang
        font = SCRIPT_FONTS.get(lang, FONT)
        self.sources: dict[str, str] = {}
        page = self.doc.sections[0]
        page.page_width, page.page_height = Cm(21), Cm(29.7)
        page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Cm(2)
        self.doc.core_properties.title = title
        self.doc.core_properties.author = "Lectern"
        for name, size, colour, bold in (
            ("Normal", 11, INK, False), ("Title", 26, RED, True), ("Heading 1", 16, RED, True), ("Heading 2", 13, INK, True), ("Heading 3", 11.5, INK, True),
        ):
            style = self.doc.styles[name]
            style.font.name, style.font.size, style.font.bold, style.font.color.rgb = font, Pt(size), bold, RGBColor.from_string(colour)
            fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
            for key in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                fonts.attrib.pop(qn(key), None)
            for key in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                fonts.set(qn(key), font)
        normal = self.doc.styles["Normal"]
        normal.paragraph_format.space_after, normal.paragraph_format.line_spacing = Pt(7), 1.12
        language = OxmlElement("w:lang")
        language.set(qn("w:val"), lang)
        normal.element.get_or_add_rPr().append(language)

    # ---- inline text

    def _text(self, p: Any, text: str, bold: bool, italic: bool, code: bool = False) -> None:
        at = 0
        for m in _MARK.finditer(text):
            self._words(p, text[at:m.start()], bold, italic, code)
            latex = bytes.fromhex(m.group(2)).decode()
            native = word_equation(latex)
            made = None if native is not None else equation(latex, 11)
            if native is not None:
                p._p.append(native)
            elif made:
                png, w, h, depth = made
                run = p.add_run()
                run.add_picture(BytesIO(png), width=Pt(w), height=Pt(h))
                if depth:  # sit on the line of text
                    drop = OxmlElement("w:position")
                    drop.set(qn("w:val"), str(-round(depth * 2)))
                    run._r.get_or_add_rPr().append(drop)
                run._r.xpath(".//wp:docPr")[0].set("descr", latex)
                for side in ("distT", "distB", "distL", "distR"):
                    run._r.xpath(".//wp:inline")[0].set(side, "0")
            else:
                self._words(p, latex, bold, True, code)
            at = m.end()
        self._words(p, text[at:], bold, italic, code)

    def _words(self, p: Any, text: str, bold: bool, italic: bool, code: bool) -> None:
        if not text:
            return
        for i, part in enumerate(CITE.split(text) if not code else [text]):
            if not part:
                continue
            if i % 2:
                run = p.add_run(part)
                run.font.superscript, run.font.color.rgb = True, RGBColor.from_string(RED)
                continue
            run = p.add_run(part if code else tidy(part))
            run.bold, run.italic = bold or None, italic or None
            if code:
                run.font.name, run.font.size = MONO, Pt(9.5)

    def _link(self, p: Any, node: Node) -> None:
        url = node.attrs.get("href", "")
        if not url.startswith(("https://", "http://")):
            return self.inline(p, node.kids)
        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"), self.doc.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True))
        run = p.add_run(node.text())
        run.font.color.rgb, run.font.underline = RGBColor.from_string(RED), True
        link.append(run._r)
        p._p.append(link)

    def inline(self, p: Any, kids: list, bold: bool = False, italic: bool = False) -> None:
        for k in kids:
            if isinstance(k, str):
                self._text(p, k.replace("\n", " "), bold, italic)
            elif k.tag == "strong":
                self.inline(p, k.kids, True, italic)
            elif k.tag == "em":
                self.inline(p, k.kids, bold, True)
            elif k.tag == "code":
                self._text(p, k.text(), bold, italic, True)
            elif k.tag == "a":
                self._link(p, k)
            elif k.tag == "br":
                p.add_run().add_break()
            elif k.tag == "img":
                self.picture(k)
            elif k.tag not in ("ul", "ol", "p", "pre", "table", "blockquote"):
                self.inline(p, k.kids, bold, italic)

    # ---- blocks

    def picture(self, node: Node) -> None:
        data = fetch(node.attrs.get("src", ""))
        if not data:
            return
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        try:
            shape = p.add_run().add_picture(BytesIO(data), width=Cm(11))
        except Exception:  # a format Word can't hold, such as SVG
            p._p.getparent().remove(p._p)
            return
        shape._inline.docPr.set("descr", node.attrs.get("alt", ""))

    def _image(self, png: bytes, width: float, alt: str) -> None:
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        shape = p.add_run().add_picture(BytesIO(png), width=min(Pt(width), Cm(TEXT_WIDTH_CM)))
        shape._inline.docPr.set("descr", alt)

    def _numbering(self) -> int:
        """A fresh numbered list, so each one starts at 1."""
        numbering = self.doc.part.numbering_part.element
        style = self.doc.styles["List Number"].element.pPr.numPr.numId.val
        abstract = next(n for n in numbering.num_lst if n.numId == style).abstractNumId.val
        num = numbering.add_num(abstract)
        num.add_lvlOverride(ilvl=0).add_startOverride(1)
        return num.numId

    def items(self, node: Node, depth: int = 0) -> None:
        ordered = node.tag == "ol"
        number = self._numbering() if ordered else None
        start = node.attrs.get("start", "1")
        for item in (k for k in node.blocks() if k.tag == "li"):
            style = "List Number" if ordered else "List Bullet"
            p = self.doc.add_paragraph(style=style)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.left_indent = Cm(0.63 + 0.63 * (depth + 1))
            if ordered:
                p._p.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val = number
                p._p.pPr.numPr.get_or_add_ilvl().val = 0
                if start != "1":
                    num = next(n for n in self.doc.part.numbering_part.element.num_lst if n.numId == number)
                    num.xpath("./w:lvlOverride/w:startOverride")[0].set(qn("w:val"), start)
            lead = [k for k in item.kids if isinstance(k, str) or k.tag not in ("ul", "ol", "p", "pre", "table", "blockquote")]
            paragraphs = [k for k in item.blocks() if k.tag == "p"]
            self.inline(p, paragraphs[0].kids if paragraphs and not "".join(x if isinstance(x, str) else x.text() for x in lead).strip() else lead)
            for k in item.blocks():
                if k.tag in ("ul", "ol"):
                    self.items(k, depth + 1)
                elif k.tag in ("pre", "table", "blockquote") or (k.tag == "p" and k is not (paragraphs or [None])[0]):
                    self.block(k)

    def table(self, node: Node) -> None:
        rows = [[c for c in r.blocks() if c.tag in ("th", "td")] for part in node.blocks() for r in part.blocks() if r.tag == "tr"]
        if not rows:
            return
        across = max(len(r) for r in rows)
        table = self.doc.add_table(rows=len(rows), cols=across, style="Table Grid")
        for i, row in enumerate(rows):
            for j, cell in enumerate(row):
                target = table.cell(i, j)
                p = target.paragraphs[0]
                p.paragraph_format.space_after = Pt(2)
                self.inline(p, cell.kids, bold=cell.tag == "th")
                if cell.tag == "th":
                    _shade(target._tc.get_or_add_tcPr(), TINT)
        if rows[0] and rows[0][0].tag == "th":
            header = OxmlElement("w:tblHeader")  # repeats on every page
            table.rows[0]._tr.get_or_add_trPr().append(header)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def code(self, node: Node) -> None:
        inner = next((k for k in node.blocks() if k.tag == "code"), node)
        text = inner.text().rstrip("\n")
        if "language-mermaid" in inner.attrs.get("class", ""):
            drawn = diagram_png(text)
            if drawn:
                return self._image(drawn[0], drawn[1], "; ".join(diagram_lines(text)))
            for line in diagram_lines(text):
                self.doc.add_paragraph(line, style="List Bullet")
            return None
        p = self.doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.0
        _shade(p._p.get_or_add_pPr(), CODE_TINT)
        for i, line in enumerate(text.split("\n")):
            run = p.add_run(line)
            run.font.name, run.font.size = MONO, Pt(9.5)
            if i < text.count("\n"):
                run.add_break()

    def block(self, node: Node) -> None:
        if node.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            deep = int(node.tag[1])
            p = self.doc.add_heading(level=0 if deep == 1 else min(deep - 1, 3))
            self.inline(p, node.kids)
        elif node.tag == "p":
            latex = displayed(node.text())
            native = word_equation(latex) if latex else None
            if native is not None:
                p = self.doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                whole = OxmlElement("m:oMathPara")
                whole.append(native)
                p._p.append(whole)
                return
            made = equation(latex, 13) if latex else None
            if made:
                self._image(made[0], made[1], latex)
                return
            if all(isinstance(k, Node) and k.tag == "img" or isinstance(k, str) and not k.strip() for k in node.kids) and node.blocks():
                for k in node.blocks():
                    self.picture(k)
                return
            self.inline(self.doc.add_paragraph(), node.kids)
        elif node.tag in ("ul", "ol"):
            self.items(node)
        elif node.tag == "table":
            self.table(node)
        elif node.tag == "pre":
            self.code(node)
        elif node.tag == "blockquote":
            if self.student and _for_teacher(node):
                return
            for k in node.blocks():
                p = self.doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(0.5)
                _shade(p._p.get_or_add_pPr(), TINT)
                self.inline(p, k.kids)

    def _right_to_left(self) -> None:
        """Turn paragraphs, tables and Arabic words round. Words from other scripts keep their direction."""
        p_pr = self.doc.styles["Normal"].element.get_or_add_pPr()  # every other style builds on this one
        later = [e for e in p_pr if e.tag in {qn(f"w:{t}") for t in ("spacing", "ind", "jc", "outlineLvl")}]
        bidi = OxmlElement("w:bidi")
        later[0].addprevious(bidi) if later else p_pr.append(bidi)
        for run in self.doc.element.body.iter(qn("w:r")):
            if not _ARABIC.search("".join(t.text or "" for t in run.iter(qn("w:t")))):
                continue
            r_pr = run.get_or_add_rPr()
            for plain, complex_ in (("w:b", "w:bCs"), ("w:i", "w:iCs")):
                found = r_pr.find(qn(plain))
                if found is not None:
                    found.addnext(OxmlElement(complex_))
            r_pr.append(OxmlElement("w:rtl"))
        for table in self.doc.element.body.iter(qn("w:tblPr")):
            style = table.find(qn("w:tblStyle"))
            mark = OxmlElement("w:bidiVisual")
            style.addnext(mark) if style is not None else table.insert(0, mark)

    def save(self) -> bytes:
        if self.lang in RIGHT_TO_LEFT:
            self._right_to_left()
        out = BytesIO()
        self.doc.save(out)
        return out.getvalue()


def docx(lesson: dict[str, Any], text: str | None = None, *, student: bool = False, sources: bool = True) -> bytes:
    """A Word file of the lesson, or of `text` made from it. `student` leaves out notes meant for the teacher."""
    text = clean(text if text is not None else lesson["content"])
    if sources and CITE.search(text):
        text = text.rstrip() + "\n\n" + references_md({**lesson, "content": text})
    word = _Word(lesson["title"], lesson.get("language") or "en", student)
    for node in parse(text).kids:
        if isinstance(node, Node):
            word.block(node)
    return word.save()


# ---------------------------------------------------------------- PowerPoint

WIDE, TALL = Inches(13.333), Inches(7.5)
EDGE = Inches(0.8)


def _place(shape: Any, left: int, top: int, width: int, height: int) -> None:
    shape.left, shape.top, shape.width, shape.height = Emu(left), Emu(top), Emu(width), Emu(height)


def _fit(slide: Any, png: bytes, w: float, h: float, left: int, top: int, width: int, height: int, alt: str, grow: float = 3.0) -> None:
    """Put a picture in the middle of an area, as large as fits."""
    scale = min(width / SlidePt(w), height / SlidePt(h), grow)
    pw, ph = int(SlidePt(w) * scale), int(SlidePt(h) * scale)
    pic = slide.shapes.add_picture(BytesIO(png), Emu(left + (width - pw) // 2), Emu(top + (height - ph) // 2), Emu(pw), Emu(ph))
    pic._element.nvPicPr.cNvPr.set("descr", alt)


def _write(paragraph: Any, text: str, size: float, colour: str, lang: str, bold: bool = False) -> None:
    """Text in a face that has its letters, from the side where the language starts."""
    run = paragraph.add_run()
    run.text = tidy(text)
    font = run.font
    font.size, font.bold, font.name, font.color.rgb = SlidePt(size), bold, SCRIPT_FONTS.get(lang, FONT), SlideColour.from_string(colour)
    r_pr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        face = OxmlElement(tag)
        face.set("typeface", SCRIPT_FONTS.get(lang, FONT))
        r_pr.append(face)
    rtl = lang in RIGHT_TO_LEFT
    paragraph.alignment = PP_ALIGN.RIGHT if rtl else PP_ALIGN.LEFT
    if rtl:
        paragraph._p.get_or_add_pPr().set("rtl", "1")


def _title(shape: Any, text: str, size: int, colour: str, lang: str, bold: bool = True, anchor: Any = MSO_ANCHOR.MIDDLE) -> None:
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap, frame.vertical_anchor = True, anchor
    frame.margin_left = frame.margin_right = 0
    _write(frame.paragraphs[0], text, size, colour, lang, bold)


def _glass(where: list, key: str, rtl: bool) -> bytes:
    """The site's fluted red glass, darker on the side where the words go so white text always reads."""
    image = Pil.open(BytesIO(art.glass(1280, 720, key, where, rib=26))).convert("RGB")
    shade = np.clip(np.linspace(0.52, 1.35, 1280), 0, 1)
    dark = np.asarray(image, dtype=np.float32) * (shade[::-1] if rtl else shade)[None, :, None]
    image = Pil.fromarray(dark.astype(np.uint8))
    out = BytesIO()
    image.save(out, "JPEG", quality=88)
    return out.getvalue()


def _behind(slide: Any, picture: bytes, left: int, top: int, width: int, height: int) -> None:
    """A decorative picture under everything else, hidden from screen readers."""
    pic = slide.shapes.add_picture(BytesIO(picture), Emu(left), Emu(top), Emu(width), Emu(height))
    pic._element.nvPicPr.cNvPr.set("descr", "")
    pic.name = "Background"
    tree = slide.shapes._spTree
    tree.remove(pic._element)
    tree.insert(2, pic._element)


def _bubble(slide: Any, number: int, left: int, top: int, size: int) -> None:
    """The slide's number in a glass bubble."""
    ball = BytesIO()
    art.ball(220, True).save(ball, "PNG")
    ball.seek(0)
    slide.shapes.add_picture(ball, Emu(left), Emu(top), Emu(size), Emu(size))._element.nvPicPr.cNvPr.set("descr", "")
    box = slide.shapes.add_textbox(Emu(left), Emu(top), Emu(size), Emu(size))
    frame = box.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    _write(frame.paragraphs[0], str(number), 17, "FFFFFF", "en", True)
    frame.paragraphs[0].alignment = PP_ALIGN.CENTER


def _marker(paragraph: Any, rtl: bool) -> None:
    """A red dot before the line, with the text hanging beside it."""
    p_pr = paragraph._p.get_or_add_pPr()
    indent = int(Inches(0.42))
    p_pr.set("marR" if rtl else "marL", str(indent))
    p_pr.set("indent", str(-indent))
    for old in p_pr.findall(qn_a("buNone")) + p_pr.findall(qn_a("buChar")):
        p_pr.remove(old)
    colour = parse_xml(f'<a:buClr xmlns:a="{DRAWING}"><a:srgbClr val="{RED}"/></a:buClr>')
    dot = parse_xml(f'<a:buChar xmlns:a="{DRAWING}" char="●"/>')
    size = parse_xml(f'<a:buSzPct xmlns:a="{DRAWING}" val="70000"/>')
    p_pr.extend([colour, size, dot])


DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"


def qn_a(tag: str) -> str:
    return f"{{{DRAWING}}}{tag}"


def pptx(lesson: dict[str, Any], slides: list[dict[str, Any]]) -> bytes:
    """Slides with real title and text boxes, so they can be edited, and the teacher's words in the notes."""
    slides = clean(slides)
    lang = lesson.get("language") or "en"
    rtl = lang in RIGHT_TO_LEFT
    deck = Presentation()
    deck.slide_width, deck.slide_height = WIDE, TALL
    deck.core_properties.title, deck.core_properties.author = lesson["title"], "Lectern"
    inner = int(WIDE - 2 * EDGE)

    # The cover: the lesson's sections as bubbles, sized by their minutes, as on the PDF.
    timed = [s["planned"] for s in estimate(lesson["content"], lesson.get("minutes") or 45, lesson.get("plan"))["sections"] if s["planned"]]
    side = (40, 40, 620, 680) if rtl else (660, 40, 1240, 680)
    where = art.pack(timed or [1], *side, lesson["title"])
    cover = deck.slides.add_slide(deck.slide_layouts[0])
    _behind(cover, _glass(where, lesson["title"], rtl), 0, 0, int(WIDE), int(TALL))
    half, left = int(Inches(5.6)), int(WIDE - EDGE - Inches(5.6)) if rtl else int(EDGE)
    _place(cover.shapes.title, left, int(Inches(1.5)), half, int(Inches(3.0)))
    _title(cover.shapes.title, lesson["title"], 54 if len(lesson["title"]) < 26 else 44 if len(lesson["title"]) < 46 else 34, "FFFFFF", lang, anchor=MSO_ANCHOR.BOTTOM)
    _place(cover.placeholders[1], left, int(Inches(4.75)), half, int(Inches(1.9)))
    _title(cover.placeholders[1], lesson["objective"], 20, "FBE7E4", lang, False, MSO_ANCHOR.TOP)

    calm = _glass([], lesson["title"] + "q", rtl)
    strip = int(Inches(0.3))
    for number, s in enumerate(slides, 1):
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        bullets, body = s["bullets"], slide.placeholders[1]
        visual = None
        if s.get("diagram"):
            drawn = diagram_png(s["diagram"])
            visual = drawn and (*drawn, "; ".join(diagram_lines(s["diagram"])))
        elif s.get("equation"):
            made = equation(s["equation"], 30)
            visual = made and (made[0], made[1], made[2], s["equation"])
        question = s["title"].rstrip().endswith(("?", "？", "؟"))
        bubble = int(Inches(0.72))
        if question and not visual and len(bullets) < 2:
            # A question gets the whole wall, so the class looks at it and not at a list.
            _behind(slide, calm, 0, 0, int(WIDE), int(TALL))
            _bubble(slide, number, int(EDGE) if rtl else int(WIDE - EDGE - bubble), int(Inches(0.5)), bubble)
            across = int(inner * 0.86)
            _place(slide.shapes.title, int(WIDE - EDGE) - across if rtl else int(EDGE), int(Inches(1.7)), across, int(Inches(3.3)))
            _title(slide.shapes.title, s["title"], 60 if len(s["title"]) < 48 else 48, "FFFFFF", lang, anchor=MSO_ANCHOR.BOTTOM)
            if bullets:
                _place(body, int(WIDE - EDGE) - across if rtl else int(EDGE), int(Inches(5.25)), across, int(Inches(1.3)))
                _title(body, bullets[0], 28, "FBE7E4", lang, False, MSO_ANCHOR.TOP)
                p_pr = body.text_frame.paragraphs[0]._p.get_or_add_pPr()
                p_pr.set("marL", "0")
                p_pr.set("indent", "0")
                p_pr.append(parse_xml(f'<a:buNone xmlns:a="{DRAWING}"/>'))
            else:
                body._element.getparent().remove(body._element)
        else:
            _behind(slide, calm, int(WIDE) - strip if rtl else 0, 0, strip, int(TALL))
            slide.shapes._spTree[2].blipFill.insert(1, parse_xml(f'<a:srcRect xmlns:a="{DRAWING}" l="30000" r="66000"/>'))
            _bubble(slide, number, int(EDGE) if rtl else int(WIDE - EDGE - bubble), int(Inches(0.62)), bubble)
            room_for_title = inner - bubble - int(Inches(0.4))
            _place(slide.shapes.title, int(WIDE) - int(EDGE) - room_for_title if rtl else int(EDGE), int(Inches(0.5)), room_for_title, int(Inches(1.35)))
            _title(slide.shapes.title, s["title"], 46 if len(s["title"]) < 40 else 38 if len(s["title"]) < 66 else 32, RED, lang)
            _content(slide, body, bullets, visual, inner, lang, not s.get("diagram"))
        if s.get("notes"):
            slide.notes_slide.notes_text_frame.text = s["notes"]
    _sources(deck, lesson, inner)
    out = BytesIO()
    deck.save(out)
    return out.getvalue()


def _content(slide: Any, body: Any, bullets: list[str], visual: Any, inner: int, lang: str, on_tint: bool) -> None:
    rtl = lang in RIGHT_TO_LEFT
    top, room = int(Inches(2.2)), int(Inches(4.6))
    # A wide picture goes under the text; a tall or square one goes beside it.
    wide = bool(visual) and visual[1] > 2.2 * visual[2]
    beside = bool(visual) and bool(bullets) and not wide
    text_width = int(inner * 0.47) if beside else inner
    text_height = int(Inches(0.7) * len(bullets) + Inches(0.2)) if wide else room
    if bullets:
        _place(body, int(EDGE) + (inner - text_width if rtl else 0), top, text_width, text_height)
        frame = body.text_frame
        frame.clear()
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = 0
        # Few short lines are set large, so they can be read from the back row.
        size = 38 if not beside and not wide and max(map(len, bullets)) < 52 and len(bullets) < 5 else 30 if not beside else 28
        for i, bullet in enumerate(bullets):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            _write(p, bullet, size, INK, lang)
            _marker(p, rtl)
            p.space_after = SlidePt(6 if wide else 22)
    else:
        body._element.getparent().remove(body._element)
    if visual:
        down = text_height + int(Inches(0.15)) if wide and bullets else 0
        left = int(EDGE) + (int(inner * 0.53) if beside and not rtl else 0)
        across = int(inner * 0.47) if beside else inner
        if on_tint:
            card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Emu(left), Emu(top + down), Emu(across), Emu(room - down))
            card.adjustments[0] = 0.07
            card.fill.solid()
            card.fill.fore_color.rgb = SlideColour.from_string("FDF3F1")
            card.line.fill.background()
            card.shadow.inherit = False
            card._element.nvSpPr.cNvPr.set("descr", "")
        pad = int(Inches(0.3)) if on_tint else 0
        _fit(slide, visual[0], visual[1], visual[2], left + pad, top + down + pad, across - 2 * pad, room - down - 2 * pad, visual[3])


def _sources(deck: Any, lesson: dict[str, Any], inner: int) -> None:
    used = set(CITE.findall(lesson["content"]))
    rows = [s for s in (lesson.get("research") or {}).get("web", []) if s["id"] in used][:12]
    if not rows:
        return
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    _place(slide.shapes.title, int(EDGE), int(Inches(0.5)), inner, int(Inches(0.9)))
    _title(slide.shapes.title, words(lesson.get("language"))["sources"], 28, RED, lesson.get("language") or "en")
    _place(slide.placeholders[1], int(EDGE), int(Inches(1.5)), inner, int(Inches(5.4)))
    frame = slide.placeholders[1].text_frame
    frame.word_wrap = True
    for i, s in enumerate(rows):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        run = p.add_run()
        run.text = f"{s['title']}. {s['domain']}"
        run.font.size, run.font.name, run.font.color.rgb = SlidePt(16), FONT, SlideColour.from_string(SOFT)
        if s.get("kind") != "upload" and s["url"].startswith("http"):
            run.hyperlink.address = s["url"]


