import httpx
import pytest

from app import agent, llm, providers, research
from app.sources import RESEARCH, UPLOAD

PLAN = {
    "forms": ["worked_steps"], "topic_english": "photosynthesis", "accept_thin": False,
    "needs": [
        {"id": "N1", "question": "Where does photosynthesis happen?", "queries": ["chloroplast"]},
        {"id": "N2", "question": "What limits the rate?", "queries": ["limiting factors"]},
    ],
}
LESSON = {"id": "x", "title": "Photosynthesis", "objective": "Explain it.", "audience": "", "language": "en", "document_ids": []}


def page(name, host="en.wikipedia.org", **kw):
    return {"title": name, "url": f"https://{host}/{name}", "text": f"{name} text about chloroplast and limiting factors. " * 8, "provider": "Wikipedia", **kw}


@pytest.fixture
def world(monkeypatch):
    """Scripted sources and judge. `world.pages[query]` is what a search returns."""
    class World:
        pages = {"chloroplast": [page("A"), page("B")], "limiting factors": [page("C")]}
        verdicts = []
        asked = []
        dead = set()
    w = World()
    w.asked, w.verdicts, w.dead = [], [], set()

    def wiki(q, lang="en"):
        w.asked.append(q)
        if "Wikipedia" in w.dead:
            raise httpx.ConnectError("down")
        return w.pages.get(q, [])
    monkeypatch.setattr(providers, "wikipedia", wiki)
    for other in ("openalex", "mdn"):
        monkeypatch.setattr(providers, other, lambda q, lang="en": [])
    monkeypatch.setattr(research, "find_books", lambda *a: ([], "none"))
    monkeypatch.setattr(research, "find_videos", lambda *a: [])
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"needs": w.verdicts.pop(0)})
    return w


def full(n, *keys):
    return {"id": n, "sources": list(keys), "status": "full"}


def test_stops_when_everything_is_covered(world):
    world.verdicts = [[full("N1", "K1", "K2"), full("N2", "K3")]]
    r = agent.run(LESSON, PLAN)
    assert len(r["trace"]) == 1 and r["trace"][0]["covered"] == 2 and not r["thin"]
    assert sorted(len(c["sources"]) for c in r["coverage"]) == [1, 2] and {s["id"] for s in r["web"]} == {"S1", "S2", "S3"}


def test_searches_again_only_for_gaps(world):
    world.pages["light intensity rate"] = [page("D")]
    world.verdicts = [
        [full("N1", "K1", "K2"), {"id": "N2", "sources": [], "status": "none", "missing": "light", "queries": ["light intensity rate", "chloroplast"]}],
        [full("N1", "K1", "K2"), full("N2", "K4")],
    ]
    r = agent.run(LESSON, PLAN)
    assert world.asked == ["chloroplast", "limiting factors", "light intensity rate"]  # never repeats a query
    assert r["trace"][0]["missing"] == ["light"] and len(r["web"]) == 3


def test_stops_at_the_budget(world):
    gap = {"id": "N2", "sources": ["K1"], "status": "partial", "missing": "x"}
    world.verdicts = [[full("N1", "K1", "K2", "K3"), {**gap, "queries": [f"new {i}"]}] for i in range(9)]
    r = agent.run(LESSON, PLAN)
    assert len(r["trace"]) == agent.MAX_ROUNDS and r["coverage"][1]["status"] == "partial"


def test_made_up_source_keys_are_ignored(world):
    world.verdicts = [[full("N1", "K1", "K2", "K3"), full("N2", "K99")]]
    with pytest.raises(agent.ThinEvidence, match="1 of the 2 questions.*What limits the rate") as stopped:
        agent.run(LESSON, PLAN)
    assert stopped.value.found["coverage"][1]["status"] == "none"


def test_spare_searches_are_used_before_giving_up(world):
    plan = {**PLAN, "needs": [PLAN["needs"][0], {**PLAN["needs"][1], "queries": ["nothing", "limiting factors"]}]}
    world.pages["chloroplast"].append(page("E"))
    world.verdicts = [[full("N1", "K1", "K2", "K3"), full("N2")], [full("N1", "K1", "K2", "K3"), full("N2", "K4")]]
    agent.run(LESSON, plan)
    assert world.asked == ["chloroplast", "nothing", "limiting factors"]


def test_thin_evidence_stops_unless_accepted_or_uploaded(world, monkeypatch):
    world.pages = {"chloroplast": [page("A"), page("B", "blog.example")]}
    def verdict():
        return [[full("N1", "K1", "K2"), full("N2", "K1")]]
    world.verdicts = verdict()
    with pytest.raises(agent.ThinEvidence, match="Only 1 reliable") as stopped:
        agent.run(LESSON, PLAN)
    assert stopped.value.found["thin"] and len(stopped.value.found["web"]) == 2
    world.verdicts = verdict()
    assert agent.run(LESSON, {**PLAN, "accept_thin": True})["thin"]
    monkeypatch.setattr(providers, "uploads", lambda q, ids: [page("Book, page 4", "x", provider="Your material", rating=UPLOAD)])
    world.verdicts = [[full("N1", "K1"), full("N2", "K1")]]
    r = agent.run({**LESSON, "document_ids": ["d"]}, PLAN)
    assert not r["thin"] and r["web"][0]["kind"] == "upload" and r["web"][0]["domain"] == "Your material"


def test_a_dead_source_is_reported_and_the_rest_count(world, monkeypatch):
    world.dead = {"Wikipedia"}
    monkeypatch.setattr(providers, "openalex", lambda q, lang="en": [page(f"{q} {i}", "doi.org", provider="OpenAlex", rating=RESEARCH) for i in range(2)])
    world.verdicts = [[full("N1", "K1", "K2"), full("N2", "K3")]]
    r = agent.run(LESSON, PLAN)
    assert any("Wikipedia" in n for n in r["notes"]) and r["providers"]["web"] == "OpenAlex"
    assert world.asked == ["chloroplast", "limiting factors"]


def test_no_connection_at_all(world, monkeypatch):
    def down(*a):
        raise httpx.ConnectError("down")
    for name in ("wikipedia", "openalex"):
        monkeypatch.setattr(providers, name, down)
    with pytest.raises(research.ResearchError, match="No source could be reached"):
        agent.run(LESSON, PLAN)


def test_abstracts_are_put_back_in_order():
    assert providers._abstract({"light": [1, 3], "Plants": [0], "and": [2]}) == "Plants light and light"


def test_wiki_markup_becomes_readable_text():
    raw = """{{Short description|x}}'''Integration''' uses the [[product rule|rule for products]].<ref>Smith 1990</ref>
[[File:Graph.png|thumb|A [[graph]] of it]]
<!-- hidden -->
== Formula ==
We have <math>\\int u\\,dv</math> here.
{| class="wikitable"
| cell
|}
== References ==
Smith."""
    text = providers._plain(raw)
    assert "Integration uses the rule for products." in text and "$\\int u\\,dv$" in text and "Formula" in text
    assert not any(x in text for x in ("Smith", "thumb", "hidden", "cell", "{{"))


def test_long_articles_are_read_quickly():
    import time
    raw = "'''Plants''' use [[light|sunlight]]<ref>x</ref> in <math>E</math> and [[File:a.png|thumb|a [[b]] c]] more.\n\n" * 1500
    started = time.monotonic()
    text = providers._plain(raw)
    assert time.monotonic() - started < 3 and text.count("use sunlight in $E$ and") == 1500 and "thumb" not in text
