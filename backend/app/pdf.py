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
from reportlab.platypus.doctemplate import LayoutError
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table,
)

from . import pdf_art as art
from .checks import cited_ids
from .pdf_text import CITE, BOLD, ITALIC, MONO, SANS, Node, fonts, inline, loose, parse, tidy, unreadable
from .pipeline import content_hash
from .timing import ACTIVE, MINUTES, OPTIONAL, split_sections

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
        self.p = Paragraph(fonts(tidy(title), True), H2)

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w, self.h = self.p.wrap(w, h)
        return w, self.h + 9

    def getSpaceBefore(self) -> float:
        return 24

    def draw(self) -> None:
        c = self.canv
        c.bookmarkPage(self.anchor)
        c.addOutlineEntry(self.title, self.anchor, 0, closed=True)
        self.p.drawOn(c, 0, 9)
        if self.minutes is None:
            return
        d = min(23, 12.5 + self.minutes * 0.75) * mm
        x, y = -HANG + (23 * mm - d) / 2, 9 + self.h - 13 - d / 2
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

    def wrap(self, *_: float) -> tuple[float, float]:
        return self.size, self.size

    def draw(self) -> None:
        c, s = self.canv, self.size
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
        self.p = Paragraph(fonts(tidy(name), True), _style("bar", 11, 13.5, BOLD))

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        _, self.ph = self.p.wrap(w * 0.46, h)
        return w, max(self.ph, 14) + 11

    def draw(self) -> None:
        c, x0 = self.canv, self.w * 0.5
        mid = (max(self.ph, 14) + 11) / 2
        self.p.drawOn(c, 0, mid - self.ph / 2)
        full = self.w - x0 - 16 * mm
        length = max(12, full * self.minutes / self.most)
        c.setFillColor(RED if self.active else HexColor("#eebcb6"))
        c.roundRect(x0, mid - 6, length, 12, 6, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont(BOLD, 11)
        c.drawRightString(self.w, mid - 4, f"{_minutes(self.minutes)} min")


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


# ---------------------------------------------------------------- lesson text to flowables

_OPTION = re.compile(r"\n\s*(?:[-*+]\s+)?\(?([A-Fa-f])[).]\s+")
_ANSWER = re.compile(r"^\s*(?:the\s+)?(?:correct\s+)?answers?\b\s*(?:key)?\s*[:.–-]?", re.I)
_TEACHER_NOTE = re.compile(r"^\s*(?:instructor|teacher|teaching)(?:[’']s)?\s+(?:note|tip)s?\b", re.I)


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

    def para(self, node: Node | list, style: ParagraphStyle = BODY) -> Paragraph | None:
        text = inline(node, self.cites, style.fontName == BOLD).strip()
        return Paragraph(text, style) if text else None

    def blocks(self, nodes: list[Node], quiz: bool = False, width: float | None = None) -> list[Flowable]:
        out: list[Flowable] = []
        w = width or self.w
        for n in nodes:
            text = n.text().strip()
            if self.student and n.tag in ("p", "blockquote") and (_TEACHER_NOTE.match(text) or (quiz and _ANSWER.match(text))):
                continue
            if n.tag == "p":
                p = self.para(n)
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
                out.append(self.code(n.text(), w))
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

    def code(self, text: str, w: float) -> Table:
        rows = []
        for line in text.expandtabs(4).rstrip("\n").split("\n"):
            lead = len(line) - len(line.lstrip(" "))
            rows.append(Paragraph("&nbsp;" * lead + re.sub(r" {2,}", lambda m: "&nbsp;" * len(m.group()), fonts(line.strip(), mono=True)) or "&nbsp;", CODE))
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
        data = [
            [self.para(c, CELL_HEAD if y == 0 else CELL) or "" for c in r] + [""] * (across - len(r)) for y, r in enumerate(cells)
        ]
        t = Table(data, colWidths=widths, repeatRows=1, spaceBefore=6, spaceAfter=12)
        t.setStyle([
            ("ROUNDEDCORNERS", [11] * 4), ("BACKGROUND", (0, 0), (-1, 0), RED), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [BLUSH, TINT]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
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
                rows = [[Letter(key), self.para(ws, _style("opt", 10.8, 15)) or ""] for key, ws in choices]
                t = Table(rows, colWidths=[23, w - gutter - 23])
                t.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)])
                body.append(t)
            body += self.blocks(rest, quiz, w - gutter)
            if quiz and self.student and not choices:
                body.append(Rules(3))
            if n.tag == "ol":
                tag: Any = Paragraph(f"{number + i}", _style("num", 11, 16.2, BOLD, MID))
            else:
                tag = Bullet()
            row = Table([[tag, body or ""]], colWidths=[gutter, w - gutter], spaceAfter=9 if quiz else 3)
            row.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)])
            # A Table row can't break across pages, so long items are set without one.
            if (quiz or len(whole) < 900) and not self.simple:
                out.append(row)
            else:
                out += body
        out.append(Spacer(1, 6))
        return out


