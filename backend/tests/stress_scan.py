"""How the sheet reader holds up on simulated photos. Not part of the test suite.

    python -m tests.stress_scan 150

Simulated photos can't replace real ones; the design asks for 200 real sheets as well.
"""

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

from app import scan, sheets
from app.quiz import KEYS
from tests.photos import mark, pages, photograph
from tests.quizdata import quiz

PENS = [(40, 30, 30), (150, 60, 30), (50, 40, 200), (110, 110, 110), (150, 150, 150)]


def trial(seed: int) -> Counter:
    cv2.setNumThreads(1)
    rng = np.random.default_rng(10_000 + seed)
    out: Counter = Counter()
    page = pages(sheets.build_pdf("Stress", quiz(id="abc123def456"), 1))[0]
    want = {}
    for q in range(5):
        choice = rng.choice([*KEYS, None])
        want[f"Q{q + 1}"] = choice
        if choice:
            mark(page, q, choice, rng, colour=PENS[seed % 5])
    jpg = photograph(
        page, rng, angle=rng.uniform(0, 360), tilt=rng.uniform(0, .11), shade=rng.uniform(0, .8), blur=rng.uniform(.5, 3),
        noise=rng.uniform(1, 14), curl=rng.uniform(-2.5, 2.5), quality=int(rng.integers(35, 95)), height=int(rng.integers(1200, 2800)),
    )
    try:
        sheet = scan.read_sheet(scan.images_from("p.jpg", jpg)[0])
    except scan.ScanError as exc:
        out["photo refused: " + str(exc)[:45]] += 1
        return out
    for qid, choice in want.items():
        if qid in sheet.review:
            out["asked the teacher"] += 1
        else:
            out["read correctly" if sheet.answers[qid] == choice else "READ WRONG"] += 1
    return out


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    total: Counter = Counter()
    with ProcessPoolExecutor(4) as pool:
        for c in pool.map(trial, range(n), chunksize=8):
            total += c
    print(f"{n} photos, 5 answers each")
    for k, v in total.most_common():
        print(f"{v:5}  {k}")
