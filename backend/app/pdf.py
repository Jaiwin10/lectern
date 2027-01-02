"""Lectern's PDFs: teacher edition, student handout and class report.

Layout only. Nothing here writes or changes lesson text; it sets what the lesson
already says, leaves out answers and instructor notes for students, and states
plainly which checks have and haven't been done.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from functools import partial
from io import BytesIO
from typing import Any

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus.doctemplate import LayoutError
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table,
)

from . import figures
from . import pdf_art as art
from . import pdf_media as media
from .checks import cited_ids
from .locale_data import MISTAKE
from .pdf_para import Para, line_of_text, mirrored, set_language
from .pdf_text import BOLD, CITE, MONO, SANS, Node, displayed, fonts, inline, loose, parse, set_aside_math, tidy, unreadable, words, words_only
from .pdf_words import ANSWERS
from .pdf_words import words as phrases
from .pipeline import content_hash
from .scripts import has_han
from .timing import ACTIVE, ACTIVE_KINDS, MINUTES, OPTIONAL, bare, kinds_from, split_sections

RED, DEEP, MID = HexColor("#8a0b1f"), HexColor("#4a0410"), HexColor("#b4152d")
TINT, BLUSH, NIGHT = HexColor("#fbe7e4"), HexColor("#fdf3f1"), HexColor("#1b0206")
INK, SOFT, LINE = HexColor("#1b0c0f"), HexColor("#64505a"), HexColor("#e3d2d1")
PAPERS = {"a4": A4, "letter": LETTER}

LEFT, RIGHT, TOP, FOOT = 47 * mm, 20 * mm, 24 * mm, 22 * mm
HANG = 31 * mm  # how far section bubbles hang into the left margin


def _style(name: str, size: float, lead: float, font: str = SANS, colour: Color = INK, **kw: Any) -> ParagraphStyle:
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead, textColor=colour, **kw)


BODY = _style("body", 11, 16.2, spaceAfter=7, allowWidows=0, allowOrphans=0)
LEAD = _style("lead", 19, 24, spaceAfter=8)
H1 = _style("h1", 32, 34, BOLD, spaceAfter=10)
H2 = _style("h2", 23, 26, BOLD)
H3 = _style("h3", 14, 18, BOLD, spaceBefore=11, spaceAfter=4, keepWithNext=1)
H4 = _style("h4", 11.5, 15, BOLD, spaceBefore=7, spaceAfter=3, keepWithNext=1)
SMALL = _style("small", 9, 12.6, colour=SOFT)
CELL = _style("cell", 9.6, 13.2)
CELL_HEAD = _style("cellhead", 9.6, 13.2, BOLD, white)
CODE = _style("code", 8.6, 12.6, MONO, HexColor("#ffe9e5"), splitLongWords=1)
NOTE = _style("note", 10.4, 15, spaceAfter=4)
CAPTION = _style("caption", 9.6, 13.6, SANS, SOFT, spaceBefore=4, spaceAfter=14)
RIGHTS = _style("right", 9, 12.6, colour=SOFT, alignment=TA_RIGHT)


@dataclass(frozen=True)
class Options:
    edition: str = "teacher"
    paper: str = "a4"
    ink: str = "full"

    @property
    def student(self) -> bool:
        return self.edition == "student"

    @property
    def size(self) -> tuple[float, float]:
        return PAPERS[self.paper]


# ---------------------------------------------------------------- drawing pieces

_BALLS: dict[bool, ImageReader] = {}


def _ball(solid: bool) -> ImageReader:
    if solid not in _BALLS:
        _BALLS[solid] = ImageReader(art.ball(200, solid))
    return _BALLS[solid]


def draw_mark(c: Any, x: float, y: float, size: float, colour: Color) -> None:
    """The Lectern mark: a slanted desk over an L. (x, y) is its bottom left."""
    k = size / 48
    c.saveState()
    c.setFillColor(colour)
    for points in (((7, 15.6), (41.5, 4.8), (43.8, 12.1), (9.3, 22.9)), ((13, 25.2), (21.5, 22.5), (21.5, 36), (41, 36), (41, 44), (13, 44))):
        p = c.beginPath()
        p.moveTo(x + points[0][0] * k, y + (48 - points[0][1]) * k)
        for a, b in points[1:]:
            p.lineTo(x + a * k, y + (48 - b) * k)
        p.close()
        c.drawPath(p, stroke=0, fill=1)
    c.restoreState()


def _minutes(value: float) -> str:
    return f"{value:g}"


class SectionHead(Flowable):
    """A heading with its minutes in a bubble that hangs in the margin."""

    keepWithNext = 1

    def __init__(self, title: str, minutes: float | None, anchor: str) -> None:
        super().__init__()
        self.title, self.minutes, self.anchor = title, minutes, anchor
        self.p = Para(words(set_aside_math(title), True, H2.fontSize), H2)

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w0 = w
        self.w, self.h = self.p.wrap(w, h)
        return w, self.h + 9

    def getSpaceBefore(self) -> float:
        return 24

    def draw(self) -> None:
        c = self.canv
        c.bookmarkPage(self.anchor)
        c.addOutlineEntry(words_only(self.title), self.anchor, 0, closed=True)
        self.p.drawOn(c, 0, 9)
        if self.minutes is None:
            return
        d = min(23, 12.5 + self.minutes * 0.75) * mm
        x, y = -HANG + (23 * mm - d) / 2, 9 + self.h - 13 - d / 2
        if mirrored():
            x = self.w0 - x - d
        c.drawImage(_ball(True), x, y, d, d, mask="auto")
        c.setFillColor(white)
        size = d * 0.36
        c.setFont(BOLD, size)
        c.drawCentredString(x + d / 2, y + d / 2 - size * 0.24, _minutes(self.minutes))
        c.setFont(SANS, max(6, d * 0.12))
        c.drawCentredString(x + d / 2, y + d / 2 - size * 0.24 - max(6, d * 0.12) * 1.05, "min")


class Letter(Flowable):
    """An answer bubble with its letter."""

    def __init__(self, key: str, filled: bool = False, size: float = 15) -> None:
        super().__init__()
        self.key, self.filled, self.size = key, filled, size

    def wrap(self, w: float = 0, *_: float) -> tuple[float, float]:
        self.shift = max(0, w - self.size) if mirrored() else 0  # stay away from the words beside it
        return self.size + self.shift, self.size

    def draw(self) -> None:
        c, s = self.canv, self.size
        c.translate(self.shift, 0)
        if self.filled:
            c.drawImage(_ball(True), 0, 0, s, s, mask="auto")
        else:
            c.setLineWidth(0.9)
            c.setStrokeColor(RED)
            c.setFillColor(white)
            c.circle(s / 2, s / 2, s / 2 - 0.5, stroke=1, fill=1)
        c.setFillColor(white if self.filled else RED)
        c.setFont(BOLD, s * 0.55)
        c.drawCentredString(s / 2, s / 2 - s * 0.19, self.key)


class Rules(Flowable):
    """Ruled lines to write on."""

    def __init__(self, lines: int, gap: float = 8 * mm) -> None:
        super().__init__()
        self.lines, self.gap = lines, gap

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        return w, self.lines * self.gap + 4

    def split(self, w: float, h: float) -> list[Flowable]:
        n = int((h - 4) / self.gap)
        return [Rules(n, self.gap), Rules(self.lines - n, self.gap)] if 0 < n < self.lines else []

    def draw(self) -> None:
        self.canv.setStrokeColor(LINE)
        self.canv.setLineWidth(0.8)
        for i in range(self.lines):
            self.canv.line(0, 4 + i * self.gap, self.w, 4 + i * self.gap)


class Bar(Flowable):
    """One row of the time plan: a bubble, a name and a length."""

    def __init__(self, name: str, minutes: float, most: float, active: bool) -> None:
        super().__init__()
        self.name, self.minutes, self.most, self.active = name, minutes, most, active
        self.p = Para(words(set_aside_math(name), True), _style("bar", 11, 13.5, BOLD))

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        _, self.ph = self.p.wrap(w * 0.46, h)
        return w, max(self.ph, 14) + 11

    def draw(self) -> None:
        c, x0 = self.canv, self.w * 0.5
        mid = (max(self.ph, 14) + 11) / 2
        flip = mirrored()
        self.p.drawOn(c, self.w * 0.54 if flip else 0, mid - self.ph / 2)
        full = self.w - x0 - 16 * mm
        length = max(12, full * self.minutes / self.most)
        c.setFillColor(RED if self.active else HexColor("#eebcb6"))
        c.roundRect(self.w - x0 - length if flip else x0, mid - 6, length, 12, 6, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont(BOLD, 11)
        (c.drawString if flip else c.drawRightString)(0 if flip else self.w, mid - 4, f"{_minutes(self.minutes)} min")


class Dots(Flowable):
    """One dot per answer; the wrong idea's answers are full bubbles."""

    def __init__(self, on: int, total: int, across: int = 20) -> None:
        super().__init__()
        self.per = max(1, -(-total // 200))
        self.n, self.on, self.across = max(1, round(total / self.per)), round(on / self.per), across

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.step = min(w / self.across, 6.4 * mm)
        self.rows = -(-self.n // self.across)
        return w, self.rows * self.step + (11 if self.per > 1 else 0)

    def draw(self) -> None:
        c, s = self.canv, self.step
        top = self.rows * s + (11 if self.per > 1 else 0)
        for i in range(self.n):
            x, y = (i % self.across) * s, top - (i // self.across + 1) * s
            if i < self.on:
                c.drawImage(_ball(True), x + s * 0.06, y + s * 0.06, s * 0.88, s * 0.88, mask="auto")
            else:
                c.setFillColor(HexColor("#dfb7b3"))
                c.circle(x + s / 2, y + s / 2, s * 0.12, stroke=0, fill=1)
        if self.per > 1:
            c.setFillColor(SOFT)
            c.setFont(SANS, 8)
            c.drawString(0, 0, f"Each bubble is about {self.per} answers")


def panel(rows: list[Flowable], width: float, fill: Color = TINT, pad: float = 13, radius: float = 13, gap: float = 0) -> Table:
    """A rounded box that can run over a page break between its rows."""
    t = Table([[r] for r in rows], colWidths=[width], splitByRow=1, spaceBefore=6, spaceAfter=11)
    last = len(rows) - 1
    t.setStyle([
        ("BACKGROUND", (0, 0), (-1, -1), fill), ("ROUNDEDCORNERS", [radius] * 4),
        ("LEFTPADDING", (0, 0), (-1, -1), pad + 3), ("RIGHTPADDING", (0, 0), (-1, -1), pad + 3),
        ("TOPPADDING", (0, 0), (-1, -1), gap), ("BOTTOMPADDING", (0, 0), (-1, -1), gap),
        ("TOPPADDING", (0, 0), (-1, 0), pad), ("BOTTOMPADDING", (0, last), (-1, last), pad),
    ])
    return t


def _across(rows: list[list[Any]], widths: list[float], **kw: Any) -> Table:
    """A table whose first column is where reading starts: on the right for Arabic."""
    if mirrored():
        rows, widths = [r[::-1] for r in rows], widths[::-1]
    return Table(rows, colWidths=widths, **kw)


# ---------------------------------------------------------------- lesson text to flowables

_OPTION = re.compile(r"\n\s*(?:[-*+]\s+)?\(?([A-Fa-f])[).]\s+")
_ANSWER = re.compile(r"^\s*(?:the\s+)?(?:correct\s+)?" + ANSWERS.pattern + r"\s*(?:key)?\s*[:：.–-]", re.I)
# "Listen for" opens the answer a teacher should hear, after a question put to the class.
_TEACHER_NOTE = re.compile(r"^\s*(?:(?:instructor|teacher|teaching)(?:[’']s)?\s+(?:note|tip)s?\b|(?:what to )?listen for\b)", re.I)


def _for_teacher(node: Node) -> bool:
    """A quote that opens with a bold label is a teacher's note, whatever the language."""
    if _TEACHER_NOTE.match(node.text()):
        return True
    if node.text().lstrip().startswith(tuple(MISTAKE.values())):
        return False  # students need these most
    first = next((k for b in node.blocks()[:1] for k in b.kids if not isinstance(k, str) or k.strip()), None)
    return node.tag == "blockquote" and isinstance(first, Node) and first.tag == "strong" and (first.text().strip().endswith((":", "：")) or node.text().strip()[len(first.text()) :].startswith((":", " :", "：")))


def _options(words: list) -> tuple[list, list[tuple[str, list]]]:
    """Split 'stem / a) … / b) …' written as plain lines."""
    stem: list = []
    found: list[tuple[str, list]] = []
    for i, w in enumerate(words):
        into = found[-1][1] if found else stem
        if not isinstance(w, str):
            into.append(w)
            continue
        text = "\n" + w if i == 0 else w  # a choice may open the very first line
        at = 0
        for m in _OPTION.finditer(text):
            (found[-1][1] if found else stem).append(text[at : m.start()])
            found.append((m.group(1).upper(), []))
            at = m.end()
        (found[-1][1] if found else stem).append(text[at:])
    letters = [k for k, _ in found]
    if len(found) < 2 or letters != list("ABCDEF")[: len(letters)]:
        return words, []
    return stem, found


class Setter:
    """Turns one lesson's Markdown into flowables."""

    def __init__(self, width: float, cites: set[str], student: bool, simple: bool = False) -> None:
        # `simple` avoids boxes and tables, which can't break inside one very tall row.
        self.w, self.cites, self.student, self.simple = width, cites, student, simple

    def para(self, node: Node | list, style: ParagraphStyle = BODY, most: float | None = None) -> Paragraph | None:
        ink = style.textColor
        media.setting((round(ink.red * 255), round(ink.green * 255), round(ink.blue * 255)), most or self.w - 62)  # a list item in a box is the narrowest
        text = inline(node, self.cites, style.fontName == BOLD, style.fontSize).strip()
        return Para(text, style) if text else None

    def blocks(self, nodes: list[Node], quiz: bool = False, width: float | None = None) -> list[Flowable]:
        out: list[Flowable] = []
        w = width or self.w
        for n in nodes:
            text = n.text().strip()
            if self.student and n.tag in ("p", "blockquote") and (_for_teacher(n) or (quiz and _ANSWER.match(text))):
                continue
            if n.tag == "p":
                if (latex := displayed(text)) is not None:
                    out.append(media.Equation(latex))
                    continue
                shots = [k for k in n.blocks() if k.tag == "img"]
                for shot in shots:
                    out += self.picture(shot)
                p = self.para([k for k in n.kids if k not in shots])
                if p:
                    out.append(p)
            elif n.tag in ("h3", "h4", "h5", "h6", "h1"):
                p = self.para(n, H3 if n.tag in ("h3", "h1") else H4)
                if p:
                    out.append(p)
            elif n.tag in ("ul", "ol"):
                out += self.list(n, quiz, w)
            elif n.tag == "blockquote":
                inner = [f for f in self.blocks(n.blocks(), quiz, w - 34)]
                if inner:
                    out += inner if self.simple else [panel(inner, w)]
            elif n.tag == "pre":
                kind = next((k.attrs.get("class", "") for k in n.blocks()), "")
                out += self.diagram(n.text(), w) if "mermaid" in kind or "figure" in kind else [self.code(n.text(), w)]
            elif n.tag == "table":
                t = self.table(n, w)
                if t:
                    out += t if isinstance(t, list) else [t]
            elif n.tag == "hr":
                out.append(Spacer(1, 8))
            else:
                p = self.para(n)
                if p:
                    out.append(p)
        return out

    def picture(self, node: Node) -> list[Flowable]:
        data = media.fetch(node.attrs.get("src", ""))
        if data:
            try:
                return [media.Picture(data)]
            except (OSError, ValueError):
                pass
        said = node.attrs.get("alt", "")
        return [panel([Para(words(said), NOTE)], self.w)] if said else []

    def diagram(self, source: str, w: float) -> list[Flowable]:
        drawn = media.diagram(source)
        if (figure := figures.parse(source) if source.lstrip().startswith("{") else None) and drawn is not None:
            said = Para(f"{fonts(tidy(figures.heading(figure)) + '.', True)} {fonts(tidy(figure['caption']))}", CAPTION)
            tall = drawn.wrap(w, 10_000)[1]
            return [Captioned(drawn, said)] if tall < 560 else [panel([Para(words(line), NOTE) for line in media.diagram_lines(source)], w), said]
        if drawn is not None and drawn.wrap(w, 10_000)[1] < 560:
            return [drawn]
        rows = [Para(words(line), NOTE) for line in media.diagram_lines(source)]
        return [panel(rows, w)] if rows else []

    def code(self, text: str, w: float) -> Table:
        rows = []
        for line in text.expandtabs(4).rstrip("\n").split("\n"):
            lead = len(line) - len(line.lstrip(" "))
            rows.append(Para("&nbsp;" * lead + re.sub(r" {2,}", lambda m: "&nbsp;" * len(m.group()), fonts(line.strip(), mono=True)) or "&nbsp;", CODE))
        return panel(rows, w, NIGHT, 12)

    def table(self, n: Node, w: float) -> Table | list[Flowable] | None:
        rows = [r for part in n.blocks() for r in (part.blocks() if part.tag in ("thead", "tbody") else [part]) if r.tag == "tr"]
        cells = [[c for c in r.blocks() if c.tag in ("th", "td")] for r in rows]
        across = max((len(r) for r in cells), default=0)
        if not across:
            return None
        if self.simple:
            return [p for r in cells for c in r if (p := self.para(c))]
        # Column widths follow their longest text, within reason.
        weight = [max([min(60, len(r[i].text())) for r in cells if i < len(r)] + [6]) ** 0.7 for i in range(across)]
        widths = [w * x / sum(weight) for x in weight]
        # No column narrower than its longest word, as far as the page allows.
        need = [min(w * 0.45, max([stringWidth(x, BOLD, 9.6) for r in cells if i < len(r) for x in words_only(r[i].text()).split()] + [12]) + 20) for i in range(across)]
        if sum(need) < w:
            short = [max(0.0, n - x) for n, x in zip(need, widths)]
            spare = [max(0.0, x - n) for n, x in zip(need, widths)]
            give = sum(short) / (sum(spare) or 1)
            widths = [n if s else x - p * give for n, x, s, p in zip(need, widths, short, spare)]
        head, cell, left, right = CELL_HEAD, CELL, 10, 8
        if sum(need) >= w:  # many columns: smaller letters read better than words broken in two
            left, right = 5, 4
            longest = [n - 20 for n in need]
            k = max(0.68, min(1.0, (w - (left + right + 1) * across) / sum(longest)))
            widths = [x * k + left + right + 1 for x in longest]
            widths = [x * w / sum(widths) for x in widths]
            head, cell = (ParagraphStyle(s.name, parent=s, fontSize=s.fontSize * k, leading=s.leading * k) for s in (CELL_HEAD, CELL))
        data = [
            [self.para(c, head if y == 0 else cell, widths[x] - left - right) or "" for x, c in enumerate(r)] + [""] * (across - len(r)) for y, r in enumerate(cells)
        ]
        t = _across(data, widths, repeatRows=1, spaceBefore=6, spaceAfter=12)
        t.setStyle([
            ("ROUNDEDCORNERS", [11] * 4), ("BACKGROUND", (0, 0), (-1, 0), RED), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [BLUSH, TINT]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), left), ("RIGHTPADDING", (0, 0), (-1, -1), right),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ])
        return t

    def list(self, n: Node, quiz: bool, w: float) -> list[Flowable]:
        out: list[Flowable] = []
        try:
            number = int(n.attrs.get("start") or 1)
        except ValueError:
            number = 1
        items = [k for k in n.blocks() if k.tag == "li"]
        for i, item in enumerate(items):
            words, nested = loose(item)
            whole = item.text().strip()
            if self.student and quiz and _ANSWER.match(whole):
                continue
            stem, choices = _options(words) if n.tag == "ol" else (words, [])
            rest: list[Node] = []
            for b in nested:
                inner = [k for k in b.blocks() if k.tag == "li"] if b.tag in ("ul", "ol") else []
                lettered = [re.match(r"\s*\(?([A-Fa-f])[).]\s+", k.text()) for k in inner]
                if not choices and len(inner) >= 2 and all(lettered):
                    for k, m in zip(inner, lettered):
                        ws = loose(k)[0]
                        ws[0] = re.sub(r"^\s*\(?[A-Fa-f][).]\s+", "", ws[0]) if isinstance(ws[0], str) else ws[0]
                        choices.append((m.group(1).upper(), ws))
                elif not choices and quiz and b.tag in ("ul", "ol") and 2 <= len(inner) <= 6 and n.tag == "ol":
                    choices = [("ABCDEF"[j], loose(k)[0]) for j, k in enumerate(inner)]
                elif not choices and b.tag == "p" and _options(b.kids)[1]:
                    choices = _options(b.kids)[1]
                else:
                    rest.append(b)
            gutter = 20
            body: list[Flowable] = []
            p = self.para(stem, _style("li", 11, 16.2) if not quiz else _style("lq", 11.4, 16.4, BOLD if choices else SANS))
            if p:
                body.append(p)
            if choices:
                body.append(Spacer(1, 5))
                t = _across([[Letter(key), self.para(ws, _style("opt", 10.8, 15)) or ""] for key, ws in choices], [23, w - gutter - 23])
                t.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)])
                body.append(t)
            body += self.blocks(rest, quiz, w - gutter)
            if quiz and self.student and not choices:
                body.append(Rules(3))
            if n.tag == "ol":
                tag: Any = Para(f"{number + i}", _style("num", 11, 16.2, BOLD, MID))
            else:
                tag = Bullet()
            row = _across([[tag, body or ""]], [gutter, w - gutter], spaceAfter=9 if quiz else 3)
            row.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)])
            # A Table row can't break across pages, so long items are set without one.
            if (quiz or len(whole) < 900) and not self.simple:
                out.append(row)
            else:
                out += body
        out.append(Spacer(1, 6))
        return out


