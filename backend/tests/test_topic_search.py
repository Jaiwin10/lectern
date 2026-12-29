"""One typed topic is enough: Lectern picks the aim, writes the lesson and makes the rest."""
import time

import pytest

from app import db, derived, jobs, llm, pipeline, plan_prompts, planner
from .test_planner import RAW
from .test_writing import client, settled  # noqa: F401

AIM = {"objective": "Explicar cómo la luz se convierte en glucosa.", "title": "Fotosíntesis", "audience": "clase 7"}


def plan_with(monkeypatch, *answers):
    asked = []

    def answer(system, prompt, **_):
        asked.append(prompt)
        return {**RAW, **answers[min(len(asked), len(answers)) - 1]}
    monkeypatch.setattr(llm, "complete_json", answer)
    return asked


def topic(text="fotosintesis para clase 7", audience=""):
    return db.create_lesson(text, "", audience, level="lower_secondary", minutes=50, language="es")


def test_the_plan_chooses_the_aim_of_a_bare_topic(monkeypatch):
    asked = plan_with(monkeypatch, AIM)
    assert planner.make(topic())["aim"] == AIM
    assert plan_prompts.CHOOSE_AIM in asked[0] and '"objective": one sentence in Spanish saying' in asked[0]
    assert planner.make(topic("fotosintesis"))["aim"]["audience"] == ""  # nobody typed a class
    assert planner.make(topic(audience="Adults"))["aim"]["audience"] == "Adults"  # what the teacher typed wins


def test_the_aim_starts_with_what_students_do(monkeypatch):
    plan_with(monkeypatch, {**AIM, "objective": "Students will be able to explain why the sky looks blue."})
    assert planner.make(topic())["aim"]["objective"] == "Explain why the sky looks blue."


def test_an_objective_the_teacher_wrote_is_never_replaced(monkeypatch):
    asked = plan_with(monkeypatch, AIM)
    given = db.create_lesson("Fotosíntesis", "Explicar la fotosíntesis con un modelo.", "", minutes=50, language="es")
    assert "aim" not in planner.make(given) and plan_prompts.CHOOSE_AIM not in asked[0] and "Never swap the topic" not in asked[0]


def test_a_missing_aim_is_asked_for_again(monkeypatch):
    asked = plan_with(monkeypatch, {"objective": "Luz"}, AIM)
    assert planner.make(topic())["aim"] and len(asked) == 2 and "needs an" in asked[1]
    plan_with(monkeypatch, {"objective": ""})
    with pytest.raises(planner.PlanError, match="make the topic more specific"):
        planner.make(topic())


@pytest.fixture
def made(monkeypatch):
    """Making material without an AI. `fails` maps a kind to the errors it raises first."""
    calls, fails = [], {}

    def make(lesson_id, kind):
        calls.append(kind)
        if fails.get(kind):
            raise fails[kind].pop(0)
        derived.save(db.get_lesson(lesson_id), kind, "text", None, [])
    monkeypatch.setattr(derived, "make", make)
    return calls, fails


def with_aim(monkeypatch):
    plain = llm.complete_json
    monkeypatch.setattr(llm, "complete_json", lambda s, p, **k: {**plain(s, p, **k), **(AIM if "Plan one lesson" in p else {})})


BODY = {"title": "fotosintesis para clase 7", "language": "es", "minutes": 50, "level": "lower_secondary", "also": ["slides", "worksheet"]}


def test_one_search_gives_the_lesson_and_its_material(client, made, monkeypatch):  # noqa: F811
    with_aim(monkeypatch)
    r = client.post("/api/lessons", json=BODY)
    assert r.status_code == 201 and "material" in r.json()["steps"]
    lesson = settled(client, r.json()["id"])
    assert {s["status"] for s in lesson["steps"].values()} == {"done"}, lesson["steps"]
    assert (lesson["title"], lesson["objective"], lesson["audience"]) == tuple(AIM[k] for k in ("title", "objective", "audience"))
    assert "aim" not in lesson["plan"]
    assert {d["kind"] for d in client.get(f"/api/lessons/{lesson['id']}/derived").json()} == {"slides", "worksheet"}


def test_a_retry_only_makes_what_is_missing(client, made, monkeypatch):  # noqa: F811
    calls, fails = made
    with_aim(monkeypatch)
    fails["slides"] = [jobs.JobError("Too short.")]
    lid = client.post("/api/lessons", json=BODY).json()["id"]
    step = settled(client, lid)["steps"]["material"]
    assert step["status"] == "failed" and step["error"] == "Couldn't make: slides. Too short."
    client.post(f"/api/lessons/{lid}/run", json={"step": "material"})
    assert settled(client, lid)["steps"]["material"]["status"] == "done"
    assert sorted(calls) == ["slides", "slides", "worksheet"]


def test_material_waits_for_the_allowance_and_goes_on_by_itself(client, made, monkeypatch):  # noqa: F811
    calls, fails = made
    with_aim(monkeypatch)
    fails["worksheet"] = [llm.AllowanceUsed(time.time() + 3600)]
    lid = client.post("/api/lessons", json=BODY).json()["id"]
    assert settled(client, lid)["steps"]["material"]["retry_at"]
    assert pipeline.resume_waiting(time.time() + 3700) == 1
    assert settled(client, lid)["steps"]["material"]["status"] == "done" and sorted(calls) == ["slides", "worksheet", "worksheet"]


def test_material_is_not_made_from_an_unchecked_lesson(client, made, monkeypatch):  # noqa: F811
    calls, _ = made
    with_aim(monkeypatch)
    checker, broken = pipeline._qc_facts, [True]

    def check(lesson):
        if broken:
            raise llm.LLMError(broken.pop() and "Down.")
        checker(lesson)
    monkeypatch.setattr(pipeline, "_qc_facts", check)
    lid = client.post("/api/lessons", json=BODY).json()["id"]
    assert settled(client, lid)["steps"]["material"]["status"] == "blocked" and not calls
    client.post(f"/api/lessons/{lid}/run", json={"step": "qc_facts"})  # the material follows
    assert settled(client, lid)["steps"]["material"]["status"] == "done" and len(calls) == 2


def test_topics_can_be_short_but_not_empty(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pipeline, "start", lambda *a: True)
    assert client.post("/api/lessons", json={"title": "pi"}).status_code == 201
    assert "material" not in client.post("/api/lessons", json={"title": "AI"}).json()["steps"]
    for bad, field in ({"title": " "}, "title"), ({"title": "pi", "objective": "Learn"}, "objective"), ({"title": "pi", "also": ["poem"]}, "also"):
        r = client.post("/api/lessons", json=bad)
        assert r.status_code == 422 and set(r.json()["detail"]["fields"]) == {field}
