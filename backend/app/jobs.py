"""Background work. The database holds each job's state; threads or Celery run it.

Threads need no extra servers, which suits local use. Celery survives API
restarts and spreads work over several machines.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

import sqlalchemy as sa

from . import db
from .config import settings
from .schema import jobs, lessons
from .scope import acting_for, mine, owner

log = logging.getLogger("lectern.jobs")

Handler = Callable[..., Any]
_handlers: dict[str, Handler] = {}


class JobError(RuntimeError):
    """A failure whose message is safe and useful to show the user."""


class Busy(RuntimeError):
    pass


def handler(kind: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        _handlers[kind] = fn
        return fn
    return register


def submit(kind: str, lesson_id: str | None, args: dict[str, Any] | None = None, before: Callable[[], None] | None = None) -> dict[str, Any]:
    """Claim the lesson, record the job and hand it to a worker. Raises Busy if the lesson is taken.

    `lesson_id` is None for work that isn't about one lesson; nothing is claimed then.
    """
    if kind not in _handlers:
        raise ValueError(f"Unknown job kind {kind}")
    if lesson_id and not db.claim(lesson_id):
        raise Busy("Another step is already running for this lesson.")
    job_id = db.new_id()
    try:
        if before:
            before()
        with db.write() as conn:
            conn.execute(jobs.insert().values(
                id=job_id, lesson_id=lesson_id, kind=kind, args=db.clean(args or {}), owner_id=_owner_of(conn, lesson_id), status="pending", created_at=time.time(),
            ))
    except Exception:
        if lesson_id:
            db.release(lesson_id)
        raise
    try:
        _dispatch(job_id, kind)
    except Exception:
        log.exception("could not queue job %s", job_id)
        _finish(job_id, "failed", error="The job queue could not be reached. Try again shortly.")
        if lesson_id:
            db.release(lesson_id)
        # Pipeline steps were already marked as queued. Nothing holds the lesson, so mark them failed.
        db.mark_interrupted(older_than=db.STALE_AFTER)
    return get(job_id)  # type: ignore[return-value]


def _owner_of(conn: sa.Connection, lesson_id: str | None) -> str | None:
    """A job works for the lesson's teacher, even when Lectern itself restarts it."""
    if lesson_id is None:
        return owner()
    return conn.execute(sa.select(lessons.c.owner_id).where(lessons.c.id == lesson_id)).scalar()


def _dispatch(job_id: str, kind: str) -> None:
    if settings.job_backend == "celery":
        from .worker import run_job
        # Whole lessons take minutes. Everything else gets its own queue, so nobody waits behind them.
        run_job.apply_async(args=[job_id], queue="lessons" if kind == "pipeline" else "quick", retry=False)
    else:
        threading.Thread(target=run, args=(job_id,), daemon=True).start()


def run(job_id: str) -> None:
    from .llm import LLMError

    job = get(job_id)
    # A queue may deliver a job twice. Finished jobs are left alone.
    if job is None or job["status"] in ("done", "failed"):
        return
    with db.write() as conn:
        conn.execute(jobs.update().where(jobs.c.id == job_id).values(status="running", started_at=time.time()))
    try:
        with acting_for(job["owner_id"]):
            result = _handlers[job["kind"]](job["lesson_id"], **job["args"])
    except (JobError, LLMError) as exc:
        _finish(job_id, "failed", error=str(exc))
    except Exception:
        log.exception("job %s (%s) failed", job_id, job["kind"])
        _finish(job_id, "failed", error="Something went wrong on our side. Try again.")
    else:
        _finish(job_id, "done", result=result)
    finally:
        if job["lesson_id"]:
            db.release(job["lesson_id"])


def _finish(job_id: str, status: str, *, error: str | None = None, result: Any = None) -> None:
    with db.write() as conn:
        conn.execute(jobs.update().where(jobs.c.id == job_id).values(
            status=status, error=db.clean(error), result=db.clean(result), finished_at=time.time(),
        ))


def get(job_id: str) -> dict[str, Any] | None:
    with db.read() as conn:
        return db.one(conn, sa.select(jobs).where(jobs.c.id == job_id, mine(jobs)))