class Captioned(Flowable):
    """A figure with its caption, as one piece. Unlike KeepTogether, it also fits inside boxes and list items."""

    def __init__(self, drawing: Flowable, caption: Flowable) -> None:
        super().__init__()
        self.parts = drawing, caption

    def getSpaceBefore(self) -> float:
        return 8

    def getSpaceAfter(self) -> float:
        return 14

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.tall = [p.wrap(w, 10_000)[1] for p in self.parts]
        return w, sum(self.tall) + 9

    def draw(self) -> None:
        self.parts[1].drawOn(self.canv, 0, 0)
        self.parts[0].drawOn(self.canv, 0, self.tall[1] + 9)


class Bullet(Flowable):
    def wrap(self, w: float = 8, *_: float) -> tuple[float, float]:
        self.width = w if mirrored() else 8
        return self.width, 14

    def draw(self) -> None:
        self.canv.setFillColor(MID)
        self.canv.circle(self.width - 3.2 if mirrored() else 3.2, 5.4, 2.3, stroke=0, fill=1)


# ---------------------------------------------------------------- the lesson

@dataclass
class Part:
    title: str
    minutes: float | None
    body: str
    active: bool
    optional: bool
    kind: str = ""

    @property
    def quiz(self) -> bool:
        return self.kind in ("check", "practice") if self.kind else bool(re.search(r"knowledge check|quiz|check your|questions", self.title, re.I))


