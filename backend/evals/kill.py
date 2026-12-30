"""Does a lesson survive the death of its worker? Used on the running production setup, in two parts:

    python -m evals.kill start      queue a lesson and wait until a worker has it
    (kill and restart the worker)
    python -m evals.kill wait       check that the lesson is taken up again without anyone pressing anything

And does it survive the loss of the whole queue?

    (stop the worker)
    python -m evals.kill queue      queue a lesson that nobody takes
    (wipe Redis and start the worker)
    python -m evals.kill found      check that it is found again

No AI is needed. Point OLLAMA_URL at an address that refuses, so the first step keeps trying for a few minutes.
"""

from __future__ import annotations

import sys
import time

import sqlalchemy as sa

from app import db, jobs, pipeline  # noqa: F401  (pipeline registers its jobs)
from app.schema import jobs as table

TITLE = "Killed worker test"


def newest() -> tuple[str, list[dict]]:
    lesson = next(x["id"] for x in db.list_lessons() if x["title"] == TITLE)
    with db.read() as conn:
        return lesson, db.many(conn, sa.select(table).where(table.c.lesson_id == lesson).order_by(table.c.created_at))


def until(done, seconds: int, what: str) -> None:
    began = time.time()
    while time.time() - began < seconds:
        if done():
            print(f"{what} after {time.time() - began:.0f} seconds", flush=True)
            return
        time.sleep(1)
    sys.exit(f"NOT {what} within {seconds} seconds: {[(j['status'], j['error']) for j in newest()[1]]}")


def submit() -> None:
    lesson = db.create_lesson(TITLE, "Explain what happens when a worker dies.", "")
    jobs.submit("pipeline", lesson["id"], {"steps": ["plan"]})


if __name__ == "__main__":
    part = sys.argv[1]
    if part in ("start", "queue"):
        submit()
    if part == "start":
        until(lambda: newest()[1][-1]["status"] == "running", 60, "started")
    elif part == "wait":
        until(lambda: len(newest()[1]) > 1 and newest()[1][-1]["status"] != "pending", 330, "taken up again")
    elif part == "found":
        until(lambda: newest()[1][-1]["status"] != "pending", 200, "found and started")
