"""Claim checking, headings, pictures, export safety, and the whole pipeline with a scripted AI."""

import time

import pytest
from fastapi.testclient import TestClient

from app import db, export, llm, pipeline, providers, research, verify
from app.main import app
from tests.test_planner import RAW

GOOD, BAD = "Chlorophyll absorbs light [S1].", "Plants release nitrogen in photosynthesis [S1]."


def test_every_passage_is_checked_and_nothing_is_lost():
    body = "\n\n".join(f"Sentence number {i} says something about leaves and light in some detail." for i in range(200))
    text = f"# T\n\nIntro line.\n\n## One (5 min)\n{body}\n\n```py\na = 1\n\nb = 2\n```\n\n## Two (5 min)\nShort.\n"
    parts = verify.passages(text)
    assert len(parts) > 3 and max(len(p.split()) for p in parts) < verify.PASSAGE_WORDS + 60
    joined = "\n".join(parts)
    assert all(f"Sentence number {i} says" in joined for i in range(200)) and "a = 1\n\nb = 2" in joined and "Short." in joined


def reply(*claims):
    return {"claims": [{"claim": c[0], "verdict": c[1], "excerpt": c[2], "fix": c[3], "note": "n", "sources": []} for c in claims]}


LESSON = {"title": "t", "objective": "o", "audience": "", "research": {"web": []}, "language": "en"}


def test_corrections_apply_only_when_safe(monkeypatch):
    text = f"## A (5 min)\n{GOOD} {BAD} It has 3 stages."
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: reply(
        ("ok", "supported", GOOD, "ignored"), ("gas", "incorrect", BAD, "Plants release oxygen in photosynthesis [S1]."),
        ("long", "misleading", "It has 3 stages.", "word " * 200), ("gone", "incorrect", "Not in the text at all.", "x")))
    fixed, changed = verify.correct(LESSON, text)
    assert fixed == f"## A (5 min)\n{GOOD} Plants release oxygen in photosynthesis [S1]. It has 3 stages." and len(changed) == 1


def test_unsound_claims_become_recommendations(monkeypatch):
    text = f"## A (5 min)\n{GOOD} {BAD}"
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: reply(("ok", "supported", GOOD, ""), ("gas", "incorrect", BAD, "Fixed.")))
    issue, = verify.issues(verify.claims(LESSON, text), text)
    assert (issue["severity"], issue["location"], issue["fix"]["type"]) == ("high", "A (5 min)", "replace")


def test_headings_are_restored_to_the_plan():
    plan = {"sections": [{"title": "La luz", "kind": "explain", "minutes": 10}, {"title": "Ver", "kind": "watch", "minutes": 0}]}
    assert pipeline.match_headings("# T\n\n## 1. La luz (diez minutos)\nx\n\n## Videos\ny", plan) == "# T\n\n## La luz (10 min)\nx\n\n## Ver\ny"
    assert pipeline.match_headings("## La luz [explain]\nx", plan) == "## La luz (10 min)\nx"
    assert pipeline.match_headings("## A\n## B\n## C\n", plan) == "## A\n## B\n## C\n"


def test_only_listed_pictures_survive_and_are_credited():
    p = {"id": "P1", "title": "Leaf", "image": "https://upload.wikimedia.org/a.png", "url": "https://commons.wikimedia.org/a", "author": "<b>Ann</b>", "licence": "CC BY 4.0"}
    text = pipeline.place_pictures("![A leaf](P1)\n\n![x](https://evil.example/t.png)", [p])
    assert "![A leaf](https://upload.wikimedia.org/a.png)" in text and "bAnn/b, CC BY 4.0" in text and "evil" not in text


def test_export_cannot_run_scripts_and_shows_equations():
    lesson = {
        "title": "<script>", "language": "es", "research": {"web": [{"id": "S1", "kind": "upload", "title": "Book, page 3", "domain": "Your material", "url": "/api/documents/1/pages/3"}]},
        "content": "# T\n\n<script>alert(1)</script><img src=x onerror=alert(1)>[a](javascript:alert(1))\n\nEnergy is $E = mc^2$ and costs $5 or $6. [S1]\n\n$$x^2 < 4$$\n\n```\nprice = $a$\n```\n",
    }
    page = export.lesson_html(lesson)
    body = page.split("<main>")[1]
    assert "alert(1)</script>" not in body and "onerror" not in body and "javascript:" not in body
    assert page.count("<math") == 2 and "costs $5 or $6" in body and "price = $a$" in body and 'lang="es"' in page
    assert "/api/documents" not in body and "Book, page 3" in body


