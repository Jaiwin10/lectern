"""Teach each other: every student explains something and has something explained.

Tools for peer discussion usually pair students who chose different answers to one question, so one
of them teaches and the other listens. Here the whole quiz is used. A student who has question 1
right and question 3 wrong is matched with someone who has the opposite, so both have something to
give. It is a maximum-weight matching, not AI, and it needs no names or seats: two phones show the
same number and their owners find each other.

Afterwards each phone asks again only about the question that was explained to it. That shows which
wrong ideas a conversation shifted, and which still need the teacher.
"""

from __future__ import annotations

import random
import time
from itertools import product
from typing import Any

import networkx as nx
import sqlalchemy as sa

from . import db
from .schema import responses, swaps

BLOCK = 80              # bigger crowds are matched in blocks, to stay quick
RECENT = 3 * 3600       # only phones that answered this lesson, not another class yesterday
LASTS = 2 * 3600        # a forgotten swap ends by itself

Answers = dict[str, "str | None"]


# ---------------------------------------------------------------- matching

def _needs(quiz: dict[str, Any], people: dict[str, Answers]) -> dict[str, dict[str, float]]:
    """For each student, how much each question they missed needs explaining."""
    out: dict[str, dict[str, float]] = {}
    missed = {
        q["id"]: sum(1 for a in people.values() if a.get(q["id"]) != _right(q)) / max(1, len(people)) for q in quiz["questions"]
    }
    for who, answers in people.items():
        out[who] = {}
        for q in quiz["questions"]:
            chosen = answers.get(q["id"])
            if chosen == _right(q):
                continue
            option = next((o for o in q["options"] if o["key"] == chosen), None)
            # A known wrong idea matters most, then a wrong answer, then a skipped question.
            weight = 1.0 if option is None else 3.0 if option["misconception_id"] else 2.0
            out[who][q["id"]] = weight + missed[q["id"]]
    return out


def _right(q: dict[str, Any]) -> str | None:
    return next((o["key"] for o in q["options"] if o["correct"]), None)


def _best(me: str, others: list[str], needs: dict[str, dict[str, float]]) -> str | None:
    """The question most worth having explained to `me` by one of `others`."""
    can = {q: w for q, w in needs[me].items() if any(q not in needs[o] for o in others)}
    return max(can, key=lambda q: (can[q], q)) if can else None


def _worth(a: str, b: str, needs: dict[str, dict[str, float]]) -> float:
    to_a, to_b = _best(a, [b], needs), _best(b, [a], needs)
    gain = (needs[a][to_a] if to_a else 0) + (needs[b][to_b] if to_b else 0)
    return 1 + 20 * (bool(to_a) + bool(to_b)) + 40 * (bool(to_a) and bool(to_b)) + gain


def match(quiz: dict[str, Any], people: dict[str, Answers], seed: int | None = None) -> list[dict[str, Any]]:
    """Groups of two, and one of three when the number is odd."""
    needs = _needs(quiz, people)
    order = sorted(people)
    random.Random(seed).shuffle(order)
    pairs: list[list[str]] = []
    for start in range(0, len(order), BLOCK):
        block = order[start : start + BLOCK]
        graph = nx.Graph()
        graph.add_nodes_from(block)
        graph.add_weighted_edges_from((a, b, _worth(a, b, needs)) for i, a in enumerate(block) for b in block[i + 1 :])
        found = [sorted(p) for p in nx.max_weight_matching(graph, maxcardinality=True)]
        pairs += found
        paired = {x for p in found for x in p}
        alone = [x for x in block if x not in paired]
        if alone and pairs:
            one = alone[0]
            max((p for p in pairs if len(p) == 2), key=lambda p: sum(_worth(one, x, needs) for x in p)).append(one)
    pairs.sort(key=lambda p: order.index(p[0]))
    return [{"n": n, "members": _tasks(quiz, group, needs)} for n, group in enumerate(pairs, 1)]


