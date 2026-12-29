"""The printed quiz. One page per student with an answer strip that `scan.py` can read.

The strip's measurements live here, in millimetres from the centre of its
top-left marker, and are shared with the reader so the two can't drift apart.
"""

from __future__ import annotations

import secrets
from io import BytesIO
from pathlib import Path
from typing import Any

import cv2
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph  # noqa: F401  (type hints)

from .locale_data import LANGUAGES
from .pdf import INK, RED, SOFT, draw_mark
from .pdf_para import Para, line_of_text, mirrored, set_language
from .pdf_text import BOLD, SANS, fonts, tidy
from .quiz import KEYS, QUESTIONS

# Strip layout (mm). Origin: centre of marker 0; x goes right, y goes down.
STRIP_W, STRIP_H = 170.0, 66.0
MARKER = 11.0
MARKER_CENTRES = ((0.0, 0.0), (STRIP_W, 0.0), (STRIP_W, STRIP_H), (0.0, STRIP_H))
BUBBLE_R = 3.4
QR_BOX = (110.0, 13.0, 36.0)  # left, top, size
DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
PREFIX = "LEC1"

MAX_SHEETS = 200
_LEFT, _BOTTOM = 20.0, 20.0  # where the strip sits on the page
_MARGIN = 18.0
_FONTS = Path(__file__).parent / "fonts"

for _name, _file in (("Body", "DejaVuSans"), ("BodyBold", "DejaVuSans-Bold")):
    pdfmetrics.registerFont(TTFont(_name, str(_FONTS / f"{_file}.ttf")))


def bubble(question: int, option: int) -> tuple[float, float]:
    """Centre of a bubble in strip millimetres. Both indexes start at 0."""
    return 32.0 + option * 17.0, 14.0 + question * 10.0


def payload(quiz_id: str, sheet_no: str) -> str:
    return f"{PREFIX}:{quiz_id}:{sheet_no}"


def _text(value: str, bold: bool = False) -> str:
    return "<br/>".join(fonts(tidy(line), bold) for line in value.split("\n"))


def _questions(quiz: dict[str, Any], size: float) -> list[tuple[Paragraph, float, float]]:
    """(paragraph, left indent mm, space above mm)"""
    lead = size * 1.28
    question = ParagraphStyle("q", fontName=BOLD, fontSize=size + 0.8, leading=lead + 0.8, textColor=INK)
    option = ParagraphStyle("o", fontName=SANS, fontSize=size + 0.4, leading=lead + 0.4, textColor=INK)
    out = []
    for i, q in enumerate(quiz["questions"], 1):
        out.append((Para(f"{i}. {_text(q['text'], True)}", question), 0.0, size * 0.32))
        out += [(Para(f'<font name="{BOLD}">{o["key"]}</font>&nbsp;&nbsp;{_text(o["text"])}', option), 6.0, 0.6) for o in q["options"]]
    return out


def _height(items: list, width: float) -> float:
    return sum(p.wrap(width - indent * mm, 10_000)[1] + above * mm for p, indent, above in items)


