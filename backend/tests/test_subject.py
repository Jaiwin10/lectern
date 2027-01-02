"""The same word can be several lessons. Lectern asks which one, then keeps every source to that subject."""

import httpx
import pytest

from app import agent, llm, openstax, pipeline, plan_prompts, planner, subject
from .test_planner import RAW
from .test_writing import client  # noqa: F401


def answers(monkeypatch, subjects, settled="", example="bonds in chemistry"):
    asked = []

    def reply(system, prompt, **k):
        asked.append((prompt, k))
        return {"subjects": [{"name": n, "same": same} for n, same in subjects], "settled": settled, "example": example}
    monkeypatch.setattr(llm, "complete_json", reply)
    return asked


def test_it_asks_only_when_the_lessons_would_differ(monkeypatch):
    asked = answers(monkeypatch, [("chemistry", False), ("finance", False), ("organic chemistry", True)])
    said = subject.question("bonds")
    assert "chemistry or finance?" in said and "organic" not in said and "“bonds in chemistry”" in said and asked[0][1]["glance"] is True
    answers(monkeypatch, [("biology", True)])
    assert subject.question("photosynthesis") is None
    answers(monkeypatch, [("chemistry", False), ("finance", False)], settled="finance")
    assert subject.question("bonds") is None


def test_a_phrase_or_a_failed_call_never_holds_a_teacher_up(monkeypatch):
    asked = answers(monkeypatch, [("chemistry", False), ("biology", False)])
    assert subject.question("acids and bases") is None and not asked  # not even a call

    def fail(*a, **k):
        raise llm.LLMError("busy")
    monkeypatch.setattr(llm, "complete_json", fail)
    assert subject.question("bonds") is None


def test_the_question_comes_back_to_the_search_bar_once(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pipeline, "start", lambda *a: True)
    answers(monkeypatch, [("chemistry", False), ("finance", False)])
    r = client.post("/api/lessons", json={"title": "bonds"})
    assert r.status_code == 422 and "Which subject is “bonds” for" in r.json()["detail"]["fields"]["subject"]
    assert client.post("/api/lessons", json={"title": "bonds", "any_subject": True}).status_code == 201
    assert client.post("/api/lessons", json={"title": "bonds", "objective": "Explain how ionic bonds form."}).status_code == 201


def test_a_glance_asks_each_light_model_once_and_never_waits(monkeypatch):
    from dataclasses import replace
    monkeypatch.setattr(llm, "settings", replace(llm.settings, llm_provider="gemini", gemini_api_key="k", qc_model="a-lite", qc_chain=("a-lite", "b-lite"), llm_rpm=1))
    seen = []

    def busy(system, prompt, model, *a):
        seen.append((model, llm._patience.get()))
        raise llm._Retryable("busy")
    monkeypatch.setitem(llm._CALLERS, "gemini", busy)
    monkeypatch.setattr(llm, "_throttle", lambda *a: pytest.fail("waited"))
    monkeypatch.setattr(llm, "_busy", {})
    with pytest.raises(llm.LLMError):
        llm.complete("s", "p", model="a-lite", glance=True)
    assert seen == [("a-lite", llm.GLANCE), ("b-lite", llm.GLANCE)]


LESSON = {"id": "x", "title": "Bonds", "objective": "Explain how bonds are priced.", "language": "en", "level": "undergraduate", "minutes": 45, "audience": ""}


def test_the_plan_keeps_the_subject_and_only_books_that_exist(monkeypatch):
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {**RAW, "subject": "finance", "textbooks": ["principles-finance-2e (Principles of Finance 2e)", "made-up", "principles-finance-2e"]})
    plan = planner._read(llm.complete_json("", ""), LESSON)
    assert plan["subject"] == "finance" and plan["textbooks"] == ["principles-finance-2e"]
    assert "SUBJECT: finance" in plan_prompts.judge_prompt(LESSON, plan, plan["needs"], []) and "SUBJECT: finance" in plan_prompts.ideas_prompt(LESSON, plan, [], [], 3)
    assert "principles-finance-2e" in plan_prompts.plan_prompt(LESSON, [])
    assert plan_prompts.subject_of({"topic_english": "bond pricing"}, LESSON) == "bond pricing"  # a plan from before subjects


