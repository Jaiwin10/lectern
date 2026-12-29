"""Reads photographed answer sheets with ordinary image processing. Nothing is sent to an AI service.

1. Find the four corner markers and flatten the strip, whatever the angle.
2. Read the QR code for the quiz and sheet number.
3. Even out the lighting and measure how dark each bubble is.
Clear marks are accepted. Anything doubtful goes to the teacher with a small picture.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import logging
from io import BytesIO
from typing import Any

import cv2
import numpy as np
import pillow_heif
import pypdfium2 as pdfium
from PIL import Image

from .locks import PDFIUM
from .quiz import KEYS, QUESTIONS
from .sheets import BUBBLE_R, DICTIONARY, MARKER, MARKER_CENTRES, PREFIX, QR_BOX, STRIP_H, STRIP_W, bubble

log = logging.getLogger(__name__)
pillow_heif.register_heif_opener()  # photos straight from an iPhone

SCALE = 8                # pixels per millimetre in the flattened strip
PAD = 8.0                # millimetres kept around it
FILLED = 0.38            # at least this dark: a mark
EMPTY = 0.13             # at most this dark: untouched. Between the two, ask the teacher.
MAX_PIXELS = 60_000_000
MAX_SIDE = 2600
MAX_PAGES = 250


class ScanError(RuntimeError):
    """Why one image couldn't be read, in words a teacher can act on."""


@dataclass
class Sheet:
    quiz_id: str
    sheet_no: str
    answers: dict[str, str | None] = field(default_factory=dict)
    review: dict[str, dict[str, Any]] = field(default_factory=dict)


# ---------------------------------------------------------------- opening files

def _pdf_pages(data: bytes) -> list[np.ndarray]:
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise ScanError("This PDF couldn't be opened. It may be damaged or password-protected.") from exc
    try:
        if len(doc) > MAX_PAGES:
            raise ScanError(f"This PDF has {len(doc)} pages. Upload at most {MAX_PAGES} at a time.")
        pages = []
        for i in range(len(doc)):
            page = doc[i]
            longest = max(page.get_size())
            pages.append(_bgr(page.render(scale=min(200 / 72, MAX_SIDE / max(longest, 1))).to_pil()))
            page.close()
        return pages
    finally:
        doc.close()