class Bullet(Flowable):
    def wrap(self, *_: float) -> tuple[float, float]:
        return 8, 14

    def draw(self) -> None:
        self.canv.setFillColor(MID)
        self.canv.circle(3.2, 5.4, 2.3, stroke=0, fill=1)


# ---------------------------------------------------------------- the lesson

@dataclass
class Part:
    title: str
    minutes: float | None
    body: str
    active: bool
    optional: bool


def parts_of(content: str, student: bool) -> tuple[str, list[Part]]:
    """(text before the first section, sections)"""
    intro, out = "", []
    for heading, body in split_sections(content):
        if heading == "Introduction" and not out and not re.search(r"^##\s+Introduction\s*$", content, re.M):
            intro = body
            continue
        if re.match(r"references\b", heading, re.I) or (student and re.match(r"answer(s| key)\b", heading, re.I)):
            continue
        m = MINUTES.search(heading)
        minutes = (float(m.group(1)) + float(m.group(2) or m.group(1))) / 2 if m else None
        optional = bool(OPTIONAL.search(heading))
        title = re.sub(r"\s*\((?:optional|not counted)[^)]*\)", "", MINUTES.sub("", heading), flags=re.I).strip(" :-–")
        out.append(Part(title or heading, None if optional else minutes, body, bool(ACTIVE.search(heading)), optional))
    return intro, out


def _facts(intro: str) -> tuple[dict[str, str], str]:
    """Pull '**Label:** value' lines out of the introduction."""
    found: dict[str, str] = {}
    rest = []
    for line in intro.split("\n"):
        pieces = re.findall(r"\*\*([^*:]{2,40}):\*\*\s*([^*]+?)(?=\s*(?:[·|]\s*)?\*\*|$)", line)
        if pieces and line.strip().startswith("**"):
            found.update({k.strip().lower(): v.strip(" ·|") for k, v in pieces})
        else:
            rest.append(line)
    return found, "\n".join(rest).strip()


def _drop_answers(nodes: list[Node]) -> list[Node]:
    out, skip = [], 0
    for n in nodes:
        level = int(n.tag[1]) if re.fullmatch(r"h[1-6]", n.tag) else 0
        if level and skip and level <= skip:
            skip = 0
        if level and re.search(r"\banswers?\b", n.text(), re.I):
            skip = level
        if not skip and not (n.tag == "p" and re.fullmatch(r"\s*answer key\s*:?\s*", n.text(), re.I)):
            out.append(n)
        elif not level and not skip:
            skip = 6  # "**Answer key**" written as a bold line instead of a heading
    return out


def _date(ts: float | None) -> str:
    if not ts:
        return ""
    t = time.localtime(ts)
    return f"{t.tm_mday} {time.strftime('%B %Y', t)}"


