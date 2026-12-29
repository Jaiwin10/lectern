"""Lesson storage on SQLAlchemy: SQLite for local use, Postgres in production.

Every change to lesson text is also written to `versions`, so no edit, AI draft
or applied fix is ever lost.
"""

from __future__ import annotations

import re
import time
import uuid
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from .config import settings
from .scope import mine, owner
from .schema import jobs, lessons, versions

STEPS = ("plan", "research", "draft", "qc_facts", "qc_teaching")
MATERIAL = "material"  # a sixth step, only on lessons that also make slides, a worksheet and so on
STALE_AFTER = 45 * 60  # a claim older than this belongs to a worker that died
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_BACKEND = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- connections

@lru_cache(maxsize=1)
def engine() -> sa.Engine:
    url = settings.database_url
    if not url.startswith("sqlite"):
        return sa.create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=10)
    eng = sa.create_engine(url, connect_args={"timeout": 30, "check_same_thread": False})

    @sa.event.listens_for(eng, "connect")
    def _connect(raw: Any, _: Any) -> None:
        raw.isolation_level = None  # we send BEGIN ourselves, below
        raw.execute("PRAGMA foreign_keys=ON")
        raw.execute("PRAGMA journal_mode=WAL")

    @sa.event.listens_for(eng, "begin")
    def _begin(conn: sa.Connection) -> None:
        # Writers take the lock first, so read-modify-write is safe across threads.
        conn.exec_driver_sql("BEGIN IMMEDIATE" if conn.get_execution_options().get("writes") else "BEGIN")

    return eng


@contextmanager
def read() -> Iterator[sa.Connection]:
    with engine().connect() as conn:
        yield conn


@contextmanager
def write() -> Iterator[sa.Connection]:
    with engine().execution_options(writes=True).begin() as conn:
        yield conn


