import time

import pytest

from app import db, jobs
from app.llm import LLMError


@jobs.handler("test.ok")
def _ok(lesson_id, n):
    return {"doubled": n * 2}


@jobs.handler("test.llm")
def _llm(lesson_id):
    raise LLMError("The model is tired.")


@jobs.handler("test.bug")
def _bug(lesson_id):
    raise KeyError("secret internals")


def wait(job):
    for _ in range(200):
        job = jobs.get(job["id"])
        if job["status"] in ("done", "failed") and not db.is_claimed(job["lesson_id"]):
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_result_is_stored(lesson):
    job = wait(jobs.submit("test.ok", lesson["id"], {"n": 4}))
    assert (job["status"], job["result"]) == ("done", {"doubled": 8})


def test_known_errors_are_shown_and_bugs_are_not(lesson):
    assert wait(jobs.submit("test.llm", lesson["id"]))["error"] == "The model is tired."
    job = wait(jobs.submit("test.bug", lesson["id"]))
    assert job["status"] == "failed" and "secret" not in job["error"]


def test_busy_lesson_refuses_a_second_job(lesson):
    db.claim(lesson["id"])
    with pytest.raises(jobs.Busy):
        jobs.submit("test.ok", lesson["id"], {"n": 1})


def test_queue_outage_fails_cleanly(lesson, monkeypatch):
    def down(*_):
        raise ConnectionError
    monkeypatch.setattr(jobs, "_dispatch", down)
    job = jobs.submit("test.ok", lesson["id"], {"n": 1}, before=lambda: db.set_step(lesson["id"], "draft", "pending"))
    assert job["status"] == "failed"
    assert not db.is_claimed(lesson["id"])
    assert db.get_lesson(lesson["id"])["steps"]["draft"]["status"] == "failed"


def test_finished_job_is_not_run_twice(lesson):
    job = wait(jobs.submit("test.ok", lesson["id"], {"n": 4}))
    jobs.run(job["id"])
    assert jobs.get(job["id"])["finished_at"] == job["finished_at"]
