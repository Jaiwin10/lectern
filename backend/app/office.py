"""Word and PowerPoint files that teachers can edit.

Uses the same parser, equations and diagrams as the PDFs, so a lesson looks alike everywhere.
"""

from __future__ import annotations

import re
from io import BytesIO
from typing import Any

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
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Emu, Inches
from pptx.util import Pt as SlidePt
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from .db import clean
from .export import references_md
from .pdf import _for_teacher
from .pdf_media import diagram, diagram_lines, equation, fetch
from .pdf_text import _MARK, CITE, Node, displayed, parse, tidy
from .pdf_words import words
from .locks import PDFIUM

RED, INK, SOFT = "8A0B1F", "1B0C0F", "64505A"
TINT, CODE_TINT = "FBE7E4", "F5EEED"
FONT, MONO = "Calibri", "Consolas"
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
        self.student = student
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
            style.font.name, style.font.size, style.font.bold, style.font.color.rgb = FONT, Pt(size), bold, RGBColor.from_string(colour)
            fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
            for key in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                fonts.attrib.pop(qn(key), None)
            for key in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                fonts.set(qn(key), FONT)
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

    def save(self) -> bytes:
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


def _title(shape: Any, text: str, size: int, colour: str) -> None:
    frame = shape.text_frame
    frame.word_wrap, frame.vertical_anchor = True, MSO_ANCHOR.MIDDLE
    frame.text = tidy(text)
    font = frame.paragraphs[0].runs[0].font if frame.paragraphs[0].runs else frame.paragraphs[0].font
    font.size, font.bold, font.name, font.color.rgb = SlidePt(size), True, FONT, SlideColour.from_string(colour)
    frame.paragraphs[0].alignment = 1


def _box(slide: Any, left: int, top: int, width: int, height: int, fill: str | None, line: str | None = None, round_: bool = True) -> Any:
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if round_ else MSO_SHAPE.RECTANGLE, Emu(left), Emu(top), Emu(width), Emu(height))
    if round_:
        shape.adjustments[0] = 0.12
    shape.shadow.inherit = False
    if fill:
        shape.fill.solid()
        shape.fill.fore_color.rgb = SlideColour.from_string(fill)
    else:
        shape.fill.background()
    if line:
        shape.line.color.rgb, shape.line.width = SlideColour.from_string(line), SlidePt(1.5)
    else:
        shape.line.fill.background()
    return shape


def _write(frame: Any, lines: list[str], size: float, colour: str = INK, bold: bool = False, gap: float = 0) -> None:
    frame.word_wrap = True
    for i, line in enumerate(lines):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.alignment, p.space_after = 1, SlidePt(gap)
        run = p.add_run()
        run.text = tidy(line)
        run.font.size, run.font.name, run.font.bold, run.font.color.rgb = SlidePt(size), FONT, bold, SlideColour.from_string(colour)


def _slide(deck: Any, title: str, size: int, inner: int, height: float = 1.35) -> Any:
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    _place(slide.shapes.title, int(EDGE), int(Inches(0.55)), inner, int(Inches(height)))
    _title(slide.shapes.title, title, size, RED)
    return slide


def _no_body(slide: Any) -> None:
    body = slide.placeholders[1]
    body._element.getparent().remove(body._element)


