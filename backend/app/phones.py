"""Quizzes answered on phones.

Two sides, kept apart on purpose. `teacher` routes open and close a quiz and belong to the main
app. `join` routes are the only thing a student's phone can reach: they run in a separate server
(student.py), because students have no account and the main app can show answer keys and delete lessons.

No names are taken. Each browser makes up a random token, and only a hash of it is stored, so one
phone can answer a quiz once.
"""

from __future__ import annotations

import hashlib
import secrets
import socket
import time
from typing import Annotated, Any, Literal

import sqlalchemy as sa
from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field
from reportlab.graphics.barcode.qr import QrCodeWidget

from . import classes, db, loop_db, quiz, swap
from .config import settings
from .schema import lessons, links, quizzes, responses

LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I/L, which are misread from a board
CODE_LENGTH = 6
OPEN_FOR = 24 * 3600  # a quiz left open by accident closes itself
MOST = 1000           # answers per quiz

Key = Literal["A", "B", "C", "D"]
Token = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


# ---------------------------------------------------------------- storage

def is_open(link: dict[str, Any] | None) -> bool:
    return bool(link) and link["closed_at"] is None and time.time() - link["opened_at"] < OPEN_FOR


def get_link(quiz_id: str) -> dict[str, Any] | None:
    with db.read() as conn:
        return db.one(conn, sa.select(links).where(links.c.quiz_id == quiz_id))


def any_open() -> bool:
    with db.read() as conn:
        c = links.c
        return conn.execute(sa.select(c.quiz_id).where(c.closed_at.is_(None), c.opened_at > time.time() - OPEN_FOR).limit(1)).first() is not None


def open_link(quiz_id: str, class_id: str | None = None) -> None:
    now = time.time()
    swap.to_state(quiz_id, "done", "talk", "again")
    with db.write() as conn:
        conn.execute(sa.select(quizzes.c.id).where(quizzes.c.id == quiz_id).with_for_update())
        if conn.execute(links.update().where(links.c.quiz_id == quiz_id).values(opened_at=now, closed_at=None, class_id=class_id)).rowcount:
            return
        while True:
            code = "".join(secrets.choice(LETTERS) for _ in range(CODE_LENGTH))
            if not conn.execute(sa.select(links.c.code).where(links.c.code == code)).first():
                break
        conn.execute(links.insert().values(quiz_id=quiz_id, code=code, show_answers=False, opened_at=now, closed_at=None, class_id=class_id))


def change_link(quiz_id: str, **fields: Any) -> bool:
    with db.write() as conn:
        return conn.execute(links.update().where(links.c.quiz_id == quiz_id).values(**fields)).rowcount == 1


def _seat(quiz_id: str, token: str) -> str:
    """What is stored for a phone. It can't be turned back into the token or matched across quizzes."""
    return "phone-" + hashlib.sha256(f"{quiz_id}:{token}".encode()).hexdigest()[:24]


def _mine(conn: sa.Connection, quiz_id: str, token: str) -> dict[str, Any] | None:
    c = responses.c
    return db.one(conn, sa.select(responses).where(c.quiz_id == quiz_id, c.sheet_no == _seat(quiz_id, token)))


def count(quiz_id: str) -> int:
    c = responses.c
    with db.read() as conn:
        return conn.execute(sa.select(sa.func.count()).where(c.quiz_id == quiz_id, c.source == "phone")).scalar_one()


# ---------------------------------------------------------------- where phones connect

def address() -> str | None:
    """The address students type. None when this computer isn't on a network."""
    if settings.student_url:
        return settings.student_url
    if not settings.student_port:
        return None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # picks the outgoing network; nothing is sent
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith(("127.", "0.")) else f"http://{ip}:{settings.student_port}"


def qr_rows(text: str) -> list[str]:
    """A QR code as rows of 0 and 1, so the page can draw it in its own style."""
    code = QrCodeWidget(text, barLevel="M").qr
    code.make()
    return ["".join("1" if cell else "0" for cell in row) for row in code.modules]


# ---------------------------------------------------------------- the teacher's side

teacher = APIRouter(prefix="/api")


class LinkSettings(BaseModel):
    show_answers: bool


def _quiz(quiz_id: str) -> dict[str, Any]:
    found = loop_db.get_quiz(quiz_id)
    if found is None:
        raise HTTPException(404, "Quiz not found.")
    return found


def _swapped(quiz_id: str) -> dict[str, Any] | None:
    found = swap.get(quiz_id)
    link = get_link(quiz_id)
    rows = [r for r in loop_db.list_responses(quiz_id) if link and r["class_id"] == link["class_id"]]
    return swap.outcome(_quiz(quiz_id), found, rows) if found else None


