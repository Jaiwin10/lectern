"""The whole loop through HTTP, with a scripted AI."""

import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import db, llm, loop_db
from app.main import app
from tests.photos import mark, pages, photograph
from tests.quizdata import QUESTIONS, SECOND, TARGETS

PASSAGE = "POST sends data in the body [S1]."
LESSON = f"# HTTP\n\n## GET and POST (12 min)\nGET reads. {PASSAGE}\n\n## Errors (5 min)\nA 404 means not found.\n"
LABELS = {"enc": "M1", "idem": "M2", "err": "M3"}


def ai_quiz(questions):
    return {"questions": [
        {"text": q["text"], "explanation": "Because.", "options": [
            {"text": o["text"], "correct": o["correct"], "misconception": LABELS.get(o["misconception_id"], "")} for o in q["options"]]}
        for q in questions]}


class FakeAI:
    verdict = "ok"
    cites = "[S1]"

    def __call__(self, system, prompt, **_):
        if "haven't been given the answer key" in prompt:
            right = {o["text"] for q in QUESTIONS for o in q["options"] if o["correct"]}
            blocks = prompt.split("QUIZ:")[1].split("For every question")[0].strip().split("\n\n")
            return {"questions": [
                {"id": f"Q{i}", "right": [ln.strip()[0] for ln in b.split("\n")[1:] if ln.strip()[3:] in right], "bad_links": []}
                for i, b in enumerate(blocks, 1)]}
        if "Check each text" in prompt:
            return {"results": [{"id": f"M1-{k}", "verdict": self.verdict, "note": "wrong port"} for k in ("repair", "starter")]}
        if "wrong ideas students are most likely" in prompt:
            return {"misconceptions": [{"text": t["text"], "excerpt": PASSAGE if t["id"] == "enc" else ""} for t in TARGETS]}
        if "repair the passage" in prompt:
            return {"repairs": [{"id": "M1", "why": "It may read as private.", "starter": "## Go\nAsk who can read it.",
                                 "repair": f"POST sends data in the body, in plain text {self.cites}."}]}
        return ai_quiz(SECOND if "SECOND QUIZ" in prompt else QUESTIONS)


@pytest.fixture
def ai(monkeypatch):
    fake = FakeAI()
    monkeypatch.setattr(llm, "complete_json", fake)
    return fake


@pytest.fixture
def client(ai):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def lid(lesson):
    db.save_content(lesson["id"], LESSON, "draft", "ai")
    db.update_lesson(lesson["id"], research={"web": [{"id": "S1", "title": "MDN", "url": "u", "tier_label": "x", "content": "c"}], "books": [], "videos": []})
    return lesson["id"]


def done(client, response):
    assert response.status_code == 202, response.text
    job = response.json()
    for _ in range(300):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] in ("done", "failed") and not db.is_claimed(job["lesson_id"]):
            return job
        time.sleep(0.01)
    raise AssertionError("job did not finish")


def make_quiz(client, lid, parent=None):
    if parent is None:
        assert done(client, client.post(f"/api/lessons/{lid}/misconceptions/suggest"))["status"] == "done"
    job = done(client, client.post(f"/api/lessons/{lid}/quizzes", json={"parent_id": parent}))
    assert job["status"] == "done", job
    return client.get(f"/api/quizzes/{job['result']['quiz_id']}").json()


def key_for(quiz, n, tag):
    """The letter for a misunderstanding, or for the right answer when tag is None."""
    names = {m["id"]: m["text"] for m in quiz["misconceptions"]}
    want = {t["id"]: t["text"] for t in TARGETS}.get(tag)
    for o in quiz["questions"][n]["options"]:
        if (o["correct"] if tag is None else names.get(o["misconception_id"]) == want):
            return o["key"]


def counts(quiz, wrong, right):
    """Everyone answers Q1 and Q2; `wrong` people believe POST is encrypted."""
    return {"totals": {f"Q{n + 1}": {key_for(quiz, n, "enc"): wrong, key_for(quiz, n, None): right} for n in (0, 1)}}


def test_whole_loop(client, lid):
    quiz = make_quiz(client, lid)
    assert quiz["warnings"] == []
    base = f"/api/quizzes/{quiz['id']}"
    assert client.put(f"{base}/totals", json=counts(quiz, 1, 1)).status_code == 409  # not used yet

    pdf = client.post(f"{base}/sheets?count=4")
    assert pdf.headers["content-type"] == "application/pdf"
    assert client.put(base, json={"questions": quiz["questions"]}).status_code == 409  # locked by printing

    rng = np.random.default_rng(0)
    photos = []
    for i, page in enumerate(pages(pdf.content)):
        for n in range(5):
            mark(page, n, key_for(quiz, n, "enc" if i < 3 and n < 2 else None), rng)
        if i == 3:
            mark(page, 4, next(k for k in "ABCD" if k != key_for(quiz, 4, None)), rng)  # two marks on Q5
        photos.append(("files", (f"{i}.jpg", photograph(page, rng, height=1800), "image/jpeg")))
    photos += [("files", ("cat.jpg", b"not a photo", "image/jpeg")), ("files", ("again.jpg", photos[0][1][1], "image/jpeg"))]
    body = client.post(f"{base}/scans", files=photos).json()
    assert [f["status"] for f in body["files"]] == ["read", "read", "read", "check", "failed", "duplicate"]
    assert body["files"][3]["message"] == "1 unclear answer to check."
    r = body["results"]
    assert (r["sheets"], len(r["to_settle"]), len(r["duplicates"])) == (4, 1, 1)
    top = r["findings"][0]
    assert (top["choices"], top["answers"], top["flagged"], top["linked"]) == (6, 8, True, True)
    assert r["small_group"]

    item = r["to_settle"][0]
    r = client.post(f"{base}/responses/{item['response_id']}/settle", json={"question_id": "Q5", "answer": None}).json()
    assert r["to_settle"] == [] and r["counts"]["Q5"]["blank"] == 1
    assert loop_db.list_responses(quiz["id"])[3]["review"] == {}  # its picture is gone
    dup = r["duplicates"][0]["response_id"]
    r = client.post(f"{base}/responses/{dup}/duplicate", json={"keep": False}).json()
    assert r["duplicates"] == [] and r["sheets"] == 4

    assert done(client, client.post(f"{base}/repair"))["result"] == {"repairs": 1, "starters": 1}
    lesson = client.get(f"/api/lessons/{lid}").json()
    report = lesson["qc_class"]
    assert report["issues"][0]["applicable"] and report["starters"][0]["markdown"].startswith("**Go**")
    lesson = client.post(f"/api/lessons/{lid}/qc/class/issues/C1/apply").json()
    assert "in plain text [S1]" in lesson["content"] and "404 means not found" in lesson["content"]

    second = make_quiz(client, lid, parent=quiz["id"])
    client.post(f"/api/quizzes/{second['id']}/freeze")
    r = client.put(f"/api/quizzes/{second['id']}/totals", json=counts(second, 1, 9)).json()
    row = next(x for x in r["comparison"]["rows"] if x["repaired"])
    assert (row["before"]["rate"], row["after"]["rate"], row["change"]) == (0.75, 0.1, -0.65)
    assert sum(x["repaired"] for x in r["comparison"]["rows"]) == 1