def clean(value: Any) -> Any:
    """Remove control characters, which models occasionally produce. Postgres and Word files reject them."""
    if isinstance(value, str):
        return _CONTROL.sub("", value)
    if isinstance(value, dict):
        return {clean(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def one(conn: sa.Connection, query: Any) -> dict[str, Any] | None:
    row = conn.execute(query).mappings().first()
    return dict(row) if row else None


def many(conn: sa.Connection, query: Any) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(query).mappings()]


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def init_db() -> None:
    config = Config(str(_BACKEND / "alembic.ini"))
    with write() as conn:
        if conn.dialect.name == "postgresql":
            # The API and workers may start together. Only one should migrate.
            conn.execute(sa.text("SELECT pg_advisory_xact_lock(727274)"))
        config.attributes["connection"] = conn
        command.upgrade(config, "head")


def ping() -> None:
    with read() as conn:
        conn.execute(sa.text("SELECT 1"))


# ---------------------------------------------------------------- lessons

def _empty_steps(material: bool = False) -> dict[str, dict[str, Any]]:
    names = (*STEPS, MATERIAL) if material else STEPS
    return {s: {"status": "idle", "error": None, "started_at": None, "finished_at": None} for s in names}


def create_lesson(title: str, objective: str, audience: str, **settings_: Any) -> dict[str, Any]:
    """`settings_` may hold level, minutes, language, country, document_ids and also."""
    now = time.time()
    lesson_id = new_id()
    with write() as conn:
        conn.execute(lessons.insert().values(
            id=lesson_id, title=clean(title), objective=clean(objective), audience=clean(audience),
            content="", steps=_empty_steps(bool(settings_.get("also"))), owner_id=owner(), created_at=now, updated_at=now, **clean(settings_),
        ))
    return get_lesson(lesson_id)  # type: ignore[return-value]


def get_lesson(lesson_id: str) -> dict[str, Any] | None:
    with read() as conn:
        return one(conn, sa.select(lessons).where(lessons.c.id == lesson_id, mine(lessons)))


def list_lessons() -> list[dict[str, Any]]:
    c = lessons.c
    with read() as conn:
        return many(conn, sa.select(c.id, c.title, c.objective, c.steps, c.created_at, c.updated_at).where(mine(lessons)).order_by(c.updated_at.desc()))


def update_lesson(lesson_id: str, **fields: Any) -> None:
    if not fields:
        return
    with write() as conn:
        conn.execute(lessons.update().where(lessons.c.id == lesson_id, mine(lessons)).values(**clean(fields), updated_at=time.time()))


def set_step(lesson_id: str, step: str, status: str, error: str | None = None, retry_at: float | None = None) -> None:
    """Read-modify-write of one step inside a single transaction."""
    now = time.time()
    with write() as conn:
        steps = conn.execute(sa.select(lessons.c.steps).where(lessons.c.id == lesson_id).with_for_update()).scalar()
        if steps is None:
            return
        entry = steps.setdefault(step, {})
        entry["status"] = status
        entry["error"] = clean(error)
        entry["retry_at"] = retry_at  # set when Lectern will try again by itself
        values: dict[str, Any] = {"steps": steps, "updated_at": now}
        if status == "running":
            entry["started_at"] = now
            entry["finished_at"] = None
            values["busy_since"] = now  # still alive, so not stale
        elif status in ("done", "failed", "blocked"):
            entry["finished_at"] = now
        conn.execute(lessons.update().where(lessons.c.id == lesson_id).values(**values))


def delete_lesson(lesson_id: str) -> None:
    with write() as conn:
        conn.execute(lessons.delete().where(lessons.c.id == lesson_id, mine(lessons)))


# ---------------------------------------------------------------- one job at a time per lesson

def claim(lesson_id: str) -> bool:
    """Reserve the lesson for a job. Works across processes because the database decides."""
    now = time.time()
    c = lessons.c
    with write() as conn:
        done = conn.execute(
            lessons.update()
            .where(c.id == lesson_id, sa.or_(c.busy_since.is_(None), c.busy_since < now - STALE_AFTER))
            .values(busy_since=now)
        )
        return done.rowcount == 1


def release(lesson_id: str) -> None:
    with write() as conn:
        conn.execute(lessons.update().where(lessons.c.id == lesson_id).values(busy_since=None))


def is_claimed(lesson_id: str) -> bool:
    with read() as conn:
        since = conn.execute(sa.select(lessons.c.busy_since).where(lessons.c.id == lesson_id)).scalar()
    return since is not None and since >= time.time() - STALE_AFTER


def mark_interrupted(older_than: float = 0) -> None:
    """Turn work that was cut off into retryable failures.

    With background threads a restart kills everything, so `older_than` is 0. With
    Celery, workers outlive the API, so only claims past STALE_AFTER are cleared.
    """
    now = time.time()
    message = "Interrupted because the server stopped. Retry this step."
    c = lessons.c
    with write() as conn:
        dead = sa.or_(c.busy_since.is_(None), c.busy_since <= now - older_than)
        for row in many(conn, sa.select(c.id, c.steps).where(dead).with_for_update()):
            changed = False
            for entry in row["steps"].values():
                if entry.get("status") in ("running", "pending"):
                    entry.update(status="failed", error=message)
                    changed = True
            values: dict[str, Any] = {"busy_since": None}
            if changed:
                values["steps"] = row["steps"]
            conn.execute(lessons.update().where(c.id == row["id"]).values(**values))
            conn.execute(  # work on this lesson
                jobs.update()
                .where(jobs.c.lesson_id == row["id"], jobs.c.status.in_(("pending", "running")))
                .values(status="failed", error="Interrupted because the server stopped. Try again.", finished_at=now)
            )
        conn.execute(  # work that belongs to no lesson
            jobs.update()
            .where(jobs.c.lesson_id.is_(None), jobs.c.status.in_(("pending", "running")), jobs.c.created_at <= now - older_than)
            .values(status="failed", error="Interrupted because the server stopped. Try again.", finished_at=now)
        )


# ---------------------------------------------------------------- versions

def save_content(lesson_id: str, content: str, note: str, author: str) -> int:
    """Store new lesson text and a matching version row in one transaction."""
    now = time.time()
    content = clean(content)
    with write() as conn:
        conn.execute(lessons.update().where(lessons.c.id == lesson_id).values(content=content, updated_at=now))
        done = conn.execute(versions.insert().values(
            lesson_id=lesson_id, content=content, note=clean(note), author=author, created_at=now,
        ))
        return int(done.inserted_primary_key[0])


def list_versions(lesson_id: str) -> list[dict[str, Any]]:
    c = versions.c
    with read() as conn:
        return many(conn, sa.select(
            c.id, c.note, c.author, c.created_at, sa.func.length(c.content).label("size")
        ).where(c.lesson_id == lesson_id).order_by(c.id.desc()))


def get_version(lesson_id: str, version_id: int) -> dict[str, Any] | None:
    with read() as conn:
        return one(conn, sa.select(versions).where(versions.c.lesson_id == lesson_id, versions.c.id == version_id))


def count_versions(lesson_id: str) -> int:
    with read() as conn:
        return int(conn.execute(sa.select(sa.func.count()).where(versions.c.lesson_id == lesson_id)).scalar() or 0)


def latest_version_id(lesson_id: str) -> int | None:
    with read() as conn:
        return conn.execute(sa.select(sa.func.max(versions.c.id)).where(versions.c.lesson_id == lesson_id)).scalar()