def parts_of(content: str, student: bool, plan: dict[str, Any] | None = None) -> tuple[str, list[Part]]:
    """(text before the first section, sections)"""
    intro, out = "", []
    kinds = kinds_from(plan)
    for heading, body in split_sections(content):
        if heading == "Introduction" and not out and not re.search(r"^##\s+Introduction\s*$", content, re.M):
            intro = body
            continue
        if re.match(r"references\b", heading, re.I) or (student and ANSWERS.match(heading.strip())):
            continue
        m = MINUTES.search(heading)
        minutes = (float(m.group(1)) + float(m.group(2) or m.group(1))) / 2 if m else None
        kind = kinds.get(bare(heading).casefold(), "")
        optional = kind == "watch" if kind else bool(OPTIONAL.search(heading))
        active = kind in ACTIVE_KINDS if kind else bool(ACTIVE.search(heading))
        title = re.sub(r"\s*\((?:optional|not counted)[^)]*\)", "", MINUTES.sub("", heading), flags=re.I).strip(" :-–")
        out.append(Part(title or heading, None if optional else minutes, body, active, optional, kind))
    return intro, out


_LABELS = ("learning objective", "time", "before you start", "format", "prerequisites")


def _facts(intro: str) -> tuple[dict[str, str], str]:
    """Pull '**Label:** value' lines out of the introduction."""
    found: dict[str, str] = {}
    rest = []
    for line in intro.split("\n"):
        pieces = re.findall(r"\*\*([^*:：]{2,40})[:：]\*\*\s*([^*]+?)(?=\s*(?:[·|]\s*)?\*\*|$)", line)
        if pieces and line.strip().startswith("**"):
            for k, v in pieces:
                # The writer always gives these three lines in this order, with translated labels.
                name = k.strip().lower() if k.strip().lower() in _LABELS else _LABELS[min(len(found), 2)]
                found[name] = v.strip(" ·|")
        else:
            rest.append(line)
    return found, "\n".join(rest).strip()


