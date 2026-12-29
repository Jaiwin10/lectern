"""How well passages match a question, by words. Used for the teacher's files and for long web pages."""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from .scripts import has_han, terms

PIECE_WEIGHT = 0.35  # word pieces against whole words; chosen in docs/TUNING.md


def _words(text: str) -> list[str]:
    return [w for w in terms(text) if len(w) > 2 or w.isdigit() or has_han(w)]


def _pieces(query: str) -> dict[str, float]:
    """What to look for in a text from `_searchable`, and its weight: whole words, and four-letter pieces of longer ones.

    The pieces match a word in its other forms ("chloroplast" and "chloroplasts", or Russian and Turkish endings).
    """
    out: dict[str, float] = {}
    for w in _words(query):
        out[f" {w} "] = 1.0
        if len(w) > 4 and not has_han(w):
            out |= dict.fromkeys((f" {w[:3]}", *(w[i:i + 4] for i in range(len(w) - 3))), PIECE_WEIGHT)
    return out


@lru_cache(maxsize=20_000)  # chunks never change; this holds a few textbooks
def _searchable(text: str) -> str:
    return " " + "  ".join(_words(text)) + " "


def score(texts: list[str], query: str) -> np.ndarray:
    """BM25, which rewards rare words, as a share of the best score this query could get."""
    wanted = _pieces(query)
    scores = np.zeros(len(texts))
    if not texts or not wanted:
        return scores
    ready = [_searchable(t) for t in texts]
    lengths = np.array([len(t) for t in ready], dtype=float)
    size = 1.2 * (0.25 + 0.75 * lengths / lengths.mean())
    most = 0.0
    for piece, weight in wanted.items():
        counts = np.array([t.count(piece) for t in ready], dtype=float)
        found = np.count_nonzero(counts)
        rarity = weight * math.log(1 + (len(texts) - found + 0.5) / (found + 0.5))
        most += rarity * 2.2
        scores += rarity * counts * 2.2 / (counts + size)
    return scores / most
