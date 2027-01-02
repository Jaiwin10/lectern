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
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches
from pptx.util import Pt as SlidePt
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from .db import clean
from . import figures
from . import pdf_art as art
from .export import references_md
from .locale_data import RIGHT_TO_LEFT
from .pdf import _for_teacher
from .pdf_media import diagram, diagram_lines, equation, fetch
from .pdf_text import _MARK, CITE, Node, displayed, parse, tidy
from .pdf_words import words
from .locks import PDFIUM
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
    def __init__(self, title: str, lang: str, student: bool, space: dict[int, int] | None = None) -> None:
        self.space = space or {}  # lines to write on, by task number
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
        task = int(start) if start.isdigit() else 1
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
            if ordered and depth == 0:
                p.paragraph_format.keep_with_next = bool(self.space.get(task))
                self.writing_lines(self.space.get(task, 0))
                task += 1

    def writing_lines(self, count: int) -> None:
        """Ruled lines for handwriting, kept on one page with their task."""
        for i in range(count):
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(1.27)
            p.paragraph_format.space_after = Pt(14 if i == count - 1 else 0)
            p.paragraph_format.line_spacing = Pt(25)
            p.paragraph_format.keep_with_next = i < count - 1
            border = OxmlElement("w:pBdr")
            # "between" as well as "bottom", or Word merges lines that look alike into one box.
            for side in ("bottom", "between"):
                rule = OxmlElement(f"w:{side}")
                for key, value in (("w:val", "single"), ("w:sz", "4"), ("w:space", "1"), ("w:color", "B9A6A8")):
                    rule.set(qn(key), value)
                border.append(rule)
            p._p.get_or_add_pPr().append(border)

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
        if re.search("language-(?:mermaid|figure)", inner.attrs.get("class", "")):
            drawn = diagram_png(text)
            if drawn:
                self._image(drawn[0], drawn[1], "; ".join(diagram_lines(text)))
                if figure := figures.parse(text) if text.lstrip().startswith("{") else None:
                    said = self.doc.add_paragraph()
                    self._words(said, figures.heading(figure) + ". ", True, False, False)
                    self._words(said, figure["caption"], False, False, False)
                return None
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


def docx(lesson: dict[str, Any], text: str | None = None, *, student: bool = False, sources: bool = True, space: dict[int, int] | None = None) -> bytes:
    """A Word file of the lesson, or of `text` made from it. `student` leaves out notes meant for the teacher.

    `space` gives the number of ruled lines to print under each numbered task.
    """
    text = clean(text if text is not None else lesson["content"])
    if sources and CITE.search(text):
        text = text.rstrip() + "\n\n" + references_md({**lesson, "content": text})
    word = _Word(lesson["title"], lesson.get("language") or "en", student, space)
    for node in parse(text).kids:
        if isinstance(node, Node):
            word.block(node)
    return word.save()


# ---------------------------------------------------------------- PowerPoint

DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"
WIDE, TALL = int(Inches(13.333)), int(Inches(7.5))
EDGE = int(Inches(0.8))
INNER = WIDE - 2 * EDGE
STRIP = int(Inches(0.3))
BUBBLE = int(Inches(0.72))


def _place(shape: Any, left: int, top: int, width: int, height: int) -> None:
    shape.left, shape.top, shape.width, shape.height = Emu(left), Emu(top), Emu(width), Emu(height)


def _glass(where: list, key: str, rtl: bool) -> bytes:
    """The site's fluted red glass, darker on the side where the words go so white text always reads."""
    image = Image.open(BytesIO(art.glass(1280, 720, key, where, rib=26))).convert("RGB")
    shade = np.clip(np.linspace(0.52, 1.35, 1280), 0, 1)
    dark = np.asarray(image, dtype=np.float32) * (shade[::-1] if rtl else shade)[None, :, None]
    out = BytesIO()
    Image.fromarray(dark.astype(np.uint8)).save(out, "JPEG", quality=88)
    return out.getvalue()


def _ends_with_question(text: str) -> bool:
    return text.rstrip().endswith(("?", "？", "؟"))


