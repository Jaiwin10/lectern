import copy

import pytest

from app import db, llm, loop_db, planner, providers
from app.sources import RESEARCH

RAW = {
    "topic_english": "photosynthesis", "forms": ["diagram", "made_up", "picture"], "picture_query": "chloroplast", "watch_title": "Ver después",
    "sections": [
        {"title": "Una hoja en la oscuridad (3 min)", "kind": "hook", "minutes": 3, "covers": "a"},
        {"title": "La luz", "kind": "explain", "minutes": 30, "covers": "b"},
        {"title": "## Prueba", "kind": "activity", "minutes": 5, "covers": "c"},
        {"title": "Comprueba", "kind": "check", "minutes": 5, "covers": "d"},
        {"title": "Resumen", "kind": "recap", "minutes": 2, "covers": "e"},
    ],
    "needs": [{"question": "Where?", "queries": ["cloroplasto"]}, {"question": "Why?", "queries": []}, {"question": "What limits it?", "queries": ["a"]}, {"question": "What does it make?", "queries": ["b"]}], "country_matters": True, "country_note": "Exam boards differ.",
}


@pytest.fixture
def school():
    return db.create_lesson("Fotosíntesis", "Explicar la fotosíntesis con un modelo.", "", level="lower_secondary", minutes=50, language="es")


@pytest.mark.parametrize("minutes", [20, 37, 45, 90, 120])
@pytest.mark.parametrize("share", [0.35, 0.55])
def test_minutes_always_add_up(minutes, share):
    fitted = planner.fit_minutes(copy.deepcopy(RAW["sections"]), minutes, share)
    assert sum(s["minutes"] for s in fitted) == minutes and min(s["minutes"] for s in fitted) >= 1
    reading = sum(s["minutes"] for s in fitted if s["kind"] in ("hook", "explain", "recap"))
    assert reading <= round(minutes * (share + 0.05)) + 1  # reading never crowds out doing


def test_plan_is_cleaned(school, monkeypatch):
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: RAW)
    plan = planner.make(school)
    assert [s["title"] for s in plan["sections"]] == ["Una hoja en la oscuridad", "La luz", "Prueba", "Comprueba", "Resumen", "Ver después"]
    assert plan["forms"] == ["diagram", "picture"] and plan["needs"][1]["queries"] == ["Why?"]
    assert plan["ask_country"] and planner.problems(plan, 50) == []


def test_unworkable_plan_is_retried_then_explained(school, monkeypatch):
    prompts = []

    def lazy(system, prompt, **k):
        prompts.append(prompt)
        return {**RAW, "sections": [s for s in RAW["sections"] if s["kind"] not in ("activity",)]}
    monkeypatch.setattr(llm, "complete_json", lazy)
    with pytest.raises(planner.PlanError, match="activity, practice or discussion"):
        planner.make(school)
    assert len(prompts) == 2 and "problems" in prompts[1]


def test_a_study_is_credited_only_when_its_words_are_real(school, monkeypatch):
    studies = [{"title": "T", "url": "https://eric.ed.gov/?id=1", "rating": RESEARCH, "provider": "ERIC",
                "text": "Many students believe that plants get their food from the soil through roots."}]
    monkeypatch.setattr(providers, "eric", lambda topic: studies)
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"ideas": [
        {"text": "Plants eat soil", "study": "E1", "quote": "plants get their food from the soil"},
        {"text": "Plants only breathe at night", "study": "E1", "quote": "plants only respire during the night time"},
        {"text": "Leaves are green because of water", "study": "E4", "quote": ""}]})
    used = planner.find_ideas(school, {"topic_english": "photosynthesis"})
    assert [(m["origin"], m["source_id"]) for m in loop_db.list_misconceptions(school["id"])] == [("source", "E1"), ("ai", None), ("ai", None)]
    assert len(used) == 1


def test_teacher_edits_are_checked_not_changed(school, monkeypatch):
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: RAW)
    lesson = {**school, "plan": planner.make(school)}
    sections = [dict(s) for s in lesson["plan"]["sections"]]
    sections[1]["minutes"] += 4
    with pytest.raises(planner.PlanError, match="add up to 54 minutes, not 50"):
        planner.edit(lesson, {"sections": sections})
    sections[2]["minutes"] -= 4
    assert planner.edit(lesson, {"sections": sections})["sections"][-1]["kind"] == "watch"
    with pytest.raises(planner.PlanError, match="content forms"):
        planner.edit(lesson, {"forms": ["hologram"]})


def test_long_openings_give_their_time_to_the_ideas():
    sections = [{"title": t, "kind": k, "minutes": m} for t, k, m in (("a", "hook", 12), ("b", "explain", 12), ("c", "activity", 20), ("d", "check", 6))]
    hook, explain, *_ = planner.fit_minutes(sections, 50, 0.45)
    assert hook["minutes"] < explain["minutes"] / 2


def test_teacher_only_text_is_asked_for_as_a_note():
    from app import prompts
    assert "Teacher note" in prompts.EXPAND_PROMPT and "Teacher note" in prompts.WRITER_PROMPT
    assert "with the answer to listen for" not in prompts.EXPAND_PROMPT
