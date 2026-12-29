"""Counting and finding words in any writing system.

Python's \\w leaves out the vowel signs of Hindi and splits words at them, and
Chinese has no spaces at all, so simple patterns miscount both.
"""

from __future__ import annotations

import re
import unicodedata

HAN = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_HAN = re.compile(f"[{HAN}]")
_HAN_RUN = re.compile(f"[{HAN}]+")
_MARKED = re.compile(r"[\u0300-\u036f\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962\u0963\u200c\u200d\u0640]")
_WORD = re.compile(r"[^\W_][\w'’\-]*")
CHARACTERS_PER_WORD = 1.6  # about how many Chinese characters carry one English word
SENTENCE_END = r"(?<=[.!?…؟।])\s+|(?<=[。！？])"


def bare_letters(text: str) -> str:
    """Without vowel signs and joiners, so one written word is one run of letters."""
    return _MARKED.sub("", text)


def has_han(text: str) -> bool:
    return bool(_HAN.search(text))


def count_words(text: str) -> int:
    han = len(_HAN.findall(text))
    rest = _HAN_RUN.sub(" ", text) if han else text
    return len(_WORD.findall(bare_letters(rest))) + round(han / CHARACTERS_PER_WORD)


def terms(text: str) -> list[str]:
    """Words to search with. Chinese becomes pairs of neighbouring characters, the usual way to search it."""
    text = bare_letters(unicodedata.normalize("NFC", text)).lower()
    out: list[str] = []
    for run in re.findall(r"[^\W_]+", text):
        at = 0
        for m in _HAN_RUN.finditer(run):
            out += [run[at : m.start()]] if m.start() > at else []
            chars = m.group()
            out += [chars[i : i + 2] for i in range(len(chars) - 1)] or [chars]
            at = m.end()
        out += [run[at:]] if at < len(run) else []
    return out