SECTIONS = ["Una hoja en la oscuridad", "La luz", "Prueba", "Comprueba", "Resumen"]


class Script:
    """Answers each prompt by recognising it."""
    checks = 0

    def json(self, system, prompt, **_):
        if "Plan one lesson" in prompt:
            return RAW
        if "wrong ideas students most often hold" in prompt:
            return {"ideas": [{"text": f"Idea falsa {i}", "study": "", "quote": ""} for i in range(3)]}
        if "Decide what they can support" in prompt:
            return {"needs": [{"id": n, "sources": ["K1", "K2", "K3"], "status": "full"} for n in ("N1", "N2", "N3", "N4")]}
        if "Check EVERY factual claim" in prompt:
            self.checks += 1
            good = GOOD.split(" [")[0]  # its citation moves to the last sentence of the paragraph once it is checked
            claims = [("ok", "supported", good, "")] if good in prompt.split("PASSAGE:")[1] else []
            if BAD in prompt.split("PASSAGE:")[1]:
                claims.append(("gas", "incorrect", BAD, "Plants release oxygen [S1]."))
            return reply(*claims)
        if "as a whole" in prompt:
            return {"summary": "Fine.", "source_review": [], "gaps": []}
        return {"summary": "Good.", "coverage": [], "rubric": [{"dimension": "Clarity", "score": 4}], "strengths": [], "issues": []}

    def text(self, system, prompt, **_):
        if "One section of your lesson" in prompt:
            return f"## {SECTIONS[1]} (14 min)\nMás corto."
        assert "in Spanish" in prompt and "Idea falsa 1" in prompt and "sources S1" in prompt
        body = f"{GOOD} {BAD} " + "La planta usa la luz para hacer glucosa. " * 60
        return "# Fotosíntesis\n\n" + "\n\n".join(f"## {t}\n{body}" for t in SECTIONS)


@pytest.fixture
def client(monkeypatch):
    script = Script()
    monkeypatch.setattr(llm, "complete_json", script.json)
    monkeypatch.setattr(llm, "complete", script.text)
    monkeypatch.setattr(providers, "eric", lambda t: [])
    monkeypatch.setattr(providers, "wikipedia", lambda q, lang: [
        {"title": f"{q}{i}", "url": f"https://{lang}.wikipedia.org/{q}{i}", "text": "cloroplasto " * 40, "provider": "Wikipedia"} for i in range(3)])
    monkeypatch.setattr(providers, "openalex", lambda q, lang: [])
    monkeypatch.setattr(providers, "pictures", lambda q: [])
    monkeypatch.setattr(research, "find_books", lambda *a: ([], "none"))
    monkeypatch.setattr(research, "find_videos", lambda *a: [])
    with TestClient(app) as c:
        yield c


def settled(client, lesson_id):
    for _ in range(400):
        lesson = client.get(f"/api/lessons/{lesson_id}").json()
        if not lesson["busy"]:
            return lesson
        time.sleep(0.01)
    raise AssertionError("still busy")


BODY = {"title": "Fotosíntesis", "objective": "Explicar la fotosíntesis con un modelo.", "language": "es", "minutes": 50, "level": "lower_secondary"}


def test_plan_first_then_the_whole_pipeline(client):
    lid = client.post("/api/lessons", json={**BODY, "review_plan": True}).json()["id"]
    lesson = settled(client, lid)
    assert lesson["steps"]["plan"]["status"] == "done" and lesson["steps"]["research"]["status"] == "idle" and not lesson["content"]
    plan = client.get(f"/api/lessons/{lid}/plan").json()["plan"]
    assert client.put(f"/api/lessons/{lid}/plan", json={"country": "Mexico", "needs": plan["needs"]}).json()["plan"]["ask_country"] is False
    client.post(f"/api/lessons/{lid}/run", json={"step": "research"})
    lesson = settled(client, lid)
    assert {s["status"] for s in lesson["steps"].values()} == {"done"}, lesson["steps"]
    assert lesson["country"] == "Mexico" and lesson["content"].count(" min)\n") == 5
    assert "Plants release oxygen [S1]." in lesson["content"]
    history = [v["note"] for v in client.get(f"/api/lessons/{lid}/versions").json()]
    assert history[1] == "AI draft" and "corrected" in history[0]
    assert lesson["qc_facts"]["counts"]["incorrect"] == 0 and lesson["qc_facts"]["score"] == 100
    status = {c["id"]: c["status"] for c in lesson["qc_teaching"]["checks"]}
    assert status["activity"] == status["quiz"] == status["recap"] == "pass" and "readability" not in status


