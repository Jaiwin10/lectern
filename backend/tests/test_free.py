"""Living inside free allowances: stand-in models, waiting, resuming and remembering."""

import json
import time

import httpx
import pytest

from app import answers, config, db, llm, pipeline


def reply(status, seconds=None, daily=True):
    quota = "GenerateRequestsPerDayPerProjectPerModel-FreeTier" if daily else "GenerateRequestsPerMinute-FreeTier"
    details = [{"violations": [{"quotaId": quota}]}] + ([{"retryDelay": f"{seconds}s"}] if seconds is not None else [])
    return httpx.Response(status, json={"error": {"message": "quota", "details": details}}, request=httpx.Request("POST", "http://x"))


@pytest.fixture
def models(monkeypatch):
    """Three writers. `state[name]` is an answer, or an exception to raise."""
    state, asked = {"best": "from best", "middle": "from middle", "small": "from small"}, []

    def caller(system, prompt, model, *a):
        asked.append(model)
        out = state[model]
        if isinstance(out, Exception):
            raise out
        return out
    fake = {**config.settings.__dict__, "llm_model": "best", "llm_chain": ("best", "middle", "small"), "qc_model": "checker", "qc_chain": ("checker",)}
    monkeypatch.setattr(llm, "settings", config.Settings(**fake))
    monkeypatch.setitem(llm._CALLERS, "ollama", caller)
    monkeypatch.setattr(llm, "_resting", {})
    monkeypatch.setattr(llm, "_busy", {})
    monkeypatch.setattr(llm, "_look_again", {})
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    return state, asked


def test_the_wait_asked_for_decides_not_the_name_of_the_limit(monkeypatch):
    def post(r):
        monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: r)
        return llm._post("http://x", {}, {}, 1)
    with pytest.raises(llm._DailyLimit) as day:
        post(reply(429, 63322))
    assert day.value.seconds == 63322
    with pytest.raises(llm._Retryable) as short:  # names a daily limit, but only asks for a pause
        post(reply(429, 41))
    assert short.value.retry_after == 42
    with pytest.raises(llm._DailyLimit):
        post(reply(429))
    with pytest.raises(llm._Retryable):
        post(reply(429, daily=False))


def test_the_next_model_takes_over_and_the_first_is_left_alone(models):
    state, asked = models
    state["best"] = llm._DailyLimit(9000)
    assert llm.complete("s", "p") == "from middle" and llm.complete("s", "p") == "from middle"
    assert asked == ["best", "middle", "middle"]  # not asked again while it rests
    assert llm.name_for("best").endswith("/middle")
    llm._resting["best"] = time.time() - 1
    state["best"] = "back"
    assert llm.complete("s", "p") == "back"


def test_a_busy_model_is_not_waited_for_long_when_others_can_answer(models):
    state, asked = models
    state["best"] = llm._Retryable("busy")
    assert llm.complete("s", "p") == "from middle" and asked.count("best") == 2
    assert llm.complete("s", "p") == "from middle" and asked.count("best") == 2  # overloaded a moment ago
    llm._busy["best"] = time.time() - 1
    state["best"] = "back"
    assert llm.complete("s", "p") == "back"


def test_a_model_said_to_be_used_up_is_asked_again_after_a_while(models):
    state, asked = models
    state["best"] = llm._DailyLimit(82_800)
    llm.complete("s", "p"), llm.complete("s", "p")
    assert asked == ["best", "middle", "middle"]
    llm._look_again["best"] = time.time() - 1  # half an hour later
    state["best"] = "back early"
    assert llm.complete("s", "p") == llm.complete("s", "p") == "back early" and "best" not in llm._resting


def test_a_waiting_teacher_gets_the_best_model_then_a_light_one(models, monkeypatch):
    state, asked = models
    state["tiny-lite"] = "from tiny"
    fake = {**llm.settings.__dict__, "llm_chain": ("best", "middle", "small", "tiny-lite")}
    monkeypatch.setattr(llm, "settings", config.Settings(**fake))
    patience = []
    real = llm._ask
    monkeypatch.setattr(llm, "_ask", lambda *a, **k: (patience.append(llm._patience.get()), real(*a, **k))[1])
    assert llm.complete("s", "p", quick=True) == "from best"
    state["best"] = llm._Retryable("the request timed out", stalled=True)
    assert llm.complete("s", "p", quick=True) == "from tiny" and asked == ["best", "best", "tiny-lite"]
    assert llm.complete("s", "p", quick=True) == "from middle"  # the best one was silent a moment ago
    assert patience == [60, 60, None, 60] and llm.complete("s", "p") == "from middle" and patience[-1] is None