EXPLAINS = ("hook", "refresher", "explain", "example", "recap")  # a "Solution" here is part of the explanation


def _answers_at(tags: list[tuple[int, str]], kind: str) -> int | None:
    """Where the answers start, given (heading level or 0, text) for each block.

    The writer closes checks and practice with one answers heading, so in those sections a
    heading in a language we don't recognise still counts.
    """
    heads = [i for i, (level, _) in enumerate(tags) if level >= 3]
    named = [i for i in heads if ANSWERS.search(tags[i][1])]
    bold = [i for i, (level, text) in enumerate(tags) if not level and re.fullmatch(r"\s*" + ANSWERS.pattern + r"(?:\s+key)?\s*[:：]?\s*", text, re.I)]
    if named or bold:
        return min(named + bold)
    return heads[-1] if kind in ("check", "practice") and heads else None


def _drop_answers(nodes: list[Node], kind: str = "") -> list[Node]:
    if kind in EXPLAINS:
        return nodes  # the "Solution" of a worked example is what students are meant to read
    if kind in ("check", "practice"):
        at = _answers_at([(int(n.tag[1]) if re.fullmatch(r"h[1-6]", n.tag) else 0, n.text()) for n in nodes], kind)
        return nodes if at is None else nodes[:at]
    out, skip = [], 0
    for n in nodes:
        level = int(n.tag[1]) if re.fullmatch(r"h[1-6]", n.tag) else 0
        if level and skip and level <= skip:
            skip = 0
        if level and ANSWERS.search(n.text()):
            skip = level
        if not skip and not (n.tag == "p" and re.fullmatch(r"\s*" + ANSWERS.pattern + r"(?:\s+key)?\s*[:：]?\s*", n.text(), re.I)):
            out.append(n)
        elif not level and not skip:
            skip = 6  # "**Answer key**" written as a bold line instead of a heading
    return out