def test_bad_settings_are_explained(client):
    r = client.post("/api/lessons", json={**BODY, "level": "grade 9", "minutes": 500, "language": "tlh", "document_ids": ["nope"]})
    assert r.status_code == 422 and set(r.json()["detail"]["fields"]) == {"level", "minutes", "language", "document_ids"}


def test_upload_and_read_a_page(client):
    text = "Photosynthesis makes glucose from water and carbon dioxide using light energy. " * 5
    doc = client.post("/api/documents", files={"file": ("notes.txt", text.encode(), "text/plain")}).json()
    r = client.get(f"/api/documents/{doc['id']}/pages/1")
    assert r.headers["content-type"].startswith("text/plain") and "glucose" in r.text
    assert client.post("/api/documents", files={"file": ("a.exe", b"MZ")}).status_code == 422
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204


def test_thin_sections_are_expanded_with_code_and_equations_intact(monkeypatch):
    text = "# T\n\n## A (10 min)\nShort.\n\n## B (5 min)\nKeep me.\n"
    longer = "Here you go:\n\n## A (10 min)\nLonger $\\frac{1}{2}$ text.\n\n```py\nprint(\"a\\n\")\n```"
    asked = []

    def write(system, prompt, **k):
        asked.append(prompt)
        return longer if "## A (10 min)" in prompt else "## B (5 min)\nNo."
    monkeypatch.setattr(llm, "complete", write)
    lesson = {**LESSON, "content": text, "minutes": 15, "plan": None, "level": ""}
    out = pipeline.expand_sections(lesson, text, pipeline.timing.of(lesson))
    assert "\\frac{1}{2}" in out and 'print("a\\n")' in out and "Keep me." in out and "Here you go" not in out
    assert len(asked) == 2 and "about 1301 words" in " ".join(asked)
    longer = "## A (10 min)\n" + "far too long " * 1500
    assert pipeline.expand_sections(lesson, text, pipeline.timing.of(lesson)) == text


def test_json_keeps_latex_and_raw_newlines():
    raw = '{"fix": "Use $\\frac{a}{b} \\times \\sin x$ and\nnew line\\nescaped, \\\\alpha", "ok": "tab\\tend"}'
    data = llm.parse_json(raw)
    assert data["fix"] == "Use $\\frac{a}{b} \\times \\sin x$ and\nnew line\nescaped, \\alpha" and data["ok"] == "tab\tend"


def test_checker_gets_the_sources_that_matter():
    web = [{"id": f"S{i}", "content": f"unrelated topic number {i} about trains"} for i in range(1, 12)]
    web[8]["content"] = "chlorophyll absorbs light in leaves"
    kept = [s["id"] for s in verify.relevant({"web": web}, "Chlorophyll absorbs light [S3]. More [S11].", most=3)["web"]]
    assert kept == ["S3", "S9", "S11"]
    many = "".join(f"[S{i}]" for i in range(1, 10))
    assert len(verify.relevant({"web": web}, many, most=3)["web"]) == 9  # a cited source is never left out