def checked_lines(lesson: dict[str, Any]) -> list[str]:
    """What has and hasn't been checked, in plain words."""
    now = content_hash(lesson["content"])
    out = []
    facts, teaching = lesson.get("qc_facts"), lesson.get("qc_teaching")
    if facts:
        claims = facts.get("claims") or []
        good = sum(1 for c in claims if c["verdict"] in ("supported", "well_established"))
        rest = len(claims) - good
        line = f"{len(claims)} claims checked on {_date(facts.get('ran_at'))}: {good} supported or well established"
        out.append(line + (f", {rest} flagged." if rest else "."))
        if facts.get("content_hash") != now:
            out.append("The text has been edited since the fact check.")
    else:
        out.append("The facts have not been checked yet. Check them before you teach this.")
    out.append(f"Teaching reviewed on {_date(teaching.get('ran_at'))}." if teaching else "The teaching has not been reviewed yet.")
    still = [i for r in (facts, teaching, lesson.get("qc_class")) if r for i in r["issues"] if i["status"] == "open"]
    if still:
        serious = sum(1 for i in still if i["severity"] == "high")
        out.append(f"{len(still)} {'suggestion is' if len(still) == 1 else 'suggestions are'} still open in Lectern" + (f", {serious} of them important." if serious else "."))
    return out


def warnings_for(lesson: dict[str, Any], o: Options) -> list[str]:
    """Things to tell the teacher before they print."""
    out = []
    if unreadable(lesson["content"] + lesson["title"]) > 0.02:
        out.append("This lesson uses an alphabet the PDF fonts can’t print yet, so some letters will be missing.")
    if not lesson.get("qc_facts"):
        out.append("The facts have not been checked yet.")
    if o.student and re.search(r"^\s*(?:[-*]\s*)?\**(?:correct )?answer\b", lesson["content"], re.I | re.M):
        out.append("Answers are left out of the handout. Read it through once in case one is written in an unusual way.")
    return out


class Doc(BaseDocTemplate):
    def __init__(self, out: BytesIO, o: Options, title: str, subject: str, edition: str, first: Any) -> None:
        w, h = o.size
        super().__init__(out, pagesize=o.size, title=title, author="Lectern", subject=subject, creator="Lectern", lang="en")
        self.o, self.name, self.label = o, title, edition
        self.addPageTemplates([
            PageTemplate("cover", [Frame(LEFT, FOOT, w - LEFT - RIGHT, h - FOOT - TOP, 0, 0, 0, 0)], onPage=first),
            PageTemplate("page", [Frame(LEFT, FOOT, w - LEFT - RIGHT, h - FOOT - TOP, 0, 0, 0, 0)], onPage=self.foot),
        ])

    def foot(self, c: Any, _: Any) -> None:
        w = self.o.size[0]
        c.saveState()
        draw_mark(c, 16 * mm, 10.2 * mm, 13, RED)
        c.setFillColor(SOFT)
        c.setFont(SANS, 8.5)
        name = self.name if len(self.name) < 70 else self.name[:68] + "…"
        p = Paragraph(fonts(tidy(name)), _style("f", 8.5, 11, colour=SOFT))
        p.wrap(w - LEFT - RIGHT - 60 * mm, 20)
        p.drawOn(c, LEFT, 11 * mm)
        c.drawRightString(w - RIGHT - 9 * mm, 11.5 * mm, self.label)
        c.setFont(BOLD, 9.5)
        c.setFillColor(RED)
        c.drawRightString(w - RIGHT, 11.5 * mm, str(c.getPageNumber()))
        c.restoreState()


def _fit(text: str, width: float, height: float, colour: Color, sizes: tuple[int, ...]) -> tuple[Paragraph, float]:
    longest = max((len(w) for w in text.split()), default=1)
    for size in sizes:
        p = Paragraph(fonts(tidy(text), True), _style("title", size, size * 1.0, BOLD, colour))
        _, h = p.wrap(width, 10_000)
        if h <= height and longest * size * 0.54 <= width:
            break
    return p, h