def _date(ts: float | None) -> str:
    if not ts:
        return ""
    t = time.localtime(ts)
    return f"{t.tm_mday} {time.strftime('%B %Y', t)}"


def _day(ts: float | None, language: str | None) -> str:
    """A date in words for English, in numbers elsewhere (month names would need every language)."""
    if not ts or (language or "en") == "en":
        return _date(ts)
    return time.strftime("%d.%m.%Y", time.localtime(ts))


def checked_lines(lesson: dict[str, Any]) -> list[str]:
    """What has and hasn't been checked, in plain words."""
    lang = lesson.get("language")
    say, out = phrases(lang), []
    facts = lesson.get("qc_facts")
    if (lesson.get("research") or {}).get("thin"):
        out.append(say["thin"])
    if facts:
        counts = facts.get("counts") or {}
        claims = facts.get("claims") or []
        total = sum(counts.values()) or len(claims)
        good = counts.get("supported", 0) + counts.get("well_established", 0) if counts else sum(1 for c in claims if c["verdict"] in ("supported", "well_established"))
        line = say["claims"].format(n=total, date=_day(facts.get("ran_at"), lang), good=good)
        comma, stop = {"zh": ("，", "。"), "ar": ("، ", "."), "hi": (", ", "।")}.get(lang or "", (", ", "."))
        out.append(line + (comma + say["flagged"].format(n=total - good) if total > good else "") + stop)
        if facts.get("content_hash") != content_hash(lesson["content"]):
            out.append(say["edited"])
    else:
        out.append(say["unchecked"])
    still = [i for r in (facts, lesson.get("qc_teaching"), lesson.get("qc_class")) if r for i in r["issues"] if i["status"] == "open"]
    if still:
        out.append(say["open"].format(n=len(still), k=sum(1 for i in still if i["severity"] == "high")))
    return out


def warnings_for(lesson: dict[str, Any], o: Options) -> list[str]:
    """Things to tell the teacher before they print."""
    out = []
    if unreadable(lesson["content"] + lesson["title"]) > 0.02:
        out.append("This lesson uses an alphabet the PDF fonts can’t print yet, so some letters will be missing.")
    if (lesson.get("research") or {}).get("thin"):
        out.append("Few reliable sources were found for this topic, so check the facts with extra care.")
    if not lesson.get("qc_facts"):
        out.append("The facts have not been checked yet.")
    if o.student and ANSWERS.search(re.sub(r"^#+ .*$", "", lesson["content"], flags=re.M)):
        out.append("Answers are left out of the handout. Read it through once in case one is written in an unusual way.")
    return out


