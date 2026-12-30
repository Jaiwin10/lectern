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


def active(lesson, **fields):
    """A pipeline job a worker took on, with the research step running."""
    db.claim(lesson["id"])
    db.set_step(lesson["id"], "plan", "done")
    db.set_step(lesson["id"], "research", "running")
    db.set_step(lesson["id"], "draft", "pending")
    job_id, now = db.new_id(), time.time()
    with db.write() as conn:
        conn.execute(jobs.jobs.insert().values(**{
            "id": job_id, "lesson_id": lesson["id"], "kind": "pipeline", "args": {"steps": ["plan", "research", "draft"]}, "status": "running",
            "created_at": now - 900, "started_at": now - 900, "beat": now, **fields}))
    return job_id


def test_a_dead_workers_lesson_goes_on_where_it_stopped(lesson, monkeypatch):
    from app import pipeline
    ran = []
    for step in ("plan", "research", "draft"):
        monkeypatch.setattr(pipeline, f"_{step}", lambda l, step=step: ran.append(step))
    monkeypatch.setattr(pipeline, "_prerequisite_problem", lambda l, s: None)
    job_id = active(lesson)
    assert db.mark_interrupted() == [] and jobs.get(job_id)["status"] == "running"  # it gave a sign of life just now
    with db.write() as conn:
        conn.execute(jobs.jobs.update().where(jobs.jobs.c.id == job_id).values(beat=time.time() - db.QUIET - 1))
    dead = db.mark_interrupted()
    assert dead == [lesson["id"]] and not db.is_claimed(lesson["id"]) and "Interrupted" in jobs.get(job_id)["error"]
    assert pipeline.carry_on(dead) == 1
    for _ in range(200):
        if not db.is_claimed(lesson["id"]):
            break
        time.sleep(0.01)
    assert ran == ["research", "draft"]
    jobs.run(job_id)  # the queue delivers the old one again
    assert ran == ["research", "draft"]


def test_a_lesson_that_keeps_being_cut_off_waits_for_the_teacher(lesson, monkeypatch):
    from app import pipeline
    monkeypatch.setattr(pipeline, "start", lambda *a: True)
    for n in range(4):
        active(lesson, beat=1.0)
        assert pipeline.carry_on(db.mark_interrupted()) == (n < 3)


def test_a_job_waiting_in_a_long_queue_is_not_dead(lesson):
    job_id = active(lesson, status="pending", created_at=time.time() - 3600, started_at=None, beat=None)
    assert db.mark_interrupted() == [] and jobs.get(job_id)["status"] == "pending"
    db.mark_interrupted(everything=True)


def test_a_running_job_gives_signs_of_life(lesson, monkeypatch):
    monkeypatch.setattr(jobs, "BEAT", 0.02)
    monkeypatch.setitem(jobs._handlers, "test.slow", lambda lesson_id: time.sleep(0.3))
    job = wait(jobs.submit("test.slow", lesson["id"]))
    assert job["beat"] > job["started_at"] + 0.05


def test_two_workers_never_run_the_same_job(lesson, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    ran = []
    monkeypatch.setitem(jobs._handlers, "test.once", lambda lesson_id: (ran.append(1), time.sleep(0.05)))
    monkeypatch.setattr(jobs, "_dispatch", lambda *_: None)
    job = jobs.submit("test.once", lesson["id"])
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(jobs.run, [job["id"]] * 8))
    assert ran == [1] and jobs.get(job["id"])["status"] == "done"


def test_jobs_the_queue_lost_are_sent_again(lesson, monkeypatch):
    import redis
    from app import config

    waiting = {"lessons": 0, "quick": 3}
    monkeypatch.setattr(redis.Redis, "from_url", lambda *a, **k: type("Queue", (), {"llen": lambda self, name: waiting[name]})())
    monkeypatch.setattr(jobs, "settings", config.Settings(**{**config.settings.__dict__, "job_backend": "celery"}))
    with db.write() as conn:
        conn.execute(jobs.jobs.update().where(jobs.jobs.c.status == "pending").values(status="failed"))
    lost = active(lesson, status="pending", beat=None)
    sent = []
    monkeypatch.setattr(jobs, "_dispatch", lambda job_id, kind: sent.append(job_id))
    assert jobs.deliver_again() == 1 and sent == [lost]
    waiting["lessons"] = 2  # there is a real queue, so it is only waiting its turn
    assert jobs.deliver_again() == 0
    waiting["lessons"] = 0
    with db.write() as conn:
        conn.execute(jobs.jobs.update().where(jobs.jobs.c.id == lost).values(created_at=time.time()))
    assert jobs.deliver_again() == 0  # sent a moment ago
    db.mark_interrupted(everything=True)