def _cover(lesson: dict[str, Any], parts: list[Part], o: Options, c: Any, _: Any) -> None:
    w, h = o.size
    full = o.ink == "full"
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
            name = Paragraph(fonts(tidy(p.title), True), _style("b", min(10.5, cr * 0.16), min(12, cr * 0.185), BOLD, ink, alignment=1))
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
    c.setFont(SANS, 11)
    c.drawRightString(w - 18 * mm, h - 21 * mm, "Student handout" if o.student else "Teacher edition")

    x, wide = 18 * mm, w - 36 * mm
    floor = 20 * mm
    line = Paragraph(fonts(tidy(lesson["objective"])), _style("o", 14.5, 19.5, colour=tone))
    _, lh = line.wrap(wide * 0.86, 400)
    total = sum(p.minutes or 0 for p in timed)
    meta = ", ".join(t for t in (f"{_minutes(total)} minutes" if total else "", lesson.get("audience") or "") if t)
    base = floor + (22 if meta else 0)
    if meta:
        m = Paragraph(fonts(tidy(meta), True), _style("m", 11.5, 15, BOLD, tone))
        m.wrap(wide, 40)
        m.drawOn(c, x, floor - 3)
    line.drawOn(c, x, base)
    title, th = _fit(lesson["title"], wide, h * (1 - top) - (base + lh + 17) - 4 * mm, tone, (62, 54, 47, 41, 36, 31, 27, 23, 19))
    title.drawOn(c, x - 1.5, base + lh + 17)


def build(lesson: dict[str, Any], o: Options) -> bytes:
    try:
        return _build(lesson, o, simple=False)
    except LayoutError:
        # A table cell or list item taller than a page. Set it plainly instead of failing.
        return _build(lesson, o, simple=True)


def _build(lesson: dict[str, Any], o: Options, simple: bool) -> bytes:
    intro, parts = parts_of(lesson["content"], o.student)
    facts, intro = _facts(intro)
    width = o.size[0] - LEFT - RIGHT
    research = lesson.get("research") or {}
    ids = cited_ids(lesson["content"])
    known = [s for kind in ("web", "books", "videos") for s in research.get(kind, []) if s["id"] in ids]
    further = [b for b in research.get("books", []) if b["id"] not in ids]
    cites = {s["id"] for s in known}
    setter = Setter(width, cites, o.student, simple)

    out = BytesIO()
    doc = Doc(out, o, lesson["title"], lesson["objective"], "Student handout" if o.student else "Teacher edition", partial(_cover, lesson, parts, o))
    story: list[Flowable] = [NextPageTemplate("page"), PageBreak()]

    timed = [p for p in parts if p.minutes]
    story += [Paragraph("By the end, you can" if o.student else "By the end, students can", H4), Paragraph(fonts(tidy(_can(facts.get("learning objective") or lesson["objective"]))), LEAD)]
    if timed:
        total = sum(p.minutes or 0 for p in timed)
        story += [Spacer(1, 12), Paragraph(f"{_minutes(total)} minutes, section by section", H3)]
        story += [Bar(p.title, p.minutes or 0, max(q.minutes or 0 for q in timed), p.active) for p in timed]
        if any(p.active for p in timed) and not all(p.active for p in timed):
            story.append(Paragraph("Dark bars are for doing. Light bars are for reading and explaining.", SMALL))
    before = facts.get("before you start") or facts.get("prerequisites")
    if before:
        story += [Spacer(1, 8), Paragraph("Before you start", H3), Paragraph(inline(parse(before).blocks()[0], cites), BODY)]
    if not o.student:
        rows: list[Flowable] = [Paragraph("What has been checked", H4)] + [Paragraph(fonts(tidy(t)), NOTE) for t in checked_lines(lesson)]
        story += [Spacer(1, 6), panel(rows, width)]
    if intro:
        story += setter.blocks([n for n in parse(intro).blocks() if n.tag != "h1"])

    for i, p in enumerate(parts):
        nodes = parse(p.body).blocks()
        quiz = bool(re.search(r"knowledge check|quiz|check your|questions", p.title, re.I))
        story += [CondPageBreak(62 * mm), SectionHead(p.title, p.minutes, f"s{i}")]
        if o.student:
            nodes = _drop_answers(nodes)
        body = setter.blocks(nodes, quiz)
        if not o.student and not simple:
            body = _key_panel(body, width)
        story += body
        if o.student and p.active and not quiz:
            story += [KeepTogether([Paragraph("Work here", H4), Rules(9)])]

    if known:
        story += [CondPageBreak(60 * mm), SectionHead("Sources", None, "sources")]
        if research.get("collected_at"):
            story.append(Paragraph(f"Read on {_date(research['collected_at'])}. The small codes in the text point here.", SMALL))
            story.append(Spacer(1, 6))
        story += [_source(s, width) for s in known]
    if further:
        story += [Paragraph("Further reading", H3)] + [_source(s, width) for s in further]
    doc.build(story)
    return out.getvalue()