class Doc(BaseDocTemplate):
    def __init__(self, out: BytesIO, o: Options, title: str, subject: str, edition: str, first: Any, language: str = "en") -> None:
        w, h = o.size
        super().__init__(out, pagesize=o.size, title=title, author="Lectern", subject=subject, creator="Lectern", lang=language)
        self.o, self.name, self.label = o, title, edition
        side = RIGHT if mirrored() else LEFT  # the wide margin holds the bubbles, on the side where reading starts
        self.addPageTemplates([
            PageTemplate("cover", [Frame(side, FOOT, w - LEFT - RIGHT, h - FOOT - TOP, 0, 0, 0, 0)], onPage=first),
            PageTemplate("page", [Frame(side, FOOT, w - LEFT - RIGHT, h - FOOT - TOP, 0, 0, 0, 0)], onPage=self.foot),
        ])

    def foot(self, c: Any, _: Any) -> None:
        w, flip = self.o.size[0], mirrored()
        at = (lambda x: w - x) if flip else (lambda x: x)
        c.saveState()
        draw_mark(c, w - 16 * mm - 13 if flip else 16 * mm, 10.2 * mm, 13, RED)
        name = self.name if len(self.name) < 70 else self.name[:68] + "…"
        line_of_text(c, name, at(LEFT), 11.5 * mm, 8.5, SOFT, "right" if flip else "left", most=w - LEFT - RIGHT - 60 * mm)
        line_of_text(c, self.label, at(w - RIGHT - 9 * mm), 11.5 * mm, 8.5, SOFT, "left" if flip else "right")
        c.setFont(BOLD, 9.5)
        c.setFillColor(RED)
        (c.drawString if flip else c.drawRightString)(at(w - RIGHT), 11.5 * mm, str(c.getPageNumber()))
        c.restoreState()


def _fit(text: str, width: float, height: float, colour: Color, sizes: tuple[int, ...]) -> tuple[Paragraph, float]:
    longest = 1 if has_han(text) else max((len(w) for w in text.split()), default=1)
    for size in sizes:
        p = Para(fonts(tidy(text), True), _style("title", size, size * 1.0, BOLD, colour))
        _, h = p.wrap(width, 10_000)
        if h <= height and longest * size * 0.54 <= width:
            break
    return p, h


def _cover(lesson: dict[str, Any], parts: list[Part], o: Options, c: Any, _: Any) -> None:
    w, h = o.size
    full = o.ink == "full"
    say = phrases(lesson.get("language"))
    timed = [p for p in parts if p.minutes]
    px = 150 / 72
    top = 0.60  # share of the page the bubbles may use
    where = art.pack([p.minutes or 0 for p in timed], w * 0.07 * px, 26 * mm * px, w * 0.93 * px, h * top * px, lesson["title"])
    if full:
        picture = art.glass(round(w * px), round(h * px), lesson["title"], where, rib=32)
        c.drawImage(ImageReader(BytesIO(picture)), 0, 0, w, h)
    tone = white if full else INK
    for (x, y, r), p in zip(where, timed):
        cx, cy, cr = x / px, h - y / px, r / px
        if not full:
            c.drawImage(_ball(p.active), cx - cr, cy - cr, cr * 2, cr * 2, mask="auto")
        ink = white if full or p.active else RED
        size = min(cr * 0.62, 46)
        c.setFillColor(ink)
        c.setFont(BOLD, size)
        named = cr > 30
        c.drawCentredString(cx, cy + (size * 0.02 if named else -size * 0.33), _minutes(p.minutes or 0))
        if named:
            name = Para(words(set_aside_math(p.title), True, 8), _style("b", min(10.5, cr * 0.16), min(12, cr * 0.185), BOLD, ink, alignment=1))
            _, nh = name.wrap(cr * 1.45, 400)
            if nh < cr * 0.74:
                name.drawOn(c, cx - cr * 0.725, cy - size * 0.18 - nh)
            else:
                c.setFont(SANS, min(10.5, cr * 0.16))
                c.drawCentredString(cx, cy - size * 0.42, "min")
    draw_mark(c, 15 * mm, h - 24 * mm, 25, white if full else RED)
    c.setFillColor(white if full else RED)
    c.setFont(BOLD, 17)
    c.drawString(26 * mm, h - 21.4 * mm, "Lectern")
    line_of_text(c, say["student" if o.student else "teacher"], w - 18 * mm, h - 21 * mm, 11, white if full else RED, "right")

    x, wide = 18 * mm, w - 36 * mm
    floor = 20 * mm
    line = Para(fonts(tidy(lesson["objective"])), _style("o", 14.5, 19.5, colour=tone))
    _, lh = line.wrap(wide * 0.86, 400)
    total = sum(p.minutes or 0 for p in timed)
    meta = ", ".join(t for t in (f"{_minutes(total)} min" if total else "", lesson.get("audience") or "") if t)
    base = floor + (22 if meta else 0)
    if meta:
        m = Para(fonts(tidy(meta), True), _style("m", 11.5, 15, BOLD, tone))
        m.wrap(wide, 40)
        m.drawOn(c, x, floor - 3)
    line.drawOn(c, x + (wide * 0.14 if mirrored() else 0), base)
    title, th = _fit(lesson["title"], wide, h * (1 - top) - (base + lh + 17) - 4 * mm, tone, (62, 54, 47, 41, 36, 31, 27, 23, 19))
    title.drawOn(c, x - 1.5, base + lh + 17)


def build(lesson: dict[str, Any], o: Options) -> bytes:
    set_language(lesson.get("language"))
    try:
        return _build(lesson, o, simple=False)
    except LayoutError:
        # A table cell or list item taller than a page. Set it plainly instead of failing.
        return _build(lesson, o, simple=True)


