"""Paragraphs in any supported script.

ReportLab breaks Chinese between characters by itself. For Hindi and Arabic, whose letters change
shape when they join, it mixes up fonts when one word uses two of them, and right-to-left lines need
an extra library that isn't available everywhere. `_Joined` lays those lines out here instead.
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import ShapedStr, shapeStr
from reportlab.platypus import Paragraph

from .locale_data import RIGHT_TO_LEFT
from .pdf_text import BOLD, SANS, fonts, tidy
from .scripts import has_han

ARABIC = r"\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff"
_IS_ARABIC = re.compile(f"[{ARABIC}]")
_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
# One piece of a line: Arabic letters, a run of other letters and digits, spaces, or a single sign.
_PIECE = re.compile(
    rf"(?P<A>(?:(?![،؛؟٪-٭۔\u0660-\u0669\u06f0-\u06f9])[{ARABIC}])[{ARABIC}\u200c\u200d]*?(?=[^{ARABIC}\u200c\u200d]|[،؛؟٪-٭۔\u0660-\u0669\u06f0-\u06f9]|$))"
    r"|(?P<L>[\w\u0660-\u0669\u06f0-\u06f9%$€£+−-](?:[\w\u0660-\u0669\u06f0-\u06f9.,:/'’@%+−×=°-]*[\w\u0660-\u0669\u06f0-\u06f9%°])?)|(?P<S>\s+)|(?P<N>.)",
    re.S,
)
_PLAIN = re.compile(r"(?P<S>\s+)|(?P<L>\S+)")
_MIRROR = str.maketrans("()[]{}<>«»“”‘’", ")(][}{><»«”“’‘")

_language: ContextVar[str] = ContextVar("pdf_language", default="en")


def set_language(code: str | None) -> None:
    _language.set(code or "en")


def mirrored() -> bool:
    """Whether the page being made reads from right to left."""
    return _language.get() in RIGHT_TO_LEFT


def Para(markup: str, style: ParagraphStyle) -> Paragraph:  # noqa: N802  (stands in for Paragraph)
    if mirrored() or _IS_ARABIC.search(markup) or _DEVANAGARI.search(markup):
        return _Joined(markup, style)
    if has_han(markup):
        return Paragraph(markup, ParagraphStyle(style.name, parent=style, wordWrap="CJK", leading=max(style.leading, style.fontSize * 1.3)))
    return Paragraph(markup, style)


def _wide(text: str, font: str, size: float) -> tuple[str, float]:
    """The text ready to draw, and its width."""
    if _IS_ARABIC.search(text) or _DEVANAGARI.search(text):
        shaped = shapeStr(text, font, size)
        if isinstance(shaped, ShapedStr):
            return shaped, sum(d.x_advance or d.width for d in shaped.__shapeData__) * size / 1000
    return text, pdfmetrics.stringWidth(text, font, size)


class _Piece:
    __slots__ = ("kind", "text", "width", "frag", "plain")

    def __init__(self, kind: str, text: str, width: float, frag: Any, plain: str = "") -> None:
        self.kind, self.text, self.width, self.frag, self.plain = kind, text, width, frag, plain


class _Joined(Paragraph):
    """A paragraph of joined letters. In right-to-left text, words from other scripts keep their own direction."""

    def __init__(self, markup: str, style: ParagraphStyle, rtl: bool | None = None) -> None:
        # The signs above and below these letters need more air than Latin text.
        super().__init__(markup, ParagraphStyle(style.name, parent=style, leading=max(style.leading, style.fontSize * 1.45)))
        self.rtl = (mirrored() or bool(_IS_ARABIC.search(markup))) if rtl is None else rtl
        self.pieces = self._read()

    def _read(self) -> list[_Piece]:
        out: list[_Piece] = []
        for f in self.frags:
            kind = getattr(getattr(f, "cbDefn", None), "kind", None)
            if kind == "img":
                out.append(_Piece("L", "", float(f.cbDefn.width), f))
            elif kind:
                out.append(_Piece("@", "", 0, f))
            elif getattr(f, "lineBreak", False):
                out.append(_Piece("B", "", 0, f))
            else:
                for m in (_PIECE if self.rtl else _PLAIN).finditer(f.text):
                    text = " " if m.lastgroup == "S" and "\u00a0" not in m.group() else m.group()
                    shown, width = _wide(text, f.fontName, f.fontSize)
                    out.append(_Piece(m.lastgroup or "N", shown, width, f, text))
        return out

    def _lines(self, w: float) -> list[list[_Piece]]:
        lines: list[list[_Piece]] = [[]]
        used = 0.0
        word: list[_Piece] = []

        def place() -> None:
            nonlocal used, word
            wide = sum(p.width for p in word)
            if lines[-1] and used + wide > w + 0.01 and any(p.kind != "S" for p in lines[-1]):
                while lines[-1] and lines[-1][-1].kind == "S":
                    lines[-1].pop()
                lines.append([])
                used = 0
            lines[-1].extend(word)
            used += wide
            word = []

        for p in self.pieces:
            if p.kind in "SB":
                place()
                if p.kind == "B":
                    lines.append([])
                    used = 0
                elif lines[-1]:
                    lines[-1].append(p)
                    used += p.width
            else:
                word.append(p)
        place()
        return lines

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        inner = w - self.style.leftIndent - self.style.rightIndent
        self.set_lines, self.box = self._lines(inner), inner
        tall = 0.0
        self.leads = []
        for line in self.set_lines:
            image = max((float(p.frag.cbDefn.height) for p in line if p.kind == "L" and not p.text and hasattr(p.frag, "cbDefn")), default=0)
            self.leads.append(max(self.style.leading, image + 4))
            tall += self.leads[-1]
        self.width, self.height = w, tall
        return w, tall

    def split(self, w: float, h: float) -> list[Any]:
        self.wrap(w, h)
        fit, used = 0, 0.0
        for lead in self.leads:
            if used + lead > h:
                break
            used += lead
            fit += 1
        if fit >= len(self.set_lines):
            return [self]
        if fit < 2 or len(self.set_lines) - fit < 2:
            fit = min(fit, len(self.set_lines) - 2)
        return [self._part(self.set_lines[:fit]), self._part(self.set_lines[fit:])] if fit >= 2 else []

    def _part(self, lines: list[list[_Piece]]) -> "_Joined":
        part = _Joined("", self.style, self.rtl)
        part.pieces = []
        for i, line in enumerate(lines):
            part.pieces += ([_Piece("S", " ", _wide(" ", self.style.fontName, self.style.fontSize)[1], self.frags[0], " ")] if i else []) + line
        return part

    def minWidth(self) -> float:  # noqa: N802
        return max((p.width for p in self.pieces), default=0)

    def getPlainText(self, identify: Any = None) -> str:  # noqa: N802
        return "".join(getattr(f, "text", "") or "" for f in self.frags)

    def _visual(self, line: list[_Piece]) -> list[tuple[_Piece, bool]]:
        """Left-to-right drawing order, and whether each piece belongs to right-to-left text."""
        if not self.rtl:
            return [(p, False) for p in line]
        def side(pieces: Any) -> str:
            """The nearest letters' direction. Numbers read like the text around them, so they don't count as Latin."""
            for q in pieces:
                if q.kind == "A":
                    return "A"
                if q.kind == "L" and (not q.text or re.search(r"[^\W\d_]", q.text)):
                    return "L"
                if q.kind == "L" or (q.kind == "N" and q.text in "()[]{}"):
                    return "A"  # brackets belong to the paragraph, and so does what lies beyond them
            return "A"

        rtl = [
            p.kind == "A" if p.kind in "AL" else not (p.text not in "()[]{}" and side(reversed(line[:i])) == side(line[i + 1 :]) == "L")
            for i, p in enumerate(line)
        ]
        out: list[tuple[_Piece, bool]] = []
        i = len(line)
        while i > 0:
            if rtl[i - 1]:
                out.append((line[i - 1], True))
                i -= 1
                continue
            start = i
            while start > 0 and not rtl[start - 1]:
                start -= 1
            out += [(p, False) for p in line[start:i]]
            i = start
        return out

    def draw(self) -> None:
        c, st = self.canv, self.style
        y = self.height
        for line, lead in zip(self.set_lines, self.leads):
            y -= lead
            base = y + (lead - st.fontSize) * 0.5 + st.fontSize * 0.16
            wide = sum(p.width for p in line)
            free = self.box - wide
            # "Right" in a style means the far edge, which is the left one in right-to-left text.
            far = st.alignment == TA_RIGHT
            x = st.leftIndent + (free / 2 if st.alignment == TA_CENTER else free if far != self.rtl else 0)
            # Joined letters are stored by shape, so the real words go with them for copying, search and screen readers.
            c._code.append(f"/Span <</ActualText <{'FEFF' + ''.join(p.plain for p in line).encode('utf-16-be').hex()}>>> BDC")
            for p, rtl in self._visual(line):
                self._piece(p, rtl, x, base, lead)
                x += p.width
            c._code.append("EMC")

    def _piece(self, p: _Piece, rtl: bool, x: float, base: float, lead: float) -> None:
        c, f = self.canv, p.frag
        if p.kind == "@":
            if f.cbDefn.kind == "anchor":
                c.bookmarkHorizontal(f.cbDefn.name, 0, base + lead)
            return
        if not p.text:
            d = f.cbDefn
            shift = float(d.valign) if isinstance(d.valign, (int, float)) or re.fullmatch(r"-?[\d.]+", str(d.valign or "")) else 0
            c.drawImage(ImageReader(d.image) if not isinstance(d.image, ImageReader) else d.image, x, base + shift, float(d.width), float(d.height), mask="auto")
            return
        up = getattr(f, "rise", 0) or 0
        if getattr(f, "backColor", None):
            c.setFillColor(f.backColor)
            c.rect(x, base - f.fontSize * 0.25, p.width, f.fontSize * 1.2, stroke=0, fill=1)
        c.setFillColor(f.textColor)
        c.setFont(f.fontName, f.fontSize)
        text = p.text.translate(_MIRROR) if rtl and p.kind == "N" else p.text
        c.drawString(x, base + up, text)
        links = [t[1] for t in getattr(f, "link", None) or []]
        for url in (u for u in links if u):
            box = (x, base - 2, x + p.width, base + f.fontSize)
            if url.startswith("#"):
                c.linkRect("", url[1:], box, relative=1)
            elif re.match(r"https?://", url):
                c.linkURL(url, box, relative=1)
        if getattr(f, "us_lines", None):
            c.setStrokeColor(f.textColor)
            c.setLineWidth(0.6)
            c.line(x, base - 1.6, x + p.width, base - 1.6)


def text_width(text: str, size: float, bold: bool = False) -> float:
    """The width of one line, in whichever faces it needs."""
    p = Para(fonts(tidy(text), bold), ParagraphStyle("w", fontName=BOLD if bold else SANS, fontSize=size, leading=size * 1.3))
    return sum(_wide(getattr(f, "text", "") or "", f.fontName, f.fontSize)[1] for f in p.frags)


def line_of_text(c: Any, text: str, x: float, y: float, size: float, colour: Color, anchor: str = "left", bold: bool = False, most: float | None = None) -> None:
    """Draw one line with its baseline at y. `anchor` says which part of the line is at x."""
    wide = text_width(text, size, bold)
    if most and wide > most:
        size, wide = size * most / wide, most
    p = Para(fonts(tidy(text), bold), ParagraphStyle("line", fontName=BOLD if bold else SANS, fontSize=size, leading=size * 1.3, textColor=colour))
    room = wide + size
    _, h = p.wrap(room, 1000)
    left = {"left": x, "right": x - wide, "center": x - wide / 2}[anchor]
    if isinstance(p, _Joined):
        left -= room - wide if p.rtl else 0  # right-to-left text is set against the right edge of its box
        base = (p.leads[0] - size) * 0.5 + size * 0.16
    else:
        base = h - size * (0.95 if has_han(text) else 1.0)
    p.drawOn(c, left, y - base)