def _can(objective: str) -> str:
    text = re.sub(r"^(?:by the end[^,]*,\s*)?(?:you|students|learners)\s+(?:will be able to|can|should be able to)\s+", "", objective.strip(), flags=re.I)
    return text[:1].lower() + text[1:] if not text[:2].isupper() else text


def _key_panel(body: list[Flowable], width: float) -> list[Flowable]:
    """Set everything after an 'Answer key' heading in a tinted box."""
    for i, f in enumerate(body):
        if isinstance(f, Paragraph) and (
            (f.style.name == "h3" and re.search(r"\banswers?\b", f.getPlainText(), re.I)) or re.fullmatch(r"\s*answers?( key)?\s*:?\s*", f.getPlainText(), re.I)
        ):
            rest = [x for x in body[i:] if not isinstance(x, Spacer)]
            for x in rest:
                if isinstance(x, Table) and len(x._argW) == 2:
                    x._argW[1] = width - 32 - x._argW[0]
            return body[:i] + [CondPageBreak(45 * mm), Spacer(1, 6), panel(rest, width, gap=2)]
    return body


def _source(s: dict[str, Any], width: float) -> Table:
    who = ", ".join(s.get("authors") or []) or s.get("domain") or s.get("channel") or ""
    if s.get("year"):
        who += f", {s['year']}"
    kind = {"B": "Book", "V": "Video"}.get(s["id"][0], s.get("tier_label") or "Web page")
    url = s.get("url") or ""
    shown = re.sub(r"^https?://(www\.)?", "", url)
    shown = shown if len(shown) < 78 else shown[:75] + "…"
    link = f'<a href="{fonts(url)}" color="#8a0b1f"><u>{fonts(shown)}</u></a>' if re.match(r"https?://", url) else ""
    rows = [Paragraph(f'<a name="ref-{s["id"]}"/>{fonts(tidy(s["title"]), True)}', _style("st", 11, 15, BOLD)), Paragraph(fonts(tidy(". ".join(t for t in (who, kind) if t))), SMALL)]
    if link:
        rows.append(Paragraph(link, SMALL))
    t = Table([[Paragraph(s["id"], _style("si", 11, 15, BOLD, MID)), rows]], colWidths=[28, width - 28], spaceAfter=9)
    t.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)])
    return t


# ---------------------------------------------------------------- the class report

def _plain(text: str) -> str:
    """One passage as inline text, without source codes that lead nowhere here."""
    blocks = parse(CITE.sub("", text)).blocks()
    return re.sub(r"\s+([.,;:])", r"\1", " ".join(inline(b, set()) or fonts(b.text()) for b in blocks)) or "&nbsp;"