def _draw_strip(c: Canvas, quiz: dict[str, Any], sheet_no: str, word: str) -> None:
    top = (_BOTTOM + STRIP_H) * mm

    def at(x: float, y: float) -> tuple[float, float]:
        return _LEFT * mm + x * mm, top - y * mm

    c.setFillGray(0)
    cell = MARKER / (DICTIONARY.markerSize + 2)
    for marker_id, (cx, cy) in enumerate(MARKER_CENTRES):
        bits = cv2.aruco.generateImageMarker(DICTIONARY, marker_id, DICTIONARY.markerSize + 2)
        for row in range(bits.shape[0]):
            for col in range(bits.shape[1]):
                if bits[row, col] == 0:
                    x, y = at(cx - MARKER / 2 + col * cell, cy - MARKER / 2 + (row + 1) * cell)
                    c.rect(x, y, cell * mm + 0.1, cell * mm + 0.1, stroke=0, fill=1)

    for q in range(QUESTIONS):
        _, y = bubble(q, 0)
        c.setFont("BodyBold", 11)
        x, yy = at(17, y)
        c.drawCentredString(x, yy - 4, str(q + 1))
        for o, key in enumerate(KEYS):
            bx, by = bubble(q, o)
            c.setLineWidth(0.9)
            c.circle(*at(bx, by), BUBBLE_R * mm, stroke=1, fill=0)
            c.setFont("Body", 9)
            x, yy = at(bx - BUBBLE_R - 2.6, by)
            c.drawCentredString(x, yy - 3.2, key)

    left, qr_top, size = QR_BOX
    widget = QrCodeWidget(payload(quiz["id"], sheet_no), barLevel="M")
    x0, y0, x1, y1 = widget.getBounds()
    drawing = Drawing(size * mm, size * mm, transform=[size * mm / (x1 - x0), 0, 0, size * mm / (y1 - y0), 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, c, *at(left, qr_top + size))
    x, y = at(left + size / 2, qr_top + size + 4)
    line_of_text(c, f"{word} {sheet_no}", x, y, 9, INK, "center")


def _head(c: Canvas, title: str, note: str, width: float) -> float:
    """Draw the heading and return the y position (points) where the questions start."""
    heading = Para(_text(title, True), ParagraphStyle("t", fontName=BOLD, fontSize=19, leading=20.5, textColor=RED))
    _, h = heading.wrap(width - 16 * mm, 100 * mm)
    y = A4[1] - 12 * mm - h
    heading.drawOn(c, (_MARGIN + (16 if mirrored() else 0)) * mm, y)
    draw_mark(c, _MARGIN * mm if mirrored() else A4[0] - _MARGIN * mm - 24, A4[1] - 12 * mm - 24, 26, RED)
    line_of_text(c, note, A4[0] - _MARGIN * mm if mirrored() else _MARGIN * mm, y - 13, 9.5, SOFT, "right" if mirrored() else "left", most=width)
    c.setFillColor(INK)
    return y - 13 - 2 * mm


def _flow(c: Canvas, items: list, y: float, width: float, floor: float) -> None:
    for p, indent, above in items:
        _, h = p.wrap(width - indent * mm, 10_000)
        if y - above * mm - h < floor:
            c.showPage()
            y = A4[1] - 16 * mm
        y -= above * mm + h
        p.drawOn(c, (_MARGIN + (0 if mirrored() else indent)) * mm, y)


def build_pdf(title: str, quiz: dict[str, Any], count: int, lang: str = "en") -> bytes:
    """One numbered sheet per student. Long quizzes put the answer strip on its own page."""
    count = max(1, min(count, MAX_SHEETS))
    width = A4[0] - 2 * _MARGIN * mm
    strip_top = (_BOTTOM + STRIP_H + MARKER) * mm
    set_language(lang)
    words = LANGUAGES.get(lang, LANGUAGES["en"])
    fill = words["fill"]
    buffer = BytesIO()
    c = Canvas(buffer, pagesize=A4, pageCompression=1)
    c.setTitle(f"{title}: exit quiz")

    numbers: set[str] = set()
    while len(numbers) < count:
        numbers.add(f"{secrets.randbelow(1_000_000):06d}")

    for sheet_no in sorted(numbers):
        start = _head(c, title, fill, width)
        for size in (10.5, 9.5, 8.5):
            items = _questions(quiz, size)
            if _height(items, width) <= start - strip_top:
                _flow(c, items, start, width, strip_top)
                break
        else:
            # Too long for one page: questions first, answers alone on the last page.
            _flow(c, _questions(quiz, 10.5), start, width, 16 * mm)
            c.showPage()
            _head(c, title, f"{words['answers']}. {fill}", width)
        _draw_strip(c, quiz, sheet_no, words["sheet"])
        c.showPage()
    c.save()
    return buffer.getvalue()