def test_true_but_miscited_sentences_keep_their_words(monkeypatch):
    text = "## A (5 min)\nTemperature limits the rate [S1][S2]. Plants grew 9 cm. The sky is green."
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"claims": [
        {"claim": "t", "verdict": "well_established", "excerpt": "Temperature limits the rate [S1][S2].", "wrong_citations": ["S2", "S7"], "fix": "Something vague."},
        {"claim": "g", "verdict": "unsupported", "excerpt": "Plants grew 9 cm.", "fix": "Plants grew.", "note": "?"},
        {"claim": "s", "verdict": "incorrect", "excerpt": "The sky is green.", "fix": "The sky is blue.", "note": "!"}]})
    fixed, changed = verify.correct(LESSON, text)
    assert fixed == "## A (5 min)\nTemperature limits the rate [S1]. Plants grew 9 cm. The sky is blue."
    assert pipeline._correction_note(changed) == "AI corrected 1 statement(s) and 1 citation(s) after checking every claim"
    found = verify.issues(verify.claims(LESSON, text), text)
    assert [(i["severity"], i["category"]) for i in found] == [("low", "citation"), ("medium", "evidence"), ("high", "accuracy")]


def test_a_bare_list_is_accepted_where_one_is_expected():
    assert llm.parse_json('```json\n[{"claim": "a"}]\n```', "claims") == {"claims": [{"claim": "a"}]}
    with pytest.raises(llm.LLMError):
        llm.parse_json('[1, 2]')


def test_stalled_reasoning_falls_back_to_a_plain_answer(monkeypatch):
    seen = []

    def caller(system, prompt, model, json_mode, max_tokens, temperature, reason):
        seen.append(reason)
        if reason:
            raise llm._Retryable("the request timed out", stalled=True)
        return "ok"
    monkeypatch.setitem(llm._CALLERS, "ollama", caller)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm.complete("s", "p", reason=True) == "ok" and seen == [True, False]


def test_the_two_reviews_run_at_the_same_time(client, monkeypatch):
    import threading
    both = threading.Barrier(2, timeout=5)  # opens only when both reviews are inside
    for name in ("_qc_facts", "_qc_teaching"):
        review = getattr(pipeline, name)
        monkeypatch.setattr(pipeline, name, lambda lesson, review=review: (both.wait(), review(lesson))[1])
    lesson = settled(client, client.post("/api/lessons", json=BODY).json()["id"])
    assert {s["status"] for s in lesson["steps"].values()} == {"done"} and lesson["qc_facts"] and lesson["qc_teaching"]


def test_citations_are_joined_and_removed_tidily():
    assert pipeline.normalise_citations("A [S1], [S3]. B[S2, S4]. C [S5][S6]। `x[S]`") == "A [S1][S3]. B [S2][S4]. C [S5][S6]। `x[S]`"
    gone = verify.without_citations
    assert gone("It is so [S5], [S9]।", {"S5"}) == "It is so [S9]।" and gone("It is so [S1], [S5]।", {"S5"}) == "It is so [S1]।"
    assert gone("becomes 0.06 [S1][S5].", {"S1"}) == "becomes 0.06 [S5]." and gone("so [S1].", {"S1"}) == "so." and gone("a [S1], b [S2]", {"S2"}) == "a [S1], b"


IDEAS = ["The seasons are caused by the Earth being closer to the Sun at certain times of the year.", "Plants only respire at night."]
PLAN = {"sections": [{"title": "Why", "kind": "explain"}, {"title": "Quiz", "kind": "check"}]}


def marked(body, language="en"):
    return pipeline.mark_mistakes(body, {"language": language, "plan": PLAN}, IDEAS)


def test_a_wrong_idea_stated_like_a_fact_gets_a_label():
    out = marked("## Why (5 min)\nThe seasons are caused by the Earth being closer to the Sun at certain times of the year. It feels right [S1]. But January is closest.\n")
    assert out == ("## Why (5 min)\n> **Common mistake:** “The seasons are caused by the Earth being closer to the Sun at certain times of the year.” "
                   "It feels right [S1]. But January is closest.\n")
    middle = marked("Roots drink. Plants only respire at night [S2]. In fact they always do.", "es")
    assert middle == "Roots drink.\n\n> **Error frecuente:** “Plants only respire at night.” In fact they always do."


@pytest.mark.parametrize("text", [
    "> **Common mistake:** “Plants only respire at night.” They always respire.",
    "It is a common mistake to believe that plants only respire at night, when in truth they never stop doing it.",
    "Plants respire day and night.", "## Quiz (5 min)\n\nPlants only respire at night. True or false?", "1. Plants only respire at night. Is this right?",
    "```\nPlants only respire at night.\n\nPlants only respire at night.\n```",
])
def test_labelled_ideas_tasks_and_code_are_left_alone(text):
    assert marked(text) == text


