"""Cover art for PDFs: a grainy dark red gradient behind fluted glass, with bubbles.

It mirrors the shader in frontend/src/fx/glass.ts, so paper and screen look alike.
"""

from __future__ import annotations

import hashlib
import math
from io import BytesIO

import numpy as np
from PIL import Image

RAMP_AT = np.array([0.0, 0.26, 0.48, 0.68, 0.87, 1.05])
RAMP = np.array([
    [0.075, 0.008, 0.018], [0.25, 0.016, 0.044], [0.50, 0.030, 0.090],
    [0.74, 0.075, 0.150], [0.93, 0.36, 0.35], [1.0, 0.80, 0.75],
])


def seed_for(text: str) -> float:
    """A steady number between 0 and 6.28, so a lesson always gets the same cover."""
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF * 2 * math.pi


def _smooth(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _field(x: np.ndarray, y: np.ndarray, w: float, h: float, seed: float, floor: float) -> np.ndarray:
    k = max(h, w) * 0.72
    px, py = x / k, y / k
    qx = px + 0.30 * np.sin(py * 2.3 + seed)
    qy = py + 0.26 * np.sin(px * 1.7 + seed * 1.7)
    a = 0.5 + 0.5 * np.sin(qx * 2.1 + 1.5 * np.sin(qy * 1.5 + seed))
    b = 0.5 + 0.5 * np.sin(qy * 2.7 - qx * 1.25 + seed * 2.1)
    glow = 0.30 * np.exp(-(((x - w * 0.74) / k) ** 2 + ((y - h * 0.2) / k) ** 2) * 5)
    t = a * 0.55 + b * 0.42 - 0.04 + glow
    return t * (1 - 0.66 * _smooth(floor - 0.3, floor + 0.14, y / h))


def _colour(t: np.ndarray) -> np.ndarray:
    return np.stack([np.interp(t, RAMP_AT, RAMP[:, i]) for i in range(3)], axis=-1)


def glass(w: int, h: int, key: str, bubbles: list[tuple[float, float, float]] = (), rib: float = 26, floor: float = 0.62) -> bytes:
    """A JPEG of the glass. `bubbles` are x, y, radius in pixels from the top left."""
    seed = seed_for(key)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    n = (xx / rib) % 1 * 2 - 1
    middle = (np.floor(xx / rib) + 0.5) * rib
    bent = middle + n * (0.62 + 0.34 * n * n) * rib
    t = _field(bent, yy, w, h, seed, floor)
    img = _colour(t)
    img *= (1 - np.abs(n) ** 5 * 0.34)[..., None]
    shine = np.exp(-(((n + 0.62) / 0.13) ** 2)) * (0.04 + 0.13 * t)
    img += shine[..., None] * np.array([1.0, 0.72, 0.70])

    for x, y, r in bubbles:
        x0, x1 = int(max(0, x - r * 1.5)), int(min(w, x + r * 1.5))
        y0, y1 = int(max(0, y - r * 1.4)), int(min(h, y + r * 1.7))
        if x1 <= x0 or y1 <= y0:
            continue
        sx, sy = xx[y0:y1, x0:x1], yy[y0:y1, x0:x1]
        box = img[y0:y1, x0:x1]
        fall = np.hypot(sx - x, sy - y - r * 0.16)
        box *= (1 - 0.42 * (1 - _smooth(r * 0.72, r * 1.34, fall)))[..., None]
        dx, dy = (sx - x) / r, (sy - y) / r
        l2 = dx * dx + dy * dy
        dist = np.sqrt(l2)
        z = np.sqrt(np.clip(1 - l2, 0, 1))
        mag = 0.64 + 0.52 * l2**2 + 0.5 * l2**3
        ball = _colour(_field(x + dx * r * mag, y + dy * r * mag + r * 0.1, w, h, seed, floor)) * 1.06 + np.array([0.03, 0.006, 0.01])
        rim = (1 - z) ** 2.6
        ball += (rim * (0.34 + 0.38 * np.clip(-0.55 * dx - 0.83 * dy, 0, None)))[..., None] * np.array([1.0, 0.74, 0.70])
        low = np.clip(dx * 0.52 + dy * 0.74 + z * 0.38, 0, 1) ** 7
        ball += (low * 0.24)[..., None] * np.array([1.0, 0.62, 0.58])
        hx, hy = dx + 0.38, dy + 0.50
        spot = np.hypot((0.8 * hx + 0.6 * hy) / 0.25, (-0.6 * hx + 0.8 * hy) / 0.11)
        ball += ((1 - _smooth(0.55, 1, spot)) * 0.72 + (1 - _smooth(0.4, 1, np.hypot(dx - 0.46, dy - 0.56) / 0.055)) * 0.5)[..., None]
        alpha = (1 - _smooth(1 - 1.6 / r, 1 + 0.6 / r, dist))[..., None]
        box[:] = box * (1 - alpha) + ball * alpha

    grain = np.random.default_rng(int(seed * 1e6)).random((h, w), dtype=np.float32) - 0.5
    img += (grain * 0.055)[..., None]
    out = BytesIO()
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(out, "JPEG", quality=88)
    return out.getvalue()


def pack(sizes: list[float], x0: float, y0: float, x1: float, y1: float, key: str) -> list[tuple[float, float, float]]:
    """Place circles whose areas follow `sizes` inside a box without overlaps."""
    if not sizes:
        return []
    rng = np.random.default_rng(int(seed_for(key) * 1e6))
    area = (x1 - x0) * (y1 - y0)
    base = np.sqrt(np.maximum(np.array(sizes, dtype=float), 1.5))
    for fill in (0.46, 0.42, 0.38, 0.33, 0.28, 0.22, 0.16):
        r = np.minimum(base * math.sqrt(area * fill / (math.pi * float((base**2).sum()))), min(x1 - x0, y1 - y0) / 2.05)
        pos = np.stack([rng.uniform(x0, x1, len(r)), rng.uniform(y0, y1, len(r))], axis=1)
        gap = float(r.mean()) * 0.10
        for _ in range(900):
            worst = 0.0
            for i in range(len(r)):
                for j in range(i + 1, len(r)):
                    d = pos[j] - pos[i]
                    dist = math.hypot(*d) or 0.01
                    over = r[i] + r[j] + gap - dist
                    if over > 0:
                        worst = max(worst, over)
                        pos[i] -= d / dist * over * 0.5
                        pos[j] += d / dist * over * 0.5
            pos[:, 0] = np.clip(pos[:, 0], x0 + r, x1 - r)
            pos[:, 1] = np.clip(pos[:, 1], y0 + r, y1 - r)
            if worst < 0.5:
                return [(float(p[0]), float(p[1]), float(q)) for p, q in zip(pos, r)]
    return [(float(p[0]), float(p[1]), float(q)) for p, q in zip(pos, r)]


def ball(size: int = 160, solid: bool = True) -> Image.Image:
    """One glossy bubble with a transparent background."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    r = size / 2 - 1
    dx, dy = (xx - size / 2 + 0.5) / r, (yy - size / 2 + 0.5) / r
    dist = np.hypot(dx, dy)
    g = np.hypot(dx + 0.35, dy + 0.45) / 1.45
    if solid:
        stops, cols = [0, 0.38, 1], np.array([[230, 90, 98], [169, 15, 40], [77, 3, 17]])
    else:
        stops, cols = [0, 0.6, 1], np.array([[255, 255, 255], [255, 241, 239], [240, 190, 186]])
    rgb = np.stack([np.interp(g, stops, cols[:, i]) for i in range(3)], axis=-1)
    hx, hy = dx + 0.36, dy + 0.5
    spot = 1 - _smooth(0.6, 1, np.hypot((0.8 * hx + 0.6 * hy) / 0.27, (-0.6 * hx + 0.8 * hy) / 0.12))
    rgb += (255 - rgb) * (spot * 0.7)[..., None]
    alpha = (1 - _smooth(1 - 2 / r, 1, dist)) * 255
    return Image.fromarray(np.dstack([rgb, alpha]).clip(0, 255).astype(np.uint8), "RGBA")
