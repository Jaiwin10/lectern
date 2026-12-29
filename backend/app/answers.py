"""Remembers AI answers for a week, so the same question is never paid for twice.

Free allowances count requests. A retried step, or a review of passages that
haven't changed since the draft was checked, reuses what was already answered.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

import sqlalchemy as sa

from . import db
from .schema import ai_answers

KEEP = 7 * 86_400


def key(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def get(k: str) -> dict[str, Any] | None:
    with db.read() as conn:
        row = db.one(conn, sa.select(ai_answers.c.answer).where(ai_answers.c.key == k, ai_answers.c.created_at > time.time() - KEEP))
    return row["answer"] if row else None


def put(k: str, answer: dict[str, Any]) -> None:
    with db.write() as conn:
        conn.execute(ai_answers.delete().where(ai_answers.c.key == k))
        conn.execute(ai_answers.insert().values(key=k, answer=db.clean(answer), created_at=time.time()))


def purge() -> None:
    with db.write() as conn:
        conn.execute(ai_answers.delete().where(ai_answers.c.created_at <= time.time() - KEEP))