def _build(lesson: dict[str, Any], o: Options, simple: bool) -> bytes:
    intro, parts = parts_of(lesson["content"], o.student, lesson.get("plan"))
    lang = lesson.get("language") or "en"
    say = phrases(lang)
    facts, intro = _facts(intro)
    width = o.size[0] - LEFT - RIGHT
    research = lesson.get("research") or {}
    ids = cited_ids(lesson["content"])
    known = [s for kind in ("web", "books", "videos") for s in research.get(kind, []) if s["id"] in ids]
    further = [b for b in research.get("books", []) if b["id"] not in ids]
    cites = {s["id"] for s in known}
    setter = Setter(width, cites, o.student, simple)

    out = BytesIO()
    doc = Doc(out, o, lesson["title"], lesson["objective"], say["student" if o.student else "teacher"], partial(_cover, lesson, parts, o), lang)
    story: list[Flowable] = [NextPageTemplate("page"), PageBreak()]

    timed = [p for p in parts if p.minutes]
    story += [Para(fonts(say["you_can" if o.student else "students_can"], True), H4), Para(words(set_aside_math(_can(facts.get("learning objective") or lesson["objective"])), size=LEAD.fontSize), LEAD)]
    if timed:
        total = sum(p.minutes or 0 for p in timed)
        story += [Spacer(1, 12), Para(fonts(say["plan"].format(n=_minutes(total)), True), H3)]
        story += [Bar(p.title, p.minutes or 0, max(q.minutes or 0 for q in timed), p.active) for p in timed]
        if any(p.active for p in timed) and not all(p.active for p in timed):
            story.append(Para(fonts(say["bars"]), SMALL))
    before = facts.get("before you start") or facts.get("prerequisites")
    if before:
        story += [Spacer(1, 8), Para(fonts(say["before"], True), H3), Para(inline(parse(before).blocks()[0], cites), BODY)]
    if not o.student:
        rows: list[Flowable] = [Para(fonts(say["checked"], True), H4)] + [Para(fonts(tidy(t)), NOTE) for t in checked_lines(lesson)]
        story += [Spacer(1, 6), panel(rows, width)]
    if intro:
        story += setter.blocks([n for n in parse(intro).blocks() if n.tag != "h1"])

    for i, p in enumerate(parts):
        nodes = parse(p.body).blocks()
        story += [CondPageBreak(62 * mm), SectionHead(p.title, p.minutes, f"s{i}")]
        if o.student:
            nodes = _drop_answers(nodes, p.kind)
        body = setter.blocks(nodes, p.quiz)
        if not o.student and not simple:
            body = _key_panel(body, width, p.kind)
        story += body
        if o.student and p.active and not p.quiz:
            story += [KeepTogether([Para(fonts(say["work"], True), H4), Rules(9)])]

    if known:
        story += [CondPageBreak(60 * mm), SectionHead(say["sources"], None, "sources")]
        if research.get("collected_at"):
            story.append(Para(fonts(say["read_on"].format(date=_day(research["collected_at"], lang))), SMALL))
            story.append(Spacer(1, 6))
        story += [_source(s, width, say) for s in known]
    if further:
        story += [Para(fonts(say["further"], True), H3)] + [_source(s, width, say) for s in further]
    doc.build(story)
    return out.getvalue()


def _can(objective: str) -> str:
    text = re.sub(r"^(?:by the end[^,]*,\s*)?(?:you|students|learners)\s+(?:will be able to|can|should be able to)\s+", "", objective.strip(), flags=re.I)
    return text[:1].lower() + text[1:] if not text[:2].isupper() and len(text) > 1 else text


def _key_panel(body: list[Flowable], width: float, kind: str) -> list[Flowable]:
    """Set everything from the answers heading on in a tinted box."""
    if kind in EXPLAINS:
        return body
    tags = [
        (3 if isinstance(f, Paragraph) and f.style.name == "h3" else 0, f.getPlainText() if isinstance(f, Paragraph) else "") for f in body
    ]
    at = _answers_at(tags, kind)
    if at is None:
        return body
    rest = [x for x in body[at:] if not isinstance(x, Spacer)]
    for x in rest:
        if isinstance(x, Table) and len(x._argW) == 2:
            wide = 0 if mirrored() else 1
            x._argW[wide] = width - 32 - x._argW[1 - wide]
        elif isinstance(x, Table) and sum(x._argW) > width - 32:
            x._argW = [a * (width - 32) / sum(x._argW) for a in x._argW]
    return body[:at] + [CondPageBreak(45 * mm), Spacer(1, 6), panel(rest, width, gap=2)]


def _source(s: dict[str, Any], width: float, say: dict[str, str]) -> Table:
    who = ", ".join(s.get("authors") or []) or s.get("domain") or s.get("channel") or ""
    if s.get("year"):
        who += f", {s['year']}"
    own = s.get("kind") == "upload"
    kind = {"B": say["book"], "V": say["video"]}.get(s["id"][0], say["yours"] if own else s.get("tier_label") or "")
    url = s.get("url") or ""
    shown = re.sub(r"^https?://(www\.)?", "", url)
    shown = shown if len(shown) < 78 else shown[:75] + "…"
    link = f'<a href="{fonts(url)}" color="#8a0b1f"><u>{fonts(shown)}</u></a>' if re.match(r"https?://", url) and not own else ""
    rows = [Para(f'<a name="ref-{s["id"]}"/>{fonts(tidy(s["title"]), True)}', _style("st", 11, 15, BOLD)), Para(fonts(tidy(". ".join(t for t in (who, kind) if t))), SMALL)]
    if link:
        rows.append(Para(link, SMALL))
    t = _across([[Para(s["id"], _style("si", 11, 15, BOLD, MID)), rows]], [28, width - 28], spaceAfter=9)
    t.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)])
    return t


# ---------------------------------------------------------------- the class report