def _status(quiz_id: str) -> dict[str, Any]:
    link = get_link(quiz_id)
    base = address() if link else None
    url = f"{base}/{link['code']}" if base and link else None
    return {
        "open": is_open(link), "used": bool(link), "code": link["code"] if link else None,
        "address": base, "url": url, "qr": qr_rows(url) if url else None,
        "class_id": link["class_id"] if link else None,
        "show_answers": bool(link and link["show_answers"]), "answered": count(quiz_id),
        "swap": _swapped(quiz_id),
    }


@teacher.get("/quizzes/{quiz_id}/phones")
def read_phones(quiz_id: str) -> dict[str, Any]:
    _quiz(quiz_id)
    return _status(quiz_id)


@teacher.post("/quizzes/{quiz_id}/phones")
def open_phones(quiz_id: str, class_id: str | None = None) -> dict[str, Any]:
    """Let phones in, for one class if given. Like printing, this locks the quiz."""
    from . import student

    found = _quiz(quiz_id)
    if class_id == classes.NO_CLASS:
        class_id = None
    if class_id and classes.get(class_id) is None:
        raise HTTPException(404, "Class not found.")
    if address() is None:
        if not settings.student_port:
            raise HTTPException(409, "Set STUDENT_URL in .env to the address students can open, then restart Lectern.")
        raise HTTPException(409, "This computer isn't on a network, so phones can't reach it. Connect to the same Wi-Fi as your students, then try again.")
    try:
        student.start()
    except OSError as exc:
        raise HTTPException(409, f"Port {settings.student_port} is in use by another program. Set STUDENT_PORT to a free one in .env and restart Lectern.") from exc
    quiz.freeze(found)
    open_link(quiz_id, class_id)
    return _status(quiz_id)


@teacher.put("/quizzes/{quiz_id}/phones")
def change_phones(quiz_id: str, body: LinkSettings) -> dict[str, Any]:
    _quiz(quiz_id)
    if not change_link(quiz_id, show_answers=body.show_answers):
        raise HTTPException(409, "Open the quiz for phones first.")
    return _status(quiz_id)


@teacher.post("/quizzes/{quiz_id}/phones/close")
def close_phones(quiz_id: str) -> dict[str, Any]:
    _quiz(quiz_id)
    if not change_link(quiz_id, closed_at=time.time()):
        raise HTTPException(409, "This quiz isn't open for phones.")
    return _status(quiz_id)


@teacher.post("/quizzes/{quiz_id}/swap")
def start_swap(quiz_id: str) -> dict[str, Any]:
    """Stop taking answers and match students who can explain something to each other."""
    found = _quiz(quiz_id)
    with db.write() as conn:
        conn.execute(sa.select(quizzes.c.id).where(quizzes.c.id == quiz_id).with_for_update())
        link = db.one(conn, sa.select(links).where(links.c.quiz_id == quiz_id))
        if not is_open(link):
            raise HTTPException(409, "Start this while the quiz is open, before students see the right answers.")
        if link["show_answers"]:
            raise HTTPException(409, "Students have already seen the right answers, so there's nothing left to explain.")
        if not swap.begin(conn, found, link["class_id"]):
            raise HTTPException(409, "At least two phones need to answer first.")
        conn.execute(links.update().where(links.c.quiz_id == quiz_id).values(closed_at=time.time()))
    return _status(quiz_id)


@teacher.post("/quizzes/{quiz_id}/swap/{step}")
def move_swap(quiz_id: str, step: Literal["again", "done"]) -> dict[str, Any]:
    """again: each phone asks once more about the question it had explained. done: show the right answers."""
    _quiz(quiz_id)
    if not swap.to_state(quiz_id, step, *(("talk",) if step == "again" else ("talk", "again"))):
        raise HTTPException(409, "That step is already over.")
    return _status(quiz_id)


# ---------------------------------------------------------------- the student's side

join = APIRouter(prefix="/api/join")


class Answers(BaseModel):
    answers: dict[Annotated[str, Field(max_length=20)], Key | None] = Field(max_length=20)