def _question(deck: Any, s: dict[str, Any], inner: int, reveal: bool) -> Any:
    """Options as cards. The second copy marks the right one, so the teacher can pause between them."""
    slide = _slide(deck, s["title"], 34 if len(s["title"]) < 70 else 28, inner, 1.6)
    _no_body(slide)
    options, gap = s["bullets"], int(Inches(0.2))
    top, room = int(Inches(2.4)), int(Inches(4.5))
    across = 2 if len(options) == 4 and max(map(len, options)) < 60 else 1
    down = -(-len(options) // across)
    wide, tall = (inner - gap * (across - 1)) // across, min((room - gap * (down - 1)) // down, int(Inches(1.35)) if across == 1 else room)
    for i, option in enumerate(options):
        right = reveal and i + 1 == s["answer"]
        card = _box(slide, int(EDGE) + (i % across) * (wide + gap), top + (i // across) * (tall + gap), wide, tall, RED if right else TINT)
        card.name = f"Option {'ABCD'[i]}"
        card.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        card.text_frame.margin_left = card.text_frame.margin_right = Inches(0.35)
        ink = "FFFFFF" if right else SOFT if reveal else INK
        size = 26 if max(map(len, options)) < 60 else 22 if max(map(len, options)) < 110 else 18
        _write(card.text_frame, [f"{'✓ ' if right else ''}{'ABCD'[i]}.  {option}"], size, ink, bold=right)
    return slide


def _activity(deck: Any, s: dict[str, Any], inner: int) -> Any:
    slide = _slide(deck, s["title"], 38 if len(s["title"]) < 42 else 30, inner - (int(Inches(2.2)) if s["minutes"] else 0))
    _no_body(slide)
    if s["minutes"]:
        badge = _box(slide, int(WIDE - EDGE - Inches(1.9)), int(Inches(0.8)), int(Inches(1.9)), int(Inches(0.85)), RED)
        badge.name = "Time"
        badge.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        _write(badge.text_frame, [f"{s['minutes']} min"], 26, "FFFFFF", True)
        badge.text_frame.paragraphs[0].alignment = 2
    steps = s["bullets"]
    tall = min(int(Inches(4.7)) // max(len(steps), 1), int(Inches(1.15)))
    for i, step in enumerate(steps):
        y = int(Inches(2.2)) + i * tall
        dot = _box(slide, int(EDGE), y + (tall - int(Inches(0.6))) // 2, int(Inches(0.6)), int(Inches(0.6)), TINT)
        dot.adjustments[0] = 0.5
        dot.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        dot.text_frame.margin_left = dot.text_frame.margin_right = 0
        _write(dot.text_frame, [str(i + 1)], 22, RED, True)
        dot.text_frame.paragraphs[0].alignment = 2
        line = slide.shapes.add_textbox(Emu(int(EDGE + Inches(0.85))), Emu(y), Emu(inner - int(Inches(0.85))), Emu(tall))
        line.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        _write(line.text_frame, [step], 26 if max(map(len, steps)) < 75 else 22)
    return slide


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


def _idea(deck: Any, s: dict[str, Any], inner: int) -> Any:
    slide = _slide(deck, s["title"], 40 if len(s["title"]) < 46 else 34, inner)
    visual, bullets = _visual(s), s["bullets"]
    top, room = int(Inches(2.15)), int(Inches(4.6))
    # A wide picture goes under the text; a tall or square one goes beside it.
    wide = bool(visual) and visual[1] > 2.2 * visual[2]
    text_width = int(inner * 0.47) if visual and bullets and not wide else inner
    text_height = int(Inches(0.62) * len(bullets) + Inches(0.2)) if wide else room
    if bullets:
        body = slide.placeholders[1]
        _place(body, int(EDGE), top, text_width, text_height)
        size = 32 if text_width == inner and max(map(len, bullets)) < 62 and not wide else 28 if text_width == inner else 26
        _write(body.text_frame, bullets, size, gap=4 if wide else 16)
    else:
        _no_body(slide)
    if visual:
        down = text_height + int(Inches(0.15)) if wide and bullets else 0
        left = int(EDGE + inner * 0.53) if bullets and not wide else int(EDGE)
        across = int(inner * 0.47) if bullets and not wide else inner
        under = int(Inches(0.35)) if visual[4] else 0
        _fit(slide, visual[0], visual[1], visual[2], left, top + down, across, room - down - under, visual[3])
        if under:
            credit = slide.shapes.add_textbox(Emu(left), Emu(top + room - under), Emu(across), Emu(under))
            _write(credit.text_frame, [visual[4]], 11, SOFT)
    return slide


def pptx(lesson: dict[str, Any], slides: list[dict[str, Any]]) -> bytes:
    """Slides teachers can edit, with their words in the notes. A question gets a second slide with the answer."""
    slides = clean(slides)
    deck = Presentation()
    deck.slide_width, deck.slide_height = WIDE, TALL
    deck.core_properties.title, deck.core_properties.author = lesson["title"], "Lectern"
    cover = deck.slides.add_slide(deck.slide_layouts[0])
    cover.background.fill.solid()
    cover.background.fill.fore_color.rgb = SlideColour.from_string(RED)
    inner = int(WIDE - 2 * EDGE)
    _place(cover.shapes.title, int(EDGE), int(Inches(2.1)), inner, int(Inches(1.9)))
    _title(cover.shapes.title, lesson["title"], 54 if len(lesson["title"]) < 40 else 42, "FFFFFF")
    _place(cover.placeholders[1], int(EDGE), int(Inches(4.1)), inner, int(Inches(1.6)))
    _title(cover.placeholders[1], lesson["objective"], 24, TINT)
    cover.placeholders[1].text_frame.paragraphs[0].runs[0].font.bold = False
    cover.placeholders[1].text_frame.vertical_anchor = MSO_ANCHOR.TOP

    for old in slides:
        # Slides made before questions and activities existed have only a title, lines and notes.
        s = {"kind": "idea", "answer": 0, "minutes": 0, "picture": None, "equation": "", "diagram": "", "notes": "", **old}
        if s["kind"] == "question" and s["bullets"]:
            made = [_question(deck, s, inner, reveal) for reveal in (False, True)]
        elif s["kind"] == "activity" and s["bullets"]:
            made = [_activity(deck, s, inner)]
        else:
            made = [_idea(deck, s, inner)]
        for slide in made:
            if s["notes"]:
                slide.notes_slide.notes_text_frame.text = s["notes"]
    _sources(deck, lesson, inner)
    _footers(deck, lesson["title"], inner)
    out = BytesIO()
    deck.save(out)
    return out.getvalue()


def _footers(deck: Any, title: str, inner: int) -> None:
    for number, slide in enumerate(deck.slides, 1):
        if number == 1:
            continue
        foot = slide.shapes.add_textbox(Emu(int(EDGE)), Emu(int(Inches(6.98))), Emu(inner), Emu(int(Inches(0.35))))
        foot.name = "Footer"
        _write(foot.text_frame, [f"{title}   ·   {number}"], 11, SOFT)


def _sources(deck: Any, lesson: dict[str, Any], inner: int) -> None:
    used = set(CITE.findall(lesson["content"]))
    rows = [s for s in (lesson.get("research") or {}).get("web", []) if s["id"] in used][:12]
    if not rows:
        return
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    _place(slide.shapes.title, int(EDGE), int(Inches(0.5)), inner, int(Inches(0.9)))
    _title(slide.shapes.title, words(lesson.get("language"))["sources"], 28, RED)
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