def _plain(text: str) -> str:
    """One passage as inline text, without source codes that lead nowhere here."""
    blocks = parse(CITE.sub("", text)).blocks()
    return re.sub(r"\s+([.,;:])", r"\1", " ".join(inline(b, set()) or fonts(b.text()) for b in blocks)) or "&nbsp;"


def report(lesson: dict[str, Any], quiz: dict[str, Any], r: dict[str, Any], o: Options) -> bytes:
    """What a class's answers showed. Counts only, and no names, because Lectern has none."""
    set_language("en")  # the report's own words are English; the class's words are set in their own script
    flagged = [f for f in r["findings"] if f["flagged"]]
    n = len(flagged)
    title = "Too few answers to be sure" if r["small_group"] else "No wrong idea stood out" if not n else f"{['', 'One', 'Two', 'Three'][n] if n < 4 else n} idea{'s' if n > 1 else ''} didn’t land"
    width = o.size[0] - LEFT - RIGHT
    band = 74 * mm

    def head(c: Any, _: Any) -> None:
        w, h = o.size
        full = o.ink == "full"
        if full:
            px = 150 / 72
            sizes = [max(f["choices"], 0.6) for f in r["findings"]]
            where = art.pack(sizes, w * 0.60 * px, 5 * mm * px, w * 0.97 * px, (band - 5 * mm) * px, lesson["title"])
            c.drawImage(ImageReader(BytesIO(art.glass(round(w * px), round(band * px), lesson["title"], where, 32, 1.3))), 0, h - band, w, band)
            for (x, y, rad), f in zip(where, r["findings"]):
                c.setFillColor(white)
                size = min(rad / px * 0.8, 40)
                c.setFont(BOLD, size)
                c.drawCentredString(x / px, h - y / px - size * 0.34, str(f["choices"]))
        tone = white if full else INK
        draw_mark(c, 15 * mm, h - 23 * mm, 22, white if full else RED)
        p, ph = _fit(title, w * 0.50, 36 * mm, tone, (38, 34, 30, 26, 22))
        p.drawOn(c, 18 * mm, h - band + 19 * mm)
        s = Para(fonts(tidy(lesson["title"])), _style("rs", 12, 15, colour=tone))
        s.wrap(w * 0.5, 40)
        s.drawOn(c, 18 * mm, h - band + 10 * mm)
        doc.foot(c, None)

    out = BytesIO()
    doc = Doc(out, o, f"{lesson['title']}: class report", title, "Class report", head)
    number = {q["id"]: i for i, q in enumerate(quiz["questions"], 1)}
    story: list[Flowable] = [NextPageTemplate("page"), Spacer(1, band - TOP + 10 * mm)]
    who = f"{r['respondents']} {'student' if r['respondents'] == 1 else 'students'}, {len(quiz['questions'])} questions, {_date(quiz['created_at'])}."
    story.append(Para(who + (" With fewer than 10 students, read these as raw counts, not a pattern." if r["small_group"] else ""), BODY))
    if r["to_settle"]:
        k = len(r["to_settle"])
        story.append(Para(f"{k} unclear {'mark counts' if k == 1 else 'marks count'} as unanswered until settled in Lectern.", SMALL))

    rows = {x["misconception_id"]: x for x in (r["comparison"] or {}).get("rows", [])}
    for f in r["findings"]:
        row = rows.get(f["misconception_id"])
        block: list[Flowable] = [Spacer(1, 14), Para(fonts(tidy(f"“{f['text']}”"), True), _style("idea", 17, 20, BOLD, spaceAfter=4))]
        if f["rate"] is None:
            block.append(Para("No answers to count.", BODY))
        else:
            count = f'<font name="{BOLD}" size="24" color="#8a0b1f">{f["choices"]}</font> of {f["answers"]} answers'
            if row:
                b = row["before"]
                count += f'. First quiz: <font name="{BOLD}">{b["choices"]} of {b["answers"]}</font>' + (". Changed after the repair." if row["repaired"] else ".")
            block += [Para(count, _style("count", 11, 28, spaceAfter=4)), Dots(f["choices"], f["answers"]), Spacer(1, 5)]
        by = ". ".join(f"Question {number[q['question_id']]}: {q['choices']} of {q['answers']}" for q in f["questions"] if not q["excluded"] and q["question_id"] in number)
        if by:
            block.append(Para(by + ".", SMALL))
        if f["excerpt"]:
            block.append(panel([Para("Linked passage" + (" before the repair" if row and row["repaired"] else ""), H4), Para(_plain(f["excerpt"]), NOTE)], width))
        story.append(KeepTogether(block))

    if r["comparison"] and r["comparison"]["notes"]:
        story += [Para("Reading the comparison", H3)] + [Para(fonts(tidy(x)), NOTE) for x in r["comparison"]["notes"]]

    story += [Spacer(1, 10), CondPageBreak(70 * mm), Para("Question by question", _style("qq", 21, 26, BOLD, spaceAfter=6, keepWithNext=1))]
    for i, q in enumerate(quiz["questions"], 1):
        c = r["counts"].get(q["id"], {})
        left_out = " (left out as confusing)" if q["id"] in r["excluded"] else ""
        lines = []
        for op in q["options"]:
            lines.append([Letter(op["key"], op["correct"]), Para(fonts(tidy(op["text"]), op["correct"]), _style("rp", 10.4, 14, BOLD if op["correct"] else SANS)), Para(str(c.get(op["key"], 0)), _style("rn", 11, 14, BOLD, alignment=TA_RIGHT))])
        t = Table(lines, colWidths=[24, width - 64, 40])
        t.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)])
        rest: list[Flowable] = [Para(f"{c['blank']} left it blank.", SMALL)] if c.get("blank") else []
        story.append(KeepTogether([Para(f"{i}. {fonts(tidy(q['text']), True)}{left_out}", _style("qh", 11.6, 16, BOLD, spaceBefore=10, spaceAfter=4)), t, *rest]))
    doc.build(story)
    return out.getvalue()