def _tasks(quiz: dict[str, Any], group: list[str], needs: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    # What each person could have explained, and by whom. Choosing one at a time can block the circle that
    # helps all three (a helps b, b helps c, c helps a), so every combination is tried. Groups are tiny.
    choices = [
        [(None, None, 0.0)] + [(q, o, w) for q, w in needs[me].items() for o in group if o != me and q not in needs[o]] for me in group
    ]
    gets: dict[str, str | None] = dict.fromkeys(group)
    gives: dict[str, str | None] = dict.fromkeys(group)
    best = (0, 0.0)
    for plan in product(*choices):
        teaching: dict[str, str] = {}
        # Nobody explains more than one question.
        if any(teaching.setdefault(o, q) != q for q, o, _ in plan if o):
            continue
        score = (sum(1 for q, _, _ in plan if q), sum(w for _, _, w in plan))
        if score > best:
            best = score
            gets = {me: q for me, (q, _, _) in zip(group, plan)}
            gives = {me: teaching.get(me) for me in group}
    out = [{"id": me, "gives": gives[me], "gets": gets[me], "compare": None} for me in group]
    if not any(gets.values()):
        # Nobody can explain anything new, so they compare reasons on a question they agree about.
        shared = next((q["id"] for q in quiz["questions"] if all(q["id"] not in needs[me] for me in group)), quiz["questions"][0]["id"])
        for m in out:
            m["compare"] = shared
    for m in out:
        if not (m["gives"] or m["gets"] or m["compare"]):  # a third person: they join the talk
            m["compare"] = next(o["gets"] for o in out if o["gets"])
    return out


# ---------------------------------------------------------------- storage

def get(quiz_id: str, conn: sa.Connection | None = None) -> dict[str, Any] | None:
    query = sa.select(swaps).where(swaps.c.quiz_id == quiz_id)
    if conn is not None:
        return db.one(conn, query)
    with db.read() as own:
        return db.one(own, query)


def active(swap: dict[str, Any] | None) -> bool:
    return bool(swap) and swap["state"] != "done" and time.time() - swap["started_at"] < LASTS


def here(conn: sa.Connection, quiz_id: str, class_id: str | None) -> list[dict[str, Any]]:
    """Phones that answered in this sitting. The class before may have used the same quiz an hour ago."""
    c = responses.c
    mine = c.class_id == class_id if class_id else c.class_id.is_(None)
    return db.many(conn, sa.select(responses).where(c.quiz_id == quiz_id, mine, c.source == "phone", c.created_at > time.time() - RECENT))


def begin(conn: sa.Connection, quiz: dict[str, Any], class_id: str | None = None) -> int:
    """Match everyone here. Returns the number of groups, or 0 if there are too few people."""
    people = {r["id"]: r["answers"] for r in here(conn, quiz["id"], class_id)}
    if len(people) < 2:
        return 0
    groups = match(quiz, people)
    was = get(quiz["id"], conn)
    # Keep what other classes did with this quiz, so their results still show it.
    past = [{**g, "past": True} for g in (was["groups"] if was else []) if not any(m["id"] in people for m in g["members"])]
    conn.execute(swaps.delete().where(swaps.c.quiz_id == quiz["id"]))
    conn.execute(responses.update().where(responses.c.id.in_(list(people))).values(again=None))
    conn.execute(swaps.insert().values(quiz_id=quiz["id"], state="talk", groups=past + groups, started_at=time.time()))
    return len(groups)


def to_state(quiz_id: str, state: str, *came_from: str) -> bool:
    with db.write() as conn:
        c = swaps.c
        return conn.execute(swaps.update().where(c.quiz_id == quiz_id, c.state.in_(came_from)).values(state=state)).rowcount == 1


# ---------------------------------------------------------------- what each side sees

def for_phone(quiz: dict[str, Any], swap: dict[str, Any], mine: dict[str, Any]) -> dict[str, Any] | None:
    for group in swap["groups"]:
        if group.get("past"):
            continue
        me = next((m for m in group["members"] if m["id"] == mine["id"]), None)
        if me:
            return {
                "state": swap["state"], "number": group["n"], "size": len(group["members"]),
                "gives": me["gives"], "gets": me["gets"], "compare": me["compare"], "done": mine["again"] is not None,
            }
    return None


def outcome(quiz: dict[str, Any], swap: dict[str, Any] | None, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """What changed among the students a partner explained something to."""
    if not swap:
        return None
    by_id = {r["id"]: r for r in rows}
    groups = [g for g in swap["groups"] if any(m["id"] in by_id for m in g["members"])]
    if not groups:
        return None
    questions = {q["id"]: q for q in quiz["questions"]}
    per_question: dict[str, dict[str, int]] = {}
    ideas: dict[str, dict[str, int]] = {}
    waiting = asked = 0
    for m in (m for g in groups for m in g["members"] if m["gets"]):
        row, q = by_id.get(m["id"]), questions[m["gets"]]
        if row is None:
            continue
        asked += 1
        if row["again"] is None:
            waiting += 1
            continue
        now = row["again"].get(q["id"])
        entry = per_question.setdefault(q["id"], {"asked": 0, "right": 0})
        entry["asked"] += 1
        entry["right"] += now == _right(q)
        idea = {o["key"]: o["misconception_id"] for o in q["options"]}
        held = idea.get(row["answers"].get(q["id"]))
        if held:
            one = ideas.setdefault(held, {"asked": 0, "still": 0})
            one["asked"] += 1
            one["still"] += idea.get(now) == held
    return {
        "state": swap["state"], "groups": len(groups), "started_at": swap["started_at"], "asked": asked, "answered": asked - waiting,
        "right": sum(e["right"] for e in per_question.values()), "ideas": ideas,
        "both_ways": sum(1 for g in groups if all(m["gives"] and m["gets"] for m in g["members"])),
    }
