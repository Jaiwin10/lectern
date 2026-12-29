"""Storage for the learning loop: misunderstandings, quizzes, responses and repairs."""

from __future__ import annotations

import time
from typing import Any

import sqlalchemy as sa

from . import db
from .scope import mine
from .schema import lessons, misconceptions, quizzes, repairs, responses

CROP_LIFETIME = 24 * 3600


# ---------------------------------------------------------------- misunderstandings

def list_misconceptions(lesson_id: str) -> list[dict[str, Any]]:
    c = misconceptions.c
    with db.read() as conn:
        return db.many(conn, sa.select(misconceptions).where(c.lesson_id == lesson_id).order_by(c.position))


def replace_misconceptions(lesson_id: str, items: list[dict[str, Any]]) -> None:
    rows = [
        {
            "id": m.get("id") or db.new_id(), "lesson_id": lesson_id, "position": i, "text": m["text"],
            "origin": m["origin"], "source_id": m.get("source_id"),
            "heading": m.get("heading") or "", "excerpt": m.get("excerpt") or "",
        }
        for i, m in enumerate(db.clean(items))
    ]
    with db.write() as conn:
        conn.execute(misconceptions.delete().where(misconceptions.c.lesson_id == lesson_id))
        if rows:
            conn.execute(misconceptions.insert(), rows)


# ---------------------------------------------------------------- quizzes

def create_quiz(lesson_id: str, questions: list, targets: list, parent_id: str | None = None, warnings: list | None = None, **more: Any) -> str:
    quiz_id = db.new_id()
    with db.write() as conn:
        conn.execute(quizzes.insert().values(
            id=quiz_id, lesson_id=lesson_id, parent_id=parent_id, questions=db.clean(questions),
            misconceptions=db.clean(targets), warnings=db.clean(warnings or []), excluded=[], totals={}, same_group=True, created_at=time.time(), class_totals={}, **more,
        ))
    return quiz_id


def get_quiz(quiz_id: str) -> dict[str, Any] | None:
    with db.read() as conn:
        return db.one(conn, sa.select(quizzes).join(lessons, lessons.c.id == quizzes.c.lesson_id).where(quizzes.c.id == quiz_id, mine(lessons)))


def list_quizzes(lesson_id: str) -> list[dict[str, Any]]:
    c = quizzes.c
    with db.read() as conn:
        return db.many(conn, sa.select(quizzes).where(c.lesson_id == lesson_id).order_by(c.created_at))


def update_quiz(quiz_id: str, *, only_draft: bool = False, **fields: Any) -> bool:
    where = [quizzes.c.id == quiz_id]
    if only_draft:
        where.append(quizzes.c.frozen_at.is_(None))
    with db.write() as conn:
        return conn.execute(quizzes.update().where(*where).values(**db.clean(fields))).rowcount == 1


def delete_quiz(quiz_id: str) -> None:
    with db.write() as conn:
        conn.execute(quizzes.delete().where(quizzes.c.id == quiz_id))


# ---------------------------------------------------------------- responses

def add_response(quiz_id: str, sheet_no: str, answers: dict, review: dict, class_id: str | None = None) -> dict[str, Any]:
    """Store one sheet. A repeated sheet number waits for the teacher instead of being counted."""
    c = responses.c
    with db.write() as conn:
        # Locking the quiz row makes two uploads of the same sheet take turns.
        conn.execute(sa.select(quizzes.c.id).where(quizzes.c.id == quiz_id).with_for_update())
        seen = conn.execute(sa.select(c.id).where(c.quiz_id == quiz_id, c.sheet_no == sheet_no).limit(1)).first()
        row = {
            "id": db.new_id(), "quiz_id": quiz_id, "sheet_no": sheet_no, "status": "duplicate" if seen else "counted",
            "answers": answers, "review": review, "created_at": time.time(), "source": "sheet", "class_id": class_id,
        }
        conn.execute(responses.insert().values(**row))
    return row


def list_responses(quiz_id: str) -> list[dict[str, Any]]:
    c = responses.c
    with db.read() as conn:
        return db.many(conn, sa.select(responses).where(c.quiz_id == quiz_id).order_by(c.created_at))


def settle(response_id: str, quiz_id: str, question_id: str, answer: str | None) -> bool:
    """Record the teacher's reading of an unclear answer and delete its picture."""
    c = responses.c
    with db.write() as conn:
        row = db.one(conn, sa.select(responses).where(c.id == response_id, c.quiz_id == quiz_id).with_for_update())
        if row is None or question_id not in row["review"]:
            return False
        review = {k: v for k, v in row["review"].items() if k != question_id}
        conn.execute(responses.update().where(c.id == response_id).values(
            answers={**row["answers"], question_id: answer}, review=review,
        ))
        return True


def decide_duplicate(response_id: str, quiz_id: str, keep: bool) -> bool:
    c = responses.c
    where = (c.id == response_id, c.quiz_id == quiz_id, c.status == "duplicate")
    query = responses.update().where(*where).values(status="counted") if keep else responses.delete().where(*where)
    with db.write() as conn:
        return conn.execute(query).rowcount == 1


def delete_response(response_id: str, quiz_id: str) -> bool:
    c = responses.c
    with db.write() as conn:
        return conn.execute(responses.delete().where(c.id == response_id, c.quiz_id == quiz_id)).rowcount == 1


def purge_crops(now: float | None = None) -> int:
    """Delete pictures of unclear answers after 24 hours. The answer stays open to settle from paper."""
    cutoff = (now or time.time()) - CROP_LIFETIME
    c = responses.c
    purged = 0
    with db.write() as conn:
        for row in db.many(conn, sa.select(c.id, c.review).where(c.created_at < cutoff).with_for_update()):
            if any(v.get("crop") for v in row["review"].values()):
                review = {k: {**v, "crop": None} for k, v in row["review"].items()}
                conn.execute(responses.update().where(c.id == row["id"]).values(review=review))
                purged += 1
    return purged


# ---------------------------------------------------------------- repairs

def add_repair(quiz_id: str, misconception_id: str, version_id: int) -> None:
    with db.write() as conn:
        conn.execute(repairs.insert().values(
            quiz_id=quiz_id, misconception_id=misconception_id, version_id=version_id, applied_at=time.time(),
        ))


def repaired_ids(quiz_id: str) -> set[str]:
    with db.read() as conn:
        return set(conn.execute(sa.select(repairs.c.misconception_id).where(repairs.c.quiz_id == quiz_id)).scalars())