def report(lesson: dict[str, Any], quiz: dict[str, Any], r: dict[str, Any], o: Options) -> bytes:
    """What a class's answers showed. Counts only, and no names, because Lectern has none."""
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
        s = Paragraph(fonts(tidy(lesson["title"])), _style("rs", 12, 15, colour=tone))
        s.wrap(w * 0.5, 40)
        s.drawOn(c, 18 * mm, h - band + 10 * mm)
        doc.foot(c, None)

    out = BytesIO()
    doc = Doc(out, o, f"{lesson['title']}: class report", title, "Class report", head)
    number = {q["id"]: i for i, q in enumerate(quiz["questions"], 1)}
    story: list[Flowable] = [NextPageTemplate("page"), Spacer(1, band - TOP + 10 * mm)]
    who = f"{r['respondents']} {'student' if r['respondents'] == 1 else 'students'}, {len(quiz['questions'])} questions, {_date(quiz['created_at'])}."
    story.append(Paragraph(who + (" With fewer than 10 students, read these as raw counts, not a pattern." if r["small_group"] else ""), BODY))
    if r["to_settle"]:
        k = len(r["to_settle"])
        story.append(Paragraph(f"{k} unclear {'mark counts' if k == 1 else 'marks count'} as unanswered until settled in Lectern.", SMALL))

    rows = {x["misconception_id"]: x for x in (r["comparison"] or {}).get("rows", [])}
    for f in r["findings"]:
        row = rows.get(f["misconception_id"])
        block: list[Flowable] = [Spacer(1, 14), Paragraph(fonts(tidy(f"“{f['text']}”"), True), _style("idea", 17, 20, BOLD, spaceAfter=4))]
        if f["rate"] is None:
            block.append(Paragraph("No answers to count.", BODY))
        else:
            count = f'<font name="{BOLD}" size="24" color="#8a0b1f">{f["choices"]}</font> of {f["answers"]} answers'
            if row:
                b = row["before"]
                count += f'. First quiz: <font name="{BOLD}">{b["choices"]} of {b["answers"]}</font>' + (". Changed after the repair." if row["repaired"] else ".")
            block += [Paragraph(count, _style("count", 11, 28, spaceAfter=4)), Dots(f["choices"], f["answers"]), Spacer(1, 5)]
        by = ". ".join(f"Question {number[q['question_id']]}: {q['choices']} of {q['answers']}" for q in f["questions"] if not q["excluded"] and q["question_id"] in number)
        if by:
            block.append(Paragraph(by + ".", SMALL))
        if f["excerpt"]:
            block.append(panel([Paragraph("Linked passage" + (" before the repair" if row and row["repaired"] else ""), H4), Paragraph(_plain(f["excerpt"]), NOTE)], width))
        story.append(KeepTogether(block))

    if r["comparison"] and r["comparison"]["notes"]:
        story += [Paragraph("Reading the comparison", H3)] + [Paragraph(fonts(tidy(x)), NOTE) for x in r["comparison"]["notes"]]

    story += [Spacer(1, 10), CondPageBreak(70 * mm), Paragraph("Question by question", _style("qq", 21, 26, BOLD, spaceAfter=6, keepWithNext=1))]
    for i, q in enumerate(quiz["questions"], 1):
        c = r["counts"].get(q["id"], {})
        left_out = " (left out as confusing)" if q["id"] in r["excluded"] else ""
        lines = []
        for op in q["options"]:
            lines.append([Letter(op["key"], op["correct"]), Paragraph(fonts(tidy(op["text"]), op["correct"]), _style("rp", 10.4, 14, BOLD if op["correct"] else SANS)), Paragraph(str(c.get(op["key"], 0)), _style("rn", 11, 14, BOLD, alignment=TA_RIGHT))])
        t = Table(lines, colWidths=[24, width - 64, 40])
        t.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)])
        rest: list[Flowable] = [Paragraph(f"{c['blank']} left it blank.", SMALL)] if c.get("blank") else []
        story.append(KeepTogether([Paragraph(f"{i}. {fonts(tidy(q['text']), True)}{left_out}", _style("qh", 11.6, 16, BOLD, spaceBefore=10, spaceAfter=4)), t, *rest]))
    doc.build(story)
    return out.getvalue()