class _Deck:
    """Slides in Lectern's look that teachers can edit: every word is real text, not a picture."""

    def __init__(self, lesson: dict[str, Any]) -> None:
        self.lesson, self.lang = lesson, lesson.get("language") or "en"
        self.rtl, self.face = self.lang in RIGHT_TO_LEFT, SCRIPT_FONTS.get(self.lang, FONT)
        self.deck = Presentation()
        self.deck.slide_width, self.deck.slide_height = Emu(WIDE), Emu(TALL)
        self.deck.core_properties.title, self.deck.core_properties.author = lesson["title"], "Lectern"
        self.wall = _glass([], lesson["title"] + "q", self.rtl)
        self.number = 0

    # ---- pieces

    def x(self, left: int, width: int) -> int:
        """Where something `left` from the reading edge goes. Arabic slides are mirrored."""
        return WIDE - left - width if self.rtl else left

    def run(self, p: Any, text: str, size: float, colour: str = INK, bold: bool = False, align: Any = None) -> None:
        run = p.add_run()
        run.text = tidy(text)
        font = run.font
        font.size, font.bold, font.name, font.color.rgb = SlidePt(size), bold, self.face, SlideColour.from_string(colour)
        r_pr = run._r.get_or_add_rPr()
        for tag in ("ea", "cs"):
            r_pr.append(parse_xml(f'<a:{tag} xmlns:a="{DRAWING}" typeface="{self.face}"/>'))
        p.alignment = align or (PP_ALIGN.RIGHT if self.rtl else PP_ALIGN.LEFT)
        if self.rtl:
            p._p.get_or_add_pPr().set("rtl", "1")

    def write(self, frame: Any, lines: list[str], size: float, colour: str = INK, bold: bool = False, gap: float = 0, anchor: Any = None, dots: bool = False) -> None:
        frame.clear()
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = 0
        if anchor is not None:
            frame.vertical_anchor = anchor
        for i, line in enumerate(lines):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            self.run(p, line, size, colour, bold)
            p.space_after = SlidePt(gap)
            self._dot(p, dots)

    def _dot(self, p: Any, shown: bool) -> None:
        """A red dot with the text hanging beside it, or none, whatever the slide's layout says."""
        p_pr, hang = p._p.get_or_add_pPr(), int(Inches(0.42)) if shown else 0
        p_pr.set("marR" if self.rtl else "marL", str(hang))
        p_pr.set("indent", str(-hang))
        marks = [f'<a:buClr xmlns:a="{DRAWING}"><a:srgbClr val="{RED}"/></a:buClr>', f'<a:buSzPct xmlns:a="{DRAWING}" val="70000"/>', f'<a:buChar xmlns:a="{DRAWING}" char="●"/>']
        for mark in marks if shown else [f'<a:buNone xmlns:a="{DRAWING}"/>']:
            p_pr.append(parse_xml(mark))

    def behind(self, slide: Any, picture: bytes, left: int, width: int) -> Any:
        """A decorative picture under everything else, hidden from screen readers."""
        pic = slide.shapes.add_picture(BytesIO(picture), Emu(left), Emu(0), Emu(width), Emu(TALL))
        pic.name = "Background"
        pic._element.nvPicPr.cNvPr.set("descr", "")
        tree = slide.shapes._spTree
        tree.remove(pic._element)
        tree.insert(2, pic._element)
        return pic

    def bubble(self, slide: Any, text: str, left: int, top: int, size: int, letters: float, name: str = "Number") -> None:
        ball = BytesIO()
        art.ball(220, True).save(ball, "PNG")
        ball.seek(0)
        pic = slide.shapes.add_picture(ball, Emu(left), Emu(top), Emu(size), Emu(size))
        pic.name = "Bubble"
        pic._element.nvPicPr.cNvPr.set("descr", "")
        box = slide.shapes.add_textbox(Emu(left), Emu(top), Emu(size), Emu(size))
        box.name, frame = name, box.text_frame
        self.write(frame, [text], letters, "FFFFFF", True, anchor=MSO_ANCHOR.MIDDLE)
        frame.margin_top = frame.margin_bottom = 0
        frame.paragraphs[0].alignment = PP_ALIGN.CENTER

    def card(self, slide: Any, left: int, top: int, width: int, height: int, fill: str) -> Any:
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Emu(left), Emu(top), Emu(width), Emu(height))
        shape.adjustments[0] = min(0.5, int(Inches(0.26)) / min(width, height))
        shape.shadow.inherit = False
        shape.fill.solid()
        shape.fill.fore_color.rgb = SlideColour.from_string(fill)
        shape.line.fill.background()
        return shape

    def page(self, title: str, size: int, room: int = 0, height: float = 1.4, body: bool = False) -> Any:
        """A white slide: a strip of glass on the reading edge, the title, and the slide's number in a bubble."""
        self.number += 1
        slide = self.deck.slides.add_slide(self.deck.slide_layouts[1])
        strip = self.behind(slide, self.wall, self.x(0, STRIP), STRIP)
        strip.crop_left, strip.crop_right = 0.62, 1 - 0.62 - 0.04
        across = INNER - BUBBLE - int(Inches(0.4)) - room
        _place(slide.shapes.title, self.x(EDGE, across), int(Inches(0.5)), across, int(Inches(height)))
        self.write(slide.shapes.title.text_frame, [title], size, RED, True, anchor=MSO_ANCHOR.MIDDLE)
        self.bubble(slide, str(self.number), self.x(WIDE - EDGE - BUBBLE, BUBBLE), int(Inches(0.62)), BUBBLE, 17)
        if not body:
            self.no_body(slide)
        return slide

    @staticmethod
    def no_body(slide: Any) -> None:
        body = slide.placeholders[1]
        body._element.getparent().remove(body._element)

    def fit(self, slide: Any, png: bytes, w: float, h: float, left: int, top: int, width: int, height: int, alt: str, grow: float = 3.0) -> None:
        """Put a picture in the middle of an area, as large as fits."""
        scale = min(width / SlidePt(w), height / SlidePt(h), grow)
        pw, ph = int(SlidePt(w) * scale), int(SlidePt(h) * scale)
        pic = slide.shapes.add_picture(BytesIO(png), Emu(left + (width - pw) // 2), Emu(top + (height - ph) // 2), Emu(pw), Emu(ph))
        pic._element.nvPicPr.cNvPr.set("descr", alt)

    # ---- the kinds of slide

    def cover(self) -> None:
        """The lesson's sections as bubbles sized by their minutes, as on the PDF."""
        lesson = self.lesson
        timed = [s["planned"] for s in estimate(lesson["content"], lesson.get("minutes") or 45, lesson.get("plan"))["sections"] if s["planned"]]
        where = art.pack(timed or [1], *((40, 40, 620, 680) if self.rtl else (660, 40, 1240, 680)), lesson["title"])
        slide = self.deck.slides.add_slide(self.deck.slide_layouts[0])
        self.behind(slide, _glass(where, lesson["title"], self.rtl), 0, WIDE)
        half, name = int(Inches(5.6)), lesson["title"]
        _place(slide.shapes.title, self.x(EDGE, half), int(Inches(1.2)), half, int(Inches(3.3)))
        self.write(slide.shapes.title.text_frame, [name], 54 if len(name) < 26 else 44 if len(name) < 46 else 34, "FFFFFF", True, anchor=MSO_ANCHOR.BOTTOM)
        _place(slide.placeholders[1], self.x(EDGE, half), int(Inches(4.75)), half, int(Inches(2.0)))
        self.write(slide.placeholders[1].text_frame, [lesson["objective"]], 20, TINT, anchor=MSO_ANCHOR.TOP)

    def wall_question(self, s: dict[str, Any]) -> Any:
        """An open question gets the whole wall, so the class looks at it and not at a list."""
        self.number += 1
        slide = self.deck.slides.add_slide(self.deck.slide_layouts[1])
        self.behind(slide, self.wall, 0, WIDE)
        self.bubble(slide, str(self.number), self.x(WIDE - EDGE - BUBBLE, BUBBLE), int(Inches(0.62)), BUBBLE, 17)
        across = int(INNER * 0.86)
        _place(slide.shapes.title, self.x(EDGE, across), int(Inches(1.7)), across, int(Inches(3.3)))
        self.write(slide.shapes.title.text_frame, [s["title"]], 60 if len(s["title"]) < 48 else 46, "FFFFFF", True, anchor=MSO_ANCHOR.BOTTOM)
        if s["bullets"]:
            _place(slide.placeholders[1], self.x(EDGE, across), int(Inches(5.25)), across, int(Inches(1.4)))
            self.write(slide.placeholders[1].text_frame, s["bullets"], 28, TINT, anchor=MSO_ANCHOR.TOP)
        else:
            self.no_body(slide)
        return slide

    def question(self, s: dict[str, Any], reveal: bool) -> Any:
        """Options as cards with letter bubbles. The second copy marks the right one, so the teacher can pause between them."""
        slide = self.page(s["title"], 36 if len(s["title"]) < 60 else 29, height=1.6)
        options, gap = s["bullets"], int(Inches(0.2))
        top, room, most = int(Inches(2.45)), int(Inches(4.4)), max(map(len, options))
        across = 2 if len(options) == 4 and most < 60 else 1
        down = -(-len(options) // across)
        wide, tall = (INNER - gap * (across - 1)) // across, min((room - gap * (down - 1)) // down, int(Inches(1.35)) if across == 1 else room)
        for i, option in enumerate(options):
            right = reveal and i + 1 == s["answer"]
            left, y = EDGE + (i % across) * (wide + gap), top + (i // across) * (tall + gap)
            card = self.card(slide, self.x(left, wide), y, wide, tall, RED if right else TINT)
            card.name = f"Option {'ABCD'[i]}"
            ink = "FFFFFF" if right else SOFT if reveal else INK
            size = 26 if most < 60 else 22 if most < 110 else 18
            self.write(card.text_frame, [f"{'✓ ' if right else ''}{'ABCD'[i]}.  {option}"], size, ink, right, anchor=MSO_ANCHOR.MIDDLE)
            card.text_frame.margin_left = card.text_frame.margin_right = Inches(0.4)
        return slide

    def activity(self, s: dict[str, Any]) -> Any:
        """Numbered steps, with the time in a bubble that can be read from the back row."""
        clock = int(Inches(1.55)) if s["minutes"] else 0
        slide = self.page(s["title"], 40 if len(s["title"]) < 40 else 31, room=clock + int(Inches(0.2)) if clock else 0)
        if clock:
            self.bubble(slide, f"{s['minutes']} min", self.x(WIDE - EDGE - BUBBLE - int(Inches(0.2)) - clock, clock), int(Inches(0.35)), clock, 24, "Time")
        steps, dot = s["bullets"], int(Inches(0.62))
        tall = min(int(Inches(4.6)) // len(steps), int(Inches(1.15)))
        for i, step in enumerate(steps):
            y = int(Inches(2.3)) + i * tall
            self.bubble(slide, str(i + 1), self.x(EDGE, dot), y + (tall - dot) // 2, dot, 20)
            across = INNER - int(Inches(0.9))
            line = slide.shapes.add_textbox(Emu(self.x(EDGE + int(Inches(0.9)), across)), Emu(y), Emu(across), Emu(tall))
            self.write(line.text_frame, [step], 28 if max(map(len, steps)) < 70 else 23, anchor=MSO_ANCHOR.MIDDLE)
        return slide

    def idea(self, s: dict[str, Any]) -> Any:
        slide = self.page(s["title"], 46 if len(s["title"]) < 40 else 38 if len(s["title"]) < 66 else 32, body=True)
        visual, bullets = _visual(s), s["bullets"]
        top, room = int(Inches(2.2)), int(Inches(4.55))
        # A wide picture goes under the text; a tall or square one goes beside it.
        wide = bool(visual) and visual[1] > 2.2 * visual[2]
        beside = bool(visual) and bool(bullets) and not wide
        text_width = int(INNER * 0.47) if beside else INNER
        text_height = int(Inches(0.7) * len(bullets) + Inches(0.2)) if wide else room
        if bullets:
            body = slide.placeholders[1]
            _place(body, self.x(EDGE, text_width), top, text_width, text_height)
            # A few short lines are set large, so they can be read from the back row.
            size = 38 if not visual and max(map(len, bullets)) < 52 and len(bullets) < 5 else 28 if beside else 30
            self.write(body.text_frame, bullets, size, gap=6 if wide else 20, anchor=MSO_ANCHOR.TOP, dots=True)
        else:
            self.no_body(slide)
        if visual:
            png, w, h, alt, credit = visual
            down = text_height + int(Inches(0.15)) if wide and bullets else 0
            across = int(INNER * 0.47) if beside else INNER
            left = self.x(EDGE + int(INNER * 0.53) if beside else EDGE, across)
            under, pad = int(Inches(0.35)) if credit else 0, 0
            if s.get("equation") and alt == s["equation"]:
                self.card(slide, left, top + down, across, room - down, "FDF3F1")._element.nvSpPr.cNvPr.set("descr", "")
                pad = int(Inches(0.3))
            self.fit(slide, png, w, h, left + pad, top + down + pad, across - 2 * pad, room - down - under - 2 * pad, alt)
            if under:
                self.write(slide.shapes.add_textbox(Emu(left), Emu(top + room - under), Emu(across), Emu(under)).text_frame, [credit], 11, SOFT)
        return slide

    def sources(self) -> None:
        used = set(CITE.findall(self.lesson["content"]))
        rows = [s for s in (self.lesson.get("research") or {}).get("web", []) if s["id"] in used][:12]
        if not rows:
            return
        slide = self.page(words(self.lang)["sources"], 32, height=1.0, body=True)
        frame = slide.placeholders[1].text_frame
        _place(slide.placeholders[1], EDGE, int(Inches(1.75)), INNER, int(Inches(5.0)))
        self.write(frame, [f"{s['title']}. {s['domain']}" for s in rows], 17, SOFT, gap=5)
        for p, s in zip(frame.paragraphs, rows):
            if s.get("kind") != "upload" and s["url"].startswith("http"):
                p.runs[0].hyperlink.address = s["url"]


def _visual(s: dict[str, Any]) -> tuple[bytes, float, float, str, str] | None:
    """(PNG or photo, width, height, alt text, credit) for the one visual a slide may have."""
    if s.get("picture"):
        data = fetch(s["picture"]["url"])
        try:
            with Image.open(BytesIO(data or b"")) as photo:
                photo.load()
                plain = BytesIO()
                photo.convert("RGB").save(plain, "JPEG", quality=88)  # whatever it was, PowerPoint can show this
                return plain.getvalue(), photo.width * 0.75, photo.height * 0.75, s["picture"]["caption"], s["picture"]["credit"]
        except Exception:  # unreachable or unreadable: the slide still works without it
            pass
    if s.get("diagram") and (drawn := diagram_png(s["diagram"])):
        return (*drawn, "; ".join(diagram_lines(s["diagram"])), "")
    if s.get("equation") and (made := equation(s["equation"], 30)):
        return made[0], made[1], made[2], s["equation"], ""
    return None


def pptx(lesson: dict[str, Any], slides: list[dict[str, Any]]) -> bytes:
    """Slides teachers can edit, with their words in the notes. A question gets a second slide with the answer."""
    made = _Deck(lesson)
    made.cover()
    for old in clean(slides):
        # Slides made before questions and activities existed have only a title, lines and notes.
        s = {"kind": "idea", "answer": 0, "minutes": 0, "picture": None, "equation": "", "diagram": "", "notes": "", **old}
        plain = not (s["equation"] or s["diagram"] or s["picture"])
        if s["kind"] == "question" and s["bullets"]:
            pages = [made.question(s, reveal) for reveal in (False, True)]
        elif s["kind"] == "activity" and s["bullets"]:
            pages = [made.activity(s)]
        elif plain and _ends_with_question(s["title"]) and len(s["bullets"]) < 2:
            pages = [made.wall_question(s)]
        else:
            pages = [made.idea(s)]
        for slide in pages:
            if s["notes"]:
                slide.notes_slide.notes_text_frame.text = s["notes"]
    made.sources()
    out = BytesIO()
    made.deck.save(out)
    return out.getvalue()
