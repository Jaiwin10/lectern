"""Measure how well Lectern finds the passage that answers a question. No AI is used.

    python -m evals.search tune        while choosing settings
    python -m evals.search test        for the numbers in docs/TUNING.md

Two tasks: finding the right page of a teacher's file, by words alone, in nine languages; and keeping the answer when a
long web page is cut down to an excerpt. Questions come from XQuAD and SQuAD 1.1 (CC BY-SA 4.0), downloaded on first use.
The first 24 articles are for tuning and the last 24 for testing.
"""

from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import httpx
import numpy as np

from app import matching, research

DATA = Path(__file__).parent / ".data"
XQUAD = "https://raw.githubusercontent.com/google-deepmind/xquad/master/xquad.{}.json"
SQUAD = "https://raw.githubusercontent.com/rajpurkar/SQuAD-explorer/master/dataset/dev-v1.1.json"
LANGUAGES = "en es de ar hi zh tr vi ru".split()


def articles(name: str, part: str) -> list[dict]:
    path = DATA / f"{name}.json"
    if not path.exists():
        DATA.mkdir(exist_ok=True)
        reply = httpx.get(SQUAD if name == "squad" else XQUAD.format(name), timeout=60, follow_redirects=True).raise_for_status()
        path.write_bytes(reply.content)
    data = json.loads(path.read_text())["data"]
    return data[:24] if part == "tune" else data[24:]


def pages(job: tuple[str, str]) -> str:
    """Each paragraph is a page of one book. Which page answers the question?"""
    language, part = job
    book = [p for a in articles(language, part) for p in a["paragraphs"]]
    texts, places = [p["context"] for p in book], []
    for n, p in enumerate(book):
        for q in p["qas"]:
            fit = matching.score(texts, q["question"])
            places.append(1 + int((fit > fit[n]).sum()) if fit[n] else 999)
    at = np.array(places)
    return f"{language:8} right page first {100 * (at == 1).mean():5.1f}%   in the first three {100 * (at <= 3).mean():5.1f}%   {len(at)} questions"


def excerpts(job: tuple[str, int, int]) -> str:
    """Whole articles cut to `limit` characters for `group` questions at once. Is each answer still there?"""
    part, limit, group = job
    kept = asked = 0
    for i, a in enumerate(articles("squad", part)):
        text = "\n\n".join(p["context"] for p in a["paragraphs"])
        questions = [(q["question"], q["answers"][0]["text"]) for p in a["paragraphs"] for q in p["qas"]]
        random.Random(i).shuffle(questions)
        for start in range(0, 39, group):
            some = questions[start:start + group]
            short = research.select_relevant(text, [" ".join(research.keywords(q)) for q, _ in some], limit)
            kept += sum(answer in short for _, answer in some)
            asked += len(some)
    return f"{limit} characters, {group} question{'s' if group > 1 else ' '}   answer kept {100 * kept / asked:5.1f}%   {asked} questions"


if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else "test"
    for name in ("squad", *LANGUAGES):
        articles(name, part)  # download before the workers start
    with ProcessPoolExecutor() as pool:
        first, second = pool.map(pages, [(x, part) for x in LANGUAGES]), pool.map(excerpts, [(part, n, g) for n in (1400, 3500) for g in (1, 3)])
        print(f"Finding a page by words ({part})", *first, "Cutting a long page to an excerpt", *second, sep="\n")
