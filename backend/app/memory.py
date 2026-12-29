"""What a class has shown over time, and when to check again.

This is bookkeeping, not a judgement of students. It reports how often a
misunderstanding appeared in each quiz, and suggests a date for the next check.
Gaps grow while an idea stays away, because spaced checks reveal whether
learning lasted better than one check right after the lesson does.
"""

from __future__ import annotations

import time
from typing import Any

import sqlalchemy as sa

from . import classes, db, results
from .scope import mine
from .schema import lessons, quizzes

DAY = 86_400
GAPS = (7, 21, 56)      # days until the next check, by number of clear checks in a row
STILL_COMMON_GAP = 3


def _status(flags: list[bool]) -> str:
    if not flags[-1]:
        return "holding"
    # Flagged now, clear at some earlier point: it returned.
    return "came_back" if False in flags[:-1] else "still_common"


def _next(history: list[dict[str, Any]]) -> float:
    clear = 0
    for h in reversed(history):
        if h["flagged"]:
            break
        clear += 1
    gap = GAPS[min(clear, len(GAPS)) - 1] if clear else STILL_COMMON_GAP
    return history[-1]["at"] + gap * DAY


def timeline(class_id: str | None, now: float | None = None) -> list[dict[str, Any]]:
    """Every misunderstanding this class has been tested on, most overdue first."""
    now = now or time.time()
    with db.read() as conn:
        rows = db.many(conn, sa.select(quizzes, lessons.c.title.label("lesson_title"))
                       .join(lessons, lessons.c.id == quizzes.c.lesson_id)
                       .where(quizzes.c.frozen_at.is_not(None), mine(lessons)).order_by(quizzes.c.frozen_at))
    found: dict[str, dict[str, Any]] = {}
    for quiz in rows:
        sheets, totals = classes.answers(quiz, class_id)
        if not sheets and not totals:
            continue
        at = max((r["created_at"] for r in sheets), default=quiz["frozen_at"])
        targets = {m["id"]: m for m in quiz["misconceptions"]}
        for f in results.analyse(quiz, results.tally(quiz, sheets, totals))["findings"]:
            if f["rate"] is None:
                continue
            target = targets[f["misconception_id"]]
            entry = found.setdefault(f["misconception_id"], {
                "misconception_id": f["misconception_id"], "text": f["text"], "history": [],
                "lesson_id": target.get("lesson_id") or quiz["lesson_id"], "lesson_title": target.get("lesson_title") or quiz["lesson_title"],
                "heading": f["heading"], "excerpt": f["excerpt"],
            })
            entry["history"].append({
                "quiz_id": quiz["id"], "at": at, "choices": f["choices"], "answers": f["answers"], "rate": f["rate"], "flagged": f["flagged"],
            })
    out = []
    for entry in found.values():
        entry["history"].sort(key=lambda h: h["at"])
        due = _next(entry["history"])
        out.append({**entry, "status": _status([h["flagged"] for h in entry["history"]]), "next_check": due, "due": due <= now})
    order = {"came_back": 0, "still_common": 1, "holding": 2}
    out.sort(key=lambda e: (not e["due"], order[e["status"]] if e["due"] else 0, e["next_check"]))
    return out


def weak(class_id: str | None, lesson_ids: list[str]) -> list[dict[str, Any]]:
    """Ideas from these lessons that were still common the last time they were checked."""
    return [e for e in timeline(class_id) if e["lesson_id"] in lesson_ids and e["status"] != "holding"]


def last_seen(class_id: str | None, quiz_id: str, before: float) -> dict[str, dict[str, Any]]:
    """How common each idea was in the check before this quiz, so a review can show then and now."""
    out = {}
    for e in timeline(class_id):
        earlier = [h for h in e["history"] if h["quiz_id"] != quiz_id and h["at"] <= before]
        if earlier:
            out[e["misconception_id"]] = {k: earlier[-1][k] for k in ("at", "choices", "answers", "rate")}
    return out
