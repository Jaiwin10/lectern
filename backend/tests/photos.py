"""Makes realistic test photos: renders the real PDF, draws pen marks, then 'photographs' it."""

import cv2
import numpy as np
import pypdfium2 as pdfium

from app import sheets
from app.quiz import KEYS
from app.locks import PDFIUM
from app.scan import _bgr

DPI = 200
PX = DPI / 25.4


def pages(pdf):
    with PDFIUM:  # jobs from an earlier test may still be reading a PDF
        doc = pdfium.PdfDocument(pdf)
        out = [_bgr(doc[i].render(scale=DPI / 72).to_pil()) for i in range(len(doc))]
        doc.close()
        return out


def at(page, x, y):
    top = page.shape[0] - (sheets._BOTTOM + sheets.STRIP_H) * PX
    return int((sheets._LEFT + x) * PX), int(top + y * PX)


def mark(page, question, key, rng, style="fill", colour=(40, 30, 30)):
    x, y = at(page, *sheets.bubble(question, KEYS.index(key)))
    r = sheets.BUBBLE_R * PX
    if style == "fill":  # scribbled strokes, a little off-centre
        x, y = x + rng.integers(-3, 4), y + rng.integers(-3, 4)
        for off in np.arange(-r * 0.85, r * 0.86, 3.2):
            half = np.sqrt(max(r * r * 0.8 - off * off, 0))
            cv2.line(page, (int(x - half), int(y + off + rng.integers(-1, 2))), (int(x + half), int(y + off + rng.integers(-1, 2))), colour, 3, cv2.LINE_AA)
    elif style == "tick":
        cv2.polylines(page, [np.int32([(x - r * .6, y), (x - r * .1, y + r * .6), (x + r * .9, y - r * .9)])], False, colour, 3, cv2.LINE_AA)
    return page


def photograph(page, rng, tilt=0.06, angle=None, shade=0.45, blur=0.9, noise=5, curl=0.0, quality=80, height=2200):
    h, w = page.shape[:2]
    if curl:  # paper bowing in the middle
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        page = cv2.remap(page, xs, ys + curl * PX * np.sin(np.pi * xs / w), cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    scale = height * 0.8 / h
    W = H = int(height * 1.15)
    corners = np.float32([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]) * scale
    a = np.deg2rad(rng.uniform(-12, 12) if angle is None else angle)
    turn = np.float32([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    corners = corners @ turn.T + W / 2 + rng.uniform(-tilt, tilt, (4, 2)).astype(np.float32) * w * scale
    m = cv2.getPerspectiveTransform(np.float32([(0, 0), (w, 0), (w, h), (0, h)]), np.float32(corners))
    desk = np.full((H, W, 3), (70, 95, 120), np.uint8)
    out = cv2.warpPerspective(page, m, (W, H), dst=desk, flags=cv2.INTER_AREA, borderMode=cv2.BORDER_TRANSPARENT).astype(np.float32)
    ys, xs = np.mgrid[0:H, 0:W] / H
    d = rng.uniform(0, 2 * np.pi)
    ramp = np.clip(0.5 + (xs - .5) * np.cos(d) + (ys - .5) * np.sin(d), 0, 1)
    out *= (1 - shade * ramp)[..., None] * np.float32([0.88, 0.96, 1.0])  # shadow and warm light
    out = cv2.GaussianBlur(out, (0, 0), blur) + rng.normal(0, noise, out.shape)
    ok, jpg = cv2.imencode(".jpg", np.clip(out, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, quality])
    assert ok
    return jpg.tobytes()