def _find(code: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    code = code.strip().upper()
    with db.read() as conn:
        link = db.one(conn, sa.select(links).where(links.c.code == code)) if len(code) == CODE_LENGTH else None
    paper = _paper(link["quiz_id"]) if link else None
    if not (link and paper):
        raise HTTPException(404, "No quiz has this code.")
    return link, *paper


KEEP = 30  # seconds
_papers: dict[str, tuple[float, tuple[dict[str, Any], dict[str, Any]]]] = {}


def _paper(quiz_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The quiz, and the lesson's title and language. A whole class asks every few seconds and a used quiz can't
    change, so it is read from the database twice a minute, not for every phone."""
    now = time.monotonic()
    kept = _papers.get(quiz_id)
    if kept and kept[0] > now:
        return kept[1]
    with db.read() as conn:
        found = db.one(conn, sa.select(quizzes).where(quizzes.c.id == quiz_id))
        lesson = db.one(conn, sa.select(lessons.c.id, lessons.c.title, lessons.c.language).where(lessons.c.id == found["lesson_id"])) if found else None
    if not (found and lesson):
        return None
    if found["frozen_at"]:
        for old in [k for k, (until, _) in list(_papers.items()) if until <= now]:
            _papers.pop(old, None)
        _papers[quiz_id] = (now + KEEP, (found, lesson))
    return found, lesson


def _view(link: dict[str, Any], found: dict[str, Any], lesson: dict[str, Any], mine: dict[str, Any] | None) -> dict[str, Any]:
    """Everything a phone is told. The answers are only here once they may be seen."""
    opened = is_open(link)
    swapping = swap.get(found["id"]) if mine else None
    task = swap.for_phone(found, swapping, mine) if swap.active(swapping) else None
    out: dict[str, Any] = {
        "title": lesson["title"], "language": lesson["language"], "open": opened, "sent": mine is not None,
        "questions": [], "answers": mine["answers"] if mine else None, "key": None,
        "swap": task,
    }
    if opened or mine:
        out["questions"] = [
            {"id": q["id"], "text": q["text"], "options": [{"key": o["key"], "text": o["text"]} for o in q["options"]]}
            for q in found["questions"]
        ]
    if mine and not task and (link["show_answers"] or not opened):
        out["key"] = {
            q["id"]: {"right": next((o["key"] for o in q["options"] if o["correct"]), None), "why": q["explanation"]}
            for q in found["questions"]
        }
    return out


@join.get("/{code}")
def look(code: str, response: Response, x_lectern_phone: Annotated[Token | None, Header()] = None) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    link, found, lesson = _find(code)
    with db.read() as conn:
        mine = _mine(conn, found["id"], x_lectern_phone) if x_lectern_phone else None
    return _view(link, found, lesson, mine)


@join.post("/{code}")
def send(code: str, body: Answers, response: Response, x_lectern_phone: Annotated[Token, Header()]) -> dict[str, Any]:
    """Store one phone's answers. Sending again changes nothing, so a phone may safely retry."""
    response.headers["Cache-Control"] = "no-store"
    _, found, lesson = _find(code)
    ids = [q["id"] for q in found["questions"]]
    if not set(body.answers) <= set(ids):
        raise HTTPException(422, "These answers belong to a different quiz.")
    if not any(body.answers.values()):
        raise HTTPException(422, "Answer at least one question first.")
    with db.write() as conn:
        # Locking the quiz row makes sends take turns, and closing the quiz is final.
        conn.execute(sa.select(quizzes.c.id).where(quizzes.c.id == found["id"]).with_for_update())
        link = db.one(conn, sa.select(links).where(links.c.quiz_id == found["id"]))
        mine = _mine(conn, found["id"], x_lectern_phone)
        if mine is None:
            if not is_open(link):
                raise HTTPException(409, "This quiz has closed.")
            c = responses.c
            if conn.execute(sa.select(sa.func.count()).where(c.quiz_id == found["id"], c.source == "phone")).scalar_one() >= MOST:
                raise HTTPException(409, "This quiz has closed.")
            mine = {
                "id": db.new_id(), "quiz_id": found["id"], "sheet_no": _seat(found["id"], x_lectern_phone), "source": "phone",
                "status": "counted", "answers": {i: body.answers.get(i) for i in ids}, "review": {}, "created_at": time.time(), "again": None,
                "class_id": link["class_id"],
            }
            conn.execute(responses.insert().values(**mine))
    return _view(link, found, lesson, mine)  # type: ignore[arg-type]


class Again(BaseModel):
    answer: Key | None


@join.post("/{code}/again")
def answer_again(code: str, body: Again, response: Response, x_lectern_phone: Annotated[Token, Header()]) -> dict[str, Any]:
    """One more try at the question a partner explained. The first try counts."""
    response.headers["Cache-Control"] = "no-store"
    link, found, lesson = _find(code)
    with db.write() as conn:
        conn.execute(sa.select(quizzes.c.id).where(quizzes.c.id == found["id"]).with_for_update())
        mine = _mine(conn, found["id"], x_lectern_phone)
        now = swap.get(found["id"], conn)
        task = swap.for_phone(found, now, mine) if mine and swap.active(now) else None
        if not task or task["state"] != "again" or not task["gets"]:
            raise HTTPException(409, "This question isn't open.")
        if mine["again"] is None:
            mine["again"] = {task["gets"]: body.answer}
            conn.execute(responses.update().where(responses.c.id == mine["id"]).values(again=mine["again"]))
    return _view(link, found, lesson, mine)