PAGE = """<div data-type="page"><h1 data-type="document-title">Entropy</h1><p>Boltzmann wrote <math><mi>S</mi><mo>=</mo><mi>k</mi><mi>ln</mi><msup><mi>W</mi><mn>2</mn></msup>
<annotation-xml><mi>junk</mi></annotation-xml></math>, where W counts states.</p><div data-type="equation"><math><mfrac><mi>Q</mi><mi>T</mi></mfrac></math></div>
<div data-type="exercise"><p>Solve this.</p></div><figure><p>A picture.</p></figure><ul><li>One point</li></ul><table><tr><td>a</td><td>b</td></tr></table></div>"""


def test_a_chapter_becomes_plain_text_with_its_equations():
    text = openstax.plain(PAGE)
    assert "Boltzmann wrote S = k ln W^2, where W counts states." in text and "(Q)/(T)" in text and "a | b" in text and "One point" in text
    assert "junk" not in text and "Solve this" not in text and "picture" not in text and openstax.plain("") == ""


@pytest.fixture
def shelf(monkeypatch):
    """OpenStax without a connection. Returns the addresses asked for."""
    asked = []
    key = openstax.BOOKS["chemistry-2e"][0]

    def get(url, **params):
        asked.append((url, params))
        if url.endswith("release.json"):
            return {"archiveUrl": "/apps/archive/1", "books": {key: {"defaultVersion": "v9"}, openstax.BOOKS["biology-2e"][0]: {"defaultVersion": "v1", "retired": True}}}
        if "search" in url:
            return {"hits": {"hits": [{"_score": 5, "_source": {"page_id": "sum@"}}, {"_score": 2, "_source": {"page_id": "ent@"}}, {"_score": 2.5, "_source": {"page_id": "ent@"}}]}}
        if ":" not in url.rsplit("/", 1)[-1]:
            return {"tree": {"title": "Chemistry", "contents": [{"id": "sum@", "title": "<span>Key Terms</span>"}, {"id": "ent@", "title": "<span>16.2</span> Entropy"}]}}
        name = "Summary" if "sum" in url else "Entropy"
        return {"title": name, "slug": f"16-{name.lower()}", "content": PAGE + "<p>More words here.</p>" * 60}
    monkeypatch.setattr(openstax, "_get", get)
    monkeypatch.setattr(openstax, "_release", None)
    monkeypatch.setattr(openstax, "_contents", {})
    monkeypatch.setattr(openstax, "_chapters", openstax._chapters.__class__())
    return asked


def test_only_the_chosen_books_are_read_and_credited(shelf):
    found = openstax.search("entropy", ["chemistry-2e", "biology-2e", "nonsense"])
    assert [(p["title"], p["url"]) for p in found] == [("Entropy (Chemistry 2e, OpenStax)", "https://openstax.org/books/chemistry-2e/pages/16-entropy")]
    assert found[0]["rating"]["tier"] == "high" and shelf[1][1]["books"].startswith("1/") and shelf[1][1]["books"].endswith("@v9")
    before = len(shelf)
    openstax.search("entropy", ["chemistry-2e"])
    assert len(shelf) == before + 1  # only the search; the chapters and editions are remembered


def test_a_lesson_in_another_language_searches_english_books_in_english(shelf):
    plan = {"textbooks": ["chemistry-2e"], "forms": [], "needs": [{"id": "N1", "question": "?", "queries": ["entropía", "entropy definition"]}]}
    agent._tools({**LESSON, "language": "es"}, plan)["OpenStax"]("entropía")
    assert [p["q"] for u, p in shelf if "search" in u] == ["entropy definition"]
    assert "OpenStax" not in agent._tools(LESSON, {**plan, "textbooks": []})


def test_research_goes_on_when_the_textbooks_are_down(monkeypatch):
    def down(url, **params):
        raise httpx.ConnectError("no")
    monkeypatch.setattr(openstax, "_get", down)
    monkeypatch.setattr(openstax, "_release", None)
    notes, need = [], {"id": "N1", "question": "?", "queries": ["q"]}
    agent._search({"OpenStax": lambda q: openstax.search(q, ["chemistry-2e"])}, [(need, "q")], agent._Evidence(), notes)
    assert notes == ["OpenStax didn't answer every search, so some of its pages may be missing."]


def test_a_citation_is_shown_once_in_a_paragraph():
    assert pipeline.cite_once("A [S1]. B [S1]. C [S2]. D [S1].") == "A. B [S1]. C [S2]. D [S1]."
    assert "[S" not in pipeline.clean_markdown("# T\n\n**Learning objective:** Explain it [S1][S2].\n**Time:** 45 min\n\n## A (5 min)\nText [S1].").split("## A")[0]
