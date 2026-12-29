"""Reads photographed answer sheets with ordinary image processing. Nothing is sent to an AI service.

1. Find the four corner markers and flatten the strip, whatever the angle.
2. Read the QR code for the quiz and sheet number. If it is too blurry, compare it with the codes this quiz can have.
3. Even out the lighting and measure how dark each bubble is.
Clear marks are accepted. Anything doubtful goes to the teacher with a small picture.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from functools import lru_cache
import logging
from io import BytesIO
from itertools import product
from typing import Any, Iterator

import cv2
import numpy as np
import pillow_heif
import pypdfium2 as pdfium
from PIL import Image
from reportlab.graphics.barcode.qr import QrCodeWidget

from .locks import PDFIUM
from .quiz import KEYS, QUESTIONS
from .sheets import BUBBLE_R, DICTIONARY, MARKER, MARKER_CENTRES, PREFIX, QR_BOX, STRIP_H, STRIP_W, bubble, payload

log = logging.getLogger(__name__)
pillow_heif.register_heif_opener()  # photos straight from an iPhone

SCALE = 8                # pixels per millimetre in the flattened strip
PAD = 8.0                # millimetres kept around it
FILLED = 0.38            # at least this dark: a mark
EMPTY = 0.13             # at most this dark: untouched. Between the two, ask the teacher.
# A blurry code counts only if it fits one sheet number well and no other nearly as well. On 156 very blurry simulated
# codes the right number fitted at 0.68 or more with a lead of 0.29 or more. Codes from another quiz reached 0.45 and 0.06.
MATCH_FIT = 0.56
MATCH_LEAD = 0.18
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


def _sharpen(gray: np.ndarray, sigma: float, amount: float) -> np.ndarray:
    calm = cv2.GaussianBlur(gray, (0, 0), 1.0)  # so grain isn't sharpened too
    return cv2.addWeighted(calm, 1 + amount, cv2.GaussianBlur(calm, (0, 0), sigma), -amount, 0)


# Blurry photos: how hard to sharpen before looking again. Chosen on simulated photos, see docs/TUNING.md.
_SHARPEN = ((2.5, 2.0), (3.0, 5.0), (4.0, 8.0))


def _markers(gray: np.ndarray) -> dict[int, np.ndarray]:
    """The corner markers by number, sharpening a blurry photo step by step until all four are found."""
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(DICTIONARY, params)
    best: dict[int, np.ndarray] = {}
    for how in (None, *_SHARPEN):
        corners, ids, _ = detector.detectMarkers(gray if how is None else _sharpen(gray, *how))
        found: dict[int, np.ndarray] = {}
        for i, quad in zip([] if ids is None else np.ravel(ids).tolist(), corners):
            if i in found:
                raise ScanError("More than one sheet is in this photo. Photograph one sheet at a time.")
            if i in range(4):
                found[i] = np.reshape(quad, (4, 2))
        if len(found) > len(best):
            best = found
        if len(best) == 4:
            break
    return best


def _flatten(image: np.ndarray) -> np.ndarray:
    found = _markers(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
    if not found:
        raise ScanError("No answer sheet found in this photo.")
    cut_off = ScanError("Part of the answer box is cut off, covered or too blurry. Retake it with all four black corner squares showing.")
    if len(found) < 3:
        raise cut_off
    src, dst = [], []
    half = MARKER / 2
    for i, quad in found.items():
        cx, cy = MARKER_CENTRES[i]
        src += list(quad)
        dst += [_px(cx + dx, cy + dy) for dx, dy in ((-half, -half), (half, -half), (half, half), (-half, half))]
    matrix, _ = cv2.findHomography(np.float32(src), np.float32(dst))
    if matrix is None:
        raise ScanError("The answer box couldn't be straightened. Retake the photo from above.")
    if len(found) == 3:  # one corner is under a thumb: fine, as long as the whole box is in the picture
        box = cv2.perspectiveTransform(np.float32([[_px(x, y) for x, y in MARKER_CENTRES]]), np.linalg.inv(matrix))[0]
        if (box < 0).any() or (box > (image.shape[1], image.shape[0])).any():
            raise cut_off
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


def _clearer(crop: np.ndarray) -> Iterator[np.ndarray]:
    """The square code as it is, then cleaned up in ways that help with shadow and blur."""
    def black_white(image: np.ndarray) -> np.ndarray:
        return cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]

    yield crop
    yield black_white(crop)
    yield cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    yield cv2.GaussianBlur(black_white(crop), (5, 5), 0)
    for sigma, amount in ((4.0, 2.0), (6.0, 4.0), (8.0, 6.0)):
        sharp = _sharpen(crop, sigma, amount)
        yield sharp
        yield black_white(sharp)


def _code(strip: np.ndarray, quiz_id: str | None = None) -> tuple[str, str]:
    """(quiz, sheet number). Knowing which quiz to expect makes very blurry codes readable."""
    left, top, size = QR_BOX
    x0, y0 = (int(v) for v in _px(left - 3, top - 3))
    x1, y1 = (int(v) for v in _px(left + size + 3, top + size + 3))
    crop = cv2.cvtColor(strip[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    readers = (cv2.QRCodeDetector(), cv2.QRCodeDetectorAruco())
    for tries, candidate in enumerate(_clearer(crop)):
        if tries == 4 and quiz_id:
            sheet_no, fit, lead = _match_code(crop, quiz_id)
            if fit >= MATCH_FIT and lead >= MATCH_LEAD:
                return quiz_id, sheet_no
        for reader in readers:
            try:
                text = reader.detectAndDecode(candidate)[0]
            except cv2.error as exc:
                log.warning("The code reader failed: %s", exc)
                continue
            parts = text.split(":")
            if len(parts) == 3 and parts[0] == PREFIX:
                return parts[1], parts[2]
    raise ScanError("The square code on the sheet couldn't be read. Retake the photo in better light, holding still.")


# ---------------------------------------------------------------- a code too blurry for ordinary readers

def _modules(quiz_id: str, sheet_no: str, mask: int) -> np.ndarray:
    code = QrCodeWidget(payload(quiz_id, sheet_no), barLevel="M").qr
    code.make()
    code.makeImpl(False, mask)
    return np.array(code.modules, dtype=bool)


@lru_cache(maxsize=16)
def _expected(quiz_id: str) -> tuple[list[np.ndarray], np.ndarray, np.ndarray, np.ndarray]:
    """How this quiz's codes look: one per mask, which squares never change, and what each half of the number changes.

    A QR code's error correction is linear: the squares a digit flips don't depend on the other digits. So 55 codes
    describe all million, and two halves of 1,000 numbers each can be scored against a photo in one multiplication.
    """
    zero = "000000"
    plain = _modules(quiz_id, zero, 0)
    flips = np.stack([[_modules(quiz_id, zero[:i] + str(d) + zero[i + 1:], 0) ^ plain for d in range(10)] for i in range(6)])
    varies = flips.any(axis=(0, 1))
    f = flips[:, :, varies]
    halves = [np.where(np.stack([f[h][n // 100] ^ f[h + 1][n // 10 % 10] ^ f[h + 2][n % 10] for n in range(1000)]), -1, 1).astype(np.float32) for h in (0, 3)]
    return [_modules(quiz_id, zero, m) for m in range(8)], varies, halves[0], halves[1]


def _match_code(crop: np.ndarray, quiz_id: str) -> tuple[str, float, float]:
    """(best sheet number, how well it fits from 0 to 1, lead over the runner-up)."""
    masks, varies, first, last = _expected(quiz_id)
    n = len(varies)
    size = QR_BOX[2] * SCALE / (n + 8)  # the printed code has a quiet border four squares wide
    centres = (np.arange(n) + 4.5) * size + 3 * SCALE
    reach = 2 * max(1, int(size * 0.25)) + 1
    fixed = ~varies
    top = ("", 0.0, 0.0)
    for how in ((4.0, 4.0), (3.0, 8.0), (6.0, 6.0)):
        soft = cv2.blur(_sharpen(crop, *how).astype(np.float32), (reach, reach))
        place: tuple[float, int, np.ndarray] | None = None
        for dy, dx in product(range(-10, 11, 2), repeat=2):  # paper is rarely flat
            x, y = np.meshgrid(centres + dx, centres + dy)
            seen = 255 - cv2.remap(soft, x.astype(np.float32), y.astype(np.float32), cv2.INTER_LINEAR)
            values = seen[fixed] - seen[fixed].mean()
            values /= np.linalg.norm(values) + 1e-6
            for m, look in enumerate(masks):
                want = look[fixed] - look[fixed].mean()
                fit = float(values @ want / np.linalg.norm(want))
                if place is None or fit > place[0]:
                    place = (fit, m, seen)
        _, m, seen = place  # type: ignore[misc]
        dark, light = seen[fixed & masks[m]].mean(), seen[fixed & ~masks[m]].mean()
        ink = np.clip((seen[varies] - (dark + light) / 2) / max((dark - light) / 2, 1), -1.5, 1.5)
        ink = ink / (np.linalg.norm(ink) + 1e-6) / np.sqrt(varies.sum())
        scores = (first * (ink * np.where(masks[m][varies], 1, -1))) @ last.T
        best = np.unravel_index(int(np.argmax(scores)), scores.shape)
        high = float(scores[best])
        scores[best] = -1
        lead = high - float(scores.max())
        if lead > top[2]:
            top = (f"{best[0]:03}{best[1]:03}", high, lead)
    return top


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


def read_sheet(image: np.ndarray, expected: str | None = None) -> Sheet:
    """`expected` is the quiz being marked. A sheet from another quiz is still reported as that quiz's."""
    strip = _flatten(image)
    quiz_id, sheet_no = _code(strip, expected)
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