def images_from(name: str, data: bytes) -> list[np.ndarray]:
    """One image per photo, or one per page for a PDF from a scanner app."""
    if data[:5] == b"%PDF-":
        with PDFIUM:
            return _pdf_pages(data)
    try:
        img = Image.open(BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise ScanError("This photo is too large. Use your camera's normal photo size.")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        return [_bgr(img)]
    except ScanError:
        raise
    except Exception as exc:  # Pillow raises many types for broken files
        raise ScanError("This file isn't a photo or PDF that can be opened.") from exc


def _bgr(img: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2BGR)


# ---------------------------------------------------------------- reading a sheet

def _px(x: float, y: float) -> tuple[float, float]:
    return (x + PAD) * SCALE, (y + PAD) * SCALE


def _flatten(image: np.ndarray) -> np.ndarray:
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(DICTIONARY, params)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    corners, ids, _ = detector.detectMarkers(gray)
    ids = [] if ids is None else [int(i) for i in np.ravel(ids)]
    wanted = [i for i in ids if i in range(4)]
    if not wanted:
        raise ScanError("No answer sheet found in this photo.")
    if len(wanted) != len(set(wanted)):
        raise ScanError("More than one sheet is in this photo. Photograph one sheet at a time.")
    if len(wanted) < 4:
        raise ScanError("Part of the answer box is cut off, covered or too blurry. Retake it with all four black corner squares showing.")
    src, dst = [], []
    half = MARKER / 2
    for i, quad in zip(ids, corners):
        if i in range(4):
            cx, cy = MARKER_CENTRES[i]
            src += list(np.reshape(quad, (4, 2)))
            dst += [_px(cx + dx, cy + dy) for dx, dy in ((-half, -half), (half, -half), (half, half), (-half, half))]
    matrix, _ = cv2.findHomography(np.float32(src), np.float32(dst))
    if matrix is None:
        raise ScanError("The answer box couldn't be straightened. Retake the photo from above.")
    size = (int((STRIP_W + 2 * PAD) * SCALE), int((STRIP_H + 2 * PAD) * SCALE))
    return cv2.warpPerspective(image, matrix, size, flags=cv2.INTER_AREA, borderValue=(255, 255, 255))


def _darkness(strip: np.ndarray) -> np.ndarray:
    """0 is paper and 1 is black, with shadows removed. Any pen colour counts, including red."""
    channel = strip.min(axis=2)
    small = cv2.resize(channel, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    paper = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
    paper = cv2.GaussianBlur(paper, (0, 0), 6)
    paper = cv2.resize(paper, (channel.shape[1], channel.shape[0])).astype(np.float32)
    return np.clip(1 - channel.astype(np.float32) / np.maximum(paper, 1), 0, 1)


def _code(strip: np.ndarray) -> tuple[str, str]:
    left, top, size = QR_BOX
    x0, y0 = (int(v) for v in _px(left - 3, top - 3))
    x1, y1 = (int(v) for v in _px(left + size + 3, top + size + 3))
    crop = cv2.cvtColor(strip[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    _, sharp = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    reader = cv2.QRCodeDetector()
    for candidate in (crop, sharp, cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), cv2.GaussianBlur(sharp, (5, 5), 0)):
        try:
            text = reader.detectAndDecode(candidate)[0]
        except cv2.error as exc:
            log.warning("The code reader failed: %s", exc)
            continue
        parts = text.split(":")
        if len(parts) == 3 and parts[0] == PREFIX:
            return parts[1], parts[2]
    raise ScanError("The square code on the sheet couldn't be read. Retake the photo in better light, holding still.")


_R = int(BUBBLE_R * SCALE)
_yy, _xx = np.mgrid[-_R - 2:_R + 3, -_R - 2:_R + 3]
_DIST = np.hypot(_xx, _yy)
_RING = (np.abs(_DIST - _R) <= 1.6).astype(np.float32)
_RING /= _RING.sum()
_INSIDE = _DIST <= _R * 0.74
_SLACK = int(1.3 * SCALE)


def _fill(dark: np.ndarray, x: float, y: float) -> float:
    """Average darkness inside one bubble, after nudging onto its printed ring (paper is rarely flat)."""
    cx, cy = (int(round(v)) for v in _px(x, y))
    reach = _R + 2 + _SLACK
    window = dark[cy - reach:cy + reach + 1, cx - reach:cx + reach + 1]
    score = cv2.matchTemplate(window, _RING, cv2.TM_CCORR)
    # Prefer the expected place unless another clearly fits better.
    oy, ox = np.mgrid[-_SLACK:_SLACK + 1, -_SLACK:_SLACK + 1]
    score = score - 0.004 * np.hypot(oy, ox)
    dy, dx = np.unravel_index(int(np.argmax(score)), score.shape)
    patch = window[dy:dy + _RING.shape[0], dx:dx + _RING.shape[1]]
    return float(patch[_INSIDE].mean())


def _crop(strip: np.ndarray, question: int) -> str:
    x0, y0 = _px(12, bubble(question, 0)[1] - 5)
    x1, y1 = _px(bubble(question, 3)[0] + 7, bubble(question, 0)[1] + 5)
    ok, png = cv2.imencode(".png", cv2.resize(strip[int(y0):int(y1), int(x0):int(x1)], None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA))
    return "data:image/png;base64," + base64.b64encode(png.tobytes()).decode() if ok else ""


def read_sheet(image: np.ndarray) -> Sheet:
    strip = _flatten(image)
    quiz_id, sheet_no = _code(strip)
    dark = _darkness(strip)
    sheet = Sheet(quiz_id, sheet_no)
    for q in range(QUESTIONS):
        fills = [_fill(dark, *bubble(q, o)) for o in range(len(KEYS))]
        marked = [KEYS[o] for o, f in enumerate(fills) if f >= FILLED]
        touched = [KEYS[o] for o, f in enumerate(fills) if f > EMPTY]
        qid = f"Q{q + 1}"
        if not touched:
            sheet.answers[qid] = None
        elif len(marked) == 1 and touched == marked:
            sheet.answers[qid] = marked[0]
        else:
            sheet.review[qid] = {"marks": touched, "crop": _crop(strip, q)}
    return sheet