def test_students_see_the_common_mistakes_but_not_the_teachers_notes():
    from app import pdf, pdf_text
    from app.locale_data import LANGUAGES, MISTAKE
    assert set(MISTAKE) == set(LANGUAGES)
    for label in MISTAKE.values():
        node = pdf_text.parse(f"> **{label}:** “X.” Y.").blocks()[0]
        assert not pdf._for_teacher(node)
    assert pdf._for_teacher(pdf_text.parse("> **Nota para el docente:** Escucha.").blocks()[0])


BOXES = ("## Light (5 min)\nText.\n\n> **Common mistake:** “Plants only respire at night.” They always respire [S1].\n\n"
         "## Food (5 min)\n> **Common mistake:** \"Plants take their food from the soil.\" They make it.\n")


def test_each_wrong_idea_is_linked_to_the_box_that_corrects_it(lesson):
    from app import loop_db
    rows = [{"text": t, "origin": "ai"} for t in ("Plants get their food from the soil.", "Plants only respire at night.", "Seeds are not alive.")]
    loop_db.replace_misconceptions(lesson["id"], rows)
    pipeline.link_mistakes({**lesson, "language": "en"}, BOXES)
    food, night, seeds = loop_db.list_misconceptions(lesson["id"])
    assert (food["heading"], food["excerpt"]) == ("Food (5 min)", '"Plants take their food from the soil." They make it.')
    assert night["heading"] == "Light (5 min)" and night["excerpt"].endswith("respire [S1].") and seeds["excerpt"] == ""


def test_a_repaired_box_keeps_its_label_and_shape():
    from app import checks, repair
    old = '"Plants take their food from the soil." They make it.'
    fix = repair._fit_box(BOXES, old, '> **Common mistake:** “Plants eat soil.” They make sugar.\n>\n> Weigh the soil: it barely changes.')
    out = checks.apply_fix(BOXES, {"excerpt": old, "fix": {"type": "replace", "text": fix}})
    assert out.endswith("## Food (5 min)\n> **Common mistake:** “Plants eat soil.” They make sugar.\n> \n> Weigh the soil: it barely changes.\n")
    assert repair._fit_box(BOXES, "Text.", "**Bold:** new\nlines") == "**Bold:** new\nlines"  # an ordinary passage is left as it is


def test_flowcharts_with_only_quoted_labels_are_repaired():
    from app.pdf_media import diagram
    bad = '```mermaid\ngraph LR\n    "Sun" --> "Moon (day side)"\n    "Moon (day side)" -->|light| "Earth"\n```\n'
    fixed = pipeline.clean_markdown("# T\n\n" + bad)
    assert 'step1["Sun"] --> step2["Moon (day side)"]' in fixed and 'step2 -->|light| step3["Earth"]' in fixed
    assert diagram(fixed.split("```mermaid\n")[1].split("```")[0])
    good = '# T\n\n```mermaid\nflowchart TD\n  A["One"] -- "says" --> B[Two]\n  subgraph "Group"\n  C\n  end\n```'
    assert pipeline.clean_markdown(good) == good


def test_a_hook_or_recap_is_never_padded():
    plan = {"sections": [{"title": "Puzzle", "kind": "hook"}, {"title": "Why", "kind": "explain"}, {"title": "Recap", "kind": "recap"}]}
    timed = pipeline.timing.estimate("## Puzzle (4 min)\nShort.\n\n## Why (10 min)\nShort.\n\n## Recap (3 min)\nShort.", 17, plan)
    assert [s["heading"] for s in pipeline.prompts.thin_sections(timed)] == ["Why"]


def test_a_list_of_videos_is_not_fact_checked_in_any_language():
    videos = "\n- [Energía](https://www.youtube.com/watch?v=a), Canal: lo explica [V1]\n- [Flujo](https://www.youtube.com/watch?v=b), Otro: ejemplos [V2]\n"
    text = f"# T\n\n## Ideas (5 min)\nLa luz da energía.\n\n## Para ver después{videos}"
    assert verify.passages(text) == ["## Ideas (5 min)\n\nLa luz da energía."]
    assert len(verify.passages(text + "Una frase con un dato.\n")[0]) > 60  # anything else in the section is still checked
