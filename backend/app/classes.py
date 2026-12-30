"""The teacher's classes. A class is only a name, so results can be kept apart. No student details."""

from __future__ import annotations

import time
from collections import Counter
from typing import Any

import sqlalchemy as sa

from . import db, jobs, loop_db
from .scope import mine, owner
from .schema import classes, courses, links, quizzes, responses

SHOWN = (classes.c.id, classes.c.name, classes.c.created_at)  # not whose it is
NO_CLASS = "none"  # asks for answers that belong to no class; None asks for everyone


class ClassError(jobs.JobError):
    pass


def listing() -> list[dict[str, Any]]:
    with db.read() as conn:
        return db.many(conn, sa.select(*SHOWN).where(mine(classes)).order_by(classes.c.created_at))


def get(class_id: str) -> dict[str, Any] | None:
    with db.read() as conn:
        return db.one(conn, sa.select(*SHOWN).where(classes.c.id == class_id, mine(classes)))


def _name(name: str) -> str:
    name = " ".join(db.clean(name).split())
    if not 1 <= len(name) <= 60:
        raise ClassError("Give the class a name of up to 60 characters.")
    return name


def create(name: str) -> dict[str, Any]:
    row: dict[str, Any] = {"id": db.new_id(), "name": _name(name), "created_at": time.time(), "owner_id": owner()}
    with db.write() as conn:
        taken = conn.execute(sa.select(classes.c.name).where(mine(classes))).scalars()
        if row["name"].casefold() in {n.casefold() for n in taken}:
            raise ClassError("You already have a class with that name.")
        conn.execute(classes.insert().values(**row))
    return {k: row[k] for k in ("id", "name", "created_at")}


def rename(class_id: str, name: str) -> bool:
    name = _name(name)
    with db.write() as conn:
        return conn.execute(classes.update().where(classes.c.id == class_id, mine(classes)).values(name=name)).rowcount == 1


def add_counts(*many: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    out: dict[str, Counter] = {}
    for totals in many:
        for question, counts in totals.items():
            out.setdefault(question, Counter()).update(counts)
    return {q: dict(c) for q, c in out.items()}


def delete(class_id: str) -> bool:
    """Remove the class and keep its answers under "No class"."""
    with db.write() as conn:
        if conn.execute(classes.delete().where(classes.c.id == class_id, mine(classes))).rowcount != 1:
            return False
        conn.execute(responses.update().where(responses.c.class_id == class_id).values(class_id=None))
        conn.execute(quizzes.update().where(quizzes.c.class_id == class_id).values(class_id=None))
        conn.execute(courses.update().where(courses.c.class_id == class_id).values(class_id=None))
        conn.execute(links.update().where(links.c.class_id == class_id).values(class_id=None))
        for q in db.many(conn, sa.select(quizzes.c.id, quizzes.c.totals, quizzes.c.class_totals).with_for_update()):
            if class_id in q["class_totals"]:
                rest = {k: v for k, v in q["class_totals"].items() if k != class_id}
                conn.execute(quizzes.update().where(quizzes.c.id == q["id"]).values(
                    class_totals=rest, totals=add_counts(q["totals"], q["class_totals"][class_id]),
                ))
    return True


# ---------------------------------------------------------------- answers by class

def answers(quiz: dict[str, Any], class_id: str | None) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]]:
    """(sheets, typed totals) for one class, for answers without a class, or for everyone."""
    sheets = loop_db.list_responses(quiz["id"])
    if class_id is None:
        return sheets, add_counts(quiz["totals"], *quiz["class_totals"].values())
    if class_id == NO_CLASS:
        return [r for r in sheets if r["class_id"] is None], quiz["totals"]
    return [r for r in sheets if r["class_id"] == class_id], quiz["class_totals"].get(class_id, {})


def taking(quiz: dict[str, Any]) -> list[str]:
    """Classes with answers to this quiz, plus NO_CLASS if some answers have none."""
    sheets = loop_db.list_responses(quiz["id"])
    found = {r["class_id"] or NO_CLASS for r in sheets} | {k for k, v in quiz["class_totals"].items() if any(sum(c.values()) for c in v.values())}
    if any(sum(c.values()) for c in quiz["totals"].values()):
        found.add(NO_CLASS)
    return [c["id"] for c in listing() if c["id"] in found] + [NO_CLASS] * (NO_CLASS in found)


def save_totals(quiz_id: str, class_id: str | None, totals: dict[str, dict[str, int]]) -> None:
    with db.write() as conn:
        row = db.one(conn, sa.select(quizzes.c.class_totals).where(quizzes.c.id == quiz_id).with_for_update())
        if row is None:
            return
        values = {"class_totals": {**row["class_totals"], class_id: totals}} if class_id else {"totals": totals}
        conn.execute(quizzes.update().where(quizzes.c.id == quiz_id).values(**db.clean(values)))


def move(quiz_id: str, source: str | None, target: str | None) -> int:
    """Move a pile of sheets and typed totals added under the wrong class."""
    c = responses.c
    here = c.class_id == source if source else c.class_id.is_(None)
    with db.write() as conn:
        row = db.one(conn, sa.select(quizzes.c.totals, quizzes.c.class_totals).where(quizzes.c.id == quiz_id).with_for_update())
        if row is None or source == target:
            return 0
        moved = conn.execute(responses.update().where(c.quiz_id == quiz_id, here).values(class_id=target)).rowcount
        by_class = dict(row["class_totals"])
        typed = by_class.pop(source, {}) if source else row["totals"]
        values: dict[str, Any] = {}
        if target:
            by_class[target] = add_counts(by_class.get(target, {}), typed)
        values["totals"] = (row["totals"] if source else {}) if target else add_counts(row["totals"], typed)
        values["class_totals"] = by_class
        conn.execute(quizzes.update().where(quizzes.c.id == quiz_id).values(**values))
    return moved
