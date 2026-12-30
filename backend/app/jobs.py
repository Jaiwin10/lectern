"""Background work. The database holds each job's state; threads or Celery run it.

Threads need no extra servers, which suits local use. Celery survives API
restarts and spreads work over several machines.
"""

from __future__ import annotations

import logging
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator

import sqlalchemy as sa

from . import db
from .config import settings
from .schema import jobs, lessons
from .scope import acting_for, mine, owner

log = logging.getLogger("lectern.jobs")

Handler = Callable[..., Any]
_handlers: dict[str, Handler] = {}
BEAT = 20  # seconds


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
        db.mark_interrupted()
    return get(job_id)  # type: ignore[return-value]


def _owner_of(conn: sa.Connection, lesson_id: str | None) -> str | None:
    """A job works for the lesson's teacher, even when Lectern itself restarts it."""
    if lesson_id is None:
        return owner()
    return conn.execute(sa.select(lessons.c.owner_id).where(lessons.c.id == lesson_id)).scalar()


def _dispatch(job_id: str, kind: str) -> None:
    if settings.job_backend == "celery":
        from .worker import run_job
        run_job.apply_async(args=[job_id], queue=_queue(kind), retry=False)
    else:
        threading.Thread(target=run, args=(job_id,), daemon=True).start()


def _queue(kind: str) -> str:
    """Whole lessons take minutes. Everything else gets its own queue, so nobody waits behind them."""
    return "lessons" if kind == "pipeline" else "quick"


def deliver_again() -> int:
    """Send jobs again that the queue has lost, for example when it was restarted.

    The database is the record of what is waiting. A job older than a minute with nothing in its queue may only be in a
    worker's hands already; sending that one twice does no harm, because a job starts once.
    """
    if settings.job_backend != "celery":
        return 0
    import redis
    queue = redis.Redis.from_url(settings.redis_url, socket_timeout=5)
    empty = {name for name in ("lessons", "quick") if not queue.llen(name)}
    with db.read() as conn:
        waiting = db.many(conn, sa.select(jobs.c.id, jobs.c.kind).where(
            jobs.c.status == "pending", jobs.c.created_at < time.time() - 60).order_by(jobs.c.created_at))
    lost = [j for j in waiting if _queue(j["kind"]) in empty]
    for j in lost:
        _dispatch(j["id"], j["kind"])
    return len(lost)


def run(job_id: str) -> None:
    from .llm import LLMError

    # A queue may deliver a job twice, even to two workers at once. The database lets only the first one start it.
    with db.write() as conn:
        first = conn.execute(jobs.update().where(jobs.c.id == job_id, jobs.c.status == "pending").values(
            status="running", started_at=time.time(), beat=time.time())).rowcount == 1
    job = get(job_id) if first else None
    if job is None:
        return
    try:
        with _alive(job_id), acting_for(job["owner_id"]):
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


@contextmanager
def _alive(job_id: str) -> Iterator[None]:
    """Say every few seconds that the job is still being worked on."""
    over = threading.Event()

    def beat() -> None:
        while not over.wait(BEAT):
            try:
                with db.write() as conn:
                    conn.execute(jobs.update().where(jobs.c.id == job_id).values(beat=time.time()))
            except Exception as exc:  # the next one may get through
                log.warning("heartbeat of job %s failed: %s", job_id, exc)

    threading.Thread(target=beat, name=f"beat-{job_id}", daemon=True).start()
    try:
        yield
    finally:
        over.set()


def _finish(job_id: str, status: str, *, error: str | None = None, result: Any = None) -> None:
    with db.write() as conn:
        conn.execute(jobs.update().where(jobs.c.id == job_id).values(
            status=status, error=db.clean(error), result=db.clean(result), finished_at=time.time(),
        ))


def cut_off(lesson_id: str) -> int:
    """How often this lesson's writing was interrupted in the last day."""
    c = jobs.c
    with db.read() as conn:
        return conn.execute(sa.select(sa.func.count()).where(
            c.lesson_id == lesson_id, c.kind == "pipeline", c.status == "failed", c.error.startswith("Interrupted"), c.finished_at > time.time() - 86_400,
        )).scalar_one()


def get(job_id: str) -> dict[str, Any] | None:
    with db.read() as conn:
        return db.one(conn, sa.select(jobs).where(jobs.c.id == job_id, mine(jobs)))