def test_a_silent_model_is_asked_once_when_others_can_answer(models):
    state, asked = models
    state["best"] = llm._Retryable("the request timed out", stalled=True)
    assert llm.complete("s", "p") == "from middle" and asked == ["best", "middle"]


def test_an_overloaded_model_is_asked_again_when_it_is_the_only_one_left(models):
    state, asked = models
    state.update(best=llm._Retryable("busy"), middle=llm._DailyLimit(9000), small=llm._DailyLimit(9000))
    with pytest.raises(llm.LLMError, match="overloaded"):
        llm.complete("s", "p")
    state["best"] = "back"
    assert llm.complete("s", "p") == "back"


def test_when_everything_is_used_up_it_says_when(models):
    state, _ = models
    state.update(best=llm._DailyLimit(40000), middle=llm._DailyLimit(7100), small=llm._DailyLimit(50000))
    with pytest.raises(llm.AllowanceUsed, match="resets in about 2 hours") as used:
        llm.complete("s", "p")
    assert abs(used.value.resets_at - time.time() - 7100) < 5


def test_a_named_model_is_never_swapped(models, monkeypatch):
    state, asked = models
    state.update(best=llm._DailyLimit(9000), other="from other")
    assert llm.complete("s", "p", model="other") == "from other"
    monkeypatch.setattr(llm, "PURE", True)  # the benchmark
    with pytest.raises(llm.AllowanceUsed):
        llm.complete("s", "p", model="best")
    assert "middle" not in asked


def test_the_same_question_is_only_asked_once(models):
    state, asked = models
    state["best"] = json.dumps({"claims": [1]})
    word = db.new_id()
    for _ in range(3):
        assert llm.complete_json("s", word, remember=True) == {"claims": [1]}
    assert len(asked) == 1
    llm.complete_json("s", word)  # not asked to remember
    llm.complete_json("s", word + "!", remember=True)
    assert len(asked) == 3
    assert answers.get("nothing") is None


def test_waiting_lessons_continue_by_themselves(lesson, monkeypatch):
    lid, runs = lesson["id"], []

    def step(l):
        runs.append("plan")
        if len(runs) == 1:
            raise llm.AllowanceUsed(time.time() + 3600)
    monkeypatch.setattr(pipeline, "_plan", step)
    for name in ("_research", "_draft", "_qc_facts", "_qc_teaching"):
        monkeypatch.setattr(pipeline, name, lambda l: None)
    monkeypatch.setattr(pipeline, "_prerequisite_problem", lambda l, s: "Waiting." if s != "plan" and l["steps"]["plan"]["status"] != "done" else None)

    def settle():
        for _ in range(300):
            if not db.is_claimed(lid):
                return db.get_lesson(lid)["steps"]
            time.sleep(0.01)
    # time.sleep is real here: this test doesn't use `models`
    pipeline.start(lid, list(db.STEPS))
    steps = settle()
    assert steps["plan"]["status"] == "failed" and "continue this lesson by itself" in steps["plan"]["error"] and steps["draft"]["status"] == "blocked"
    pipeline.resume_waiting()
    assert settle()["plan"]["status"] == "failed" and runs == ["plan"]  # too early
    pipeline.resume_waiting(time.time() + 3700)
    assert {s["status"] for s in settle().values()} == {"done"}
    assert settle()["plan"]["retry_at"] is None and pipeline.resume_waiting(time.time() + 9e9) == 0


def test_several_models_can_be_named(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "a, b,a ,")
    monkeypatch.setenv("QC_MODEL", "")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    s = config.load_settings()
    assert s.llm_chain == ("a", "b") and s.llm_model == "a" and s.qc_chain == ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite")