def flagged_quiz(client, lid):
    quiz = make_quiz(client, lid)
    client.post(f"/api/quizzes/{quiz['id']}/freeze")
    client.put(f"/api/quizzes/{quiz['id']}/totals", json=counts(quiz, 12, 8))
    return quiz


@pytest.mark.parametrize("change", [{"verdict": "problem"}, {"cites": "[S9]"}, {"verdict": None}])
def test_repair_that_fails_its_fact_check_cannot_be_applied(client, lid, ai, change):
    quiz = flagged_quiz(client, lid)
    for k, v in change.items():
        setattr(ai, k, v)
    done(client, client.post(f"/api/quizzes/{quiz['id']}/repair"))
    assert not client.get(f"/api/lessons/{lid}").json()["qc_class"]["issues"][0]["applicable"]
    for action in ("apply", "apply-ai"):
        refused = client.post(f"/api/lessons/{lid}/qc/class/issues/C1/{action}")
        assert refused.status_code == 422 and "fact check" in refused.json()["detail"]
    assert db.get_lesson(lid)["content"] == LESSON


def test_editing_away_the_passage_unlinks_it(client, lid):
    quiz = flagged_quiz(client, lid)
    client.put(f"/api/lessons/{lid}/content", json={"content": LESSON.replace(PASSAGE, "POST carries a body.")})
    f = client.get(f"/api/quizzes/{quiz['id']}/results").json()["findings"][0]
    assert not f["linked"] and f["excerpt"] == PASSAGE
    done(client, client.post(f"/api/quizzes/{quiz['id']}/repair"))
    issue = client.get(f"/api/lessons/{lid}").json()["qc_class"]["issues"][0]
    assert issue["fix"]["type"] == "none" and "Pick one" in issue["suggestion"]
    # Picking a new passage links it again, and the old results stay attached.
    items = client.get(f"/api/lessons/{lid}/loop").json()["misconceptions"]
    items[0]["excerpt"] = "POST carries a body."
    assert client.put(f"/api/lessons/{lid}/misconceptions", json={"items": [
        {"id": m["id"], "text": m["text"], "excerpt": m["excerpt"]} for m in items]}).status_code == 200
    assert client.get(f"/api/quizzes/{quiz['id']}/results").json()["findings"][0]["linked"]


def test_sheet_from_another_quiz_is_refused(client, lid):
    a, b = make_quiz(client, lid), make_quiz(client, lid)
    pdf = client.post(f"/api/quizzes/{a['id']}/sheets?count=1").content
    client.post(f"/api/quizzes/{b['id']}/freeze")
    body = client.post(f"/api/quizzes/{b['id']}/scans", files=[("files", ("a.pdf", pdf, "application/pdf"))]).json()
    assert body["files"][0]["status"] == "failed" and "different quiz" in body["files"][0]["message"]
    assert body["results"]["sheets"] == 0


def test_confusing_question_and_bad_input(client, lid):
    quiz = flagged_quiz(client, lid)
    base = f"/api/quizzes/{quiz['id']}"
    r = client.put(f"{base}/settings", json={"excluded": ["Q1", "Q2"]}).json()
    assert all(f["rate"] is None for f in r["findings"] if f["text"] == "POST is encrypted")
    assert client.post(f"{base}/repair").status_code == 422
    assert client.put(f"{base}/settings", json={"excluded": ["Q9"]}).status_code == 422
    assert client.put(f"{base}/totals", json={"totals": {"Q1": {"A": -1}}}).status_code == 422
    assert client.get("/api/quizzes/nope/results").status_code == 404
    assert client.post(f"/api/lessons/{lid}/quizzes", json={"parent_id": "nope"}).status_code == 202


def test_old_crops_are_deleted(client, lid):
    quiz = flagged_quiz(client, lid)
    loop_db.add_response(quiz["id"], "000001", {}, {"Q1": {"marks": [], "crop": "data:x"}})
    assert loop_db.purge_crops() == 0
    assert loop_db.purge_crops(now=time.time() + 25 * 3600) >= 1
    item = client.get(f"/api/quizzes/{quiz['id']}/results").json()["to_settle"][0]
    assert item["crop"] is None and item["question_id"] == "Q1"


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
