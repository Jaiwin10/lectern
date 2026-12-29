import time

import pytest
from fastapi.testclient import TestClient

from app import classes, db, loop_db, memory, quiz
from app.main import app
from tests.quizdata import QUESTIONS, TARGETS

DAY = 86_400


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def two(client):
    stamp = db.new_id()
    return [client.post("/api/classes", json={"name": f"{n} {stamp}"}).json()["id"] for n in ("10A", "10B")]


def frozen(lesson, tag="", at=None, **kw):
    """A used quiz whose misunderstanding ids are unique to this lesson."""
    import copy
    targets, questions = copy.deepcopy(TARGETS), copy.deepcopy(QUESTIONS)
    for t in targets:
        t["id"] += lesson["id"]
    for q in questions:
        q["text"] += tag
        for o in q["options"]:
            o["misconception_id"] = o["misconception_id"] and o["misconception_id"] + lesson["id"]
    qid = loop_db.create_quiz(lesson["id"], questions, targets, **kw)
    loop_db.update_quiz(qid, frozen_at=at or time.time())
    return qid


def believers(wrong, right):
    return {"totals": {q: {"B": wrong, "A": right} for q in ("Q1", "Q2")}}


def enc(results):
    return next(f for f in results["findings"] if f["text"] == "POST is encrypted")


def test_results_stay_apart_and_add_up(client, two, lesson):
    a, b = two
    base = f"/api/quizzes/{frozen(lesson)}"
    assert enc(client.put(f"{base}/totals?class_id={a}", json=believers(12, 8)).json())["rate"] == 0.6
    assert enc(client.put(f"{base}/totals?class_id={b}", json=believers(1, 19)).json())["rate"] == 0.05
    client.put(f"{base}/totals", json=believers(2, 2))
    everyone = client.get(f"{base}/results").json()
    assert (enc(everyone)["choices"], enc(everyone)["answers"], everyone["respondents"]) == (30, 88, 44)
    assert [(c["class_id"], c["respondents"]) for c in everyone["classes"]] == [(a, 20), (b, 20), ("none", 4)]
    assert enc(client.get(f"{base}/results?class_id=none").json())["answers"] == 8
    assert client.get(f"{base}/results?class_id=nope").status_code == 404


def test_a_pile_under_the_wrong_class_can_be_moved(client, two, lesson):
    a, b = two
    qid = frozen(lesson)
    loop_db.add_response(qid, "000001", {"Q1": "B"}, {}, a)
    loop_db.add_response(qid, "000002", {"Q1": "A"}, {}, b)
    client.put(f"/api/quizzes/{qid}/totals?class_id={a}", json={"totals": {"Q1": {"B": 3}}})
    client.put(f"/api/quizzes/{qid}/totals?class_id={b}", json={"totals": {"Q1": {"B": 1, "C": 1}}})
    moved = client.post(f"/api/quizzes/{qid}/move", json={"source": a, "target": b}).json()
    assert moved["counts"]["Q1"] == {"A": 1, "B": 5, "C": 1, "D": 0, "blank": 0} and moved["sheets"] == 2
    assert client.get(f"/api/quizzes/{qid}/results?class_id={a}").json()["respondents"] == 0
    back = client.post(f"/api/quizzes/{qid}/move", json={"source": b, "target": None}).json()
    assert back["class_id"] is None and [c["class_id"] for c in back["classes"]] == ["none"]
    same = client.post(f"/api/quizzes/{qid}/move", json={"source": None, "target": "none"}).json()
    assert same["counts"]["Q1"]["B"] == 5  # moving nowhere loses nothing


def test_deleting_a_class_keeps_its_answers(client, two, lesson):
    a, _ = two
    qid = frozen(lesson)
    loop_db.add_response(qid, "000001", {"Q1": "B"}, {}, a)
    client.put(f"/api/quizzes/{qid}/totals?class_id={a}", json={"totals": {"Q1": {"B": 3}}})
    client.put(f"/api/quizzes/{qid}/totals", json={"totals": {"Q1": {"B": 1}}})
    assert client.delete(f"/api/classes/{a}").status_code == 204
    r = client.get(f"/api/quizzes/{qid}/results").json()
    assert r["counts"]["Q1"]["B"] == 5 and [c["class_id"] for c in r["classes"]] == ["none"]


def test_class_names(client, two):
    name = classes.get(two[0])["name"]
    assert client.post("/api/classes", json={"name": f"  {name.lower()} "}).status_code == 422
    assert client.post("/api/classes", json={"name": " "}).status_code == 422
    assert client.put(f"/api/classes/{two[0]}", json={"name": "New " + name}).json()["name"] == "New " + name


def test_comparison_is_made_within_the_class(client, two, lesson):
    a, b = two
    first = frozen(lesson)
    second = frozen(lesson, tag=" again", parent_id=first)
    loop_db.update_quiz(second, same_group=False)
    for q, x, y in ((first, 10, 2), (second, 2, 2)):
        client.put(f"/api/quizzes/{q}/totals?class_id={a}", json=believers(x, 20 - x))
        client.put(f"/api/quizzes/{q}/totals?class_id={b}", json=believers(y, 20 - y))
    def change(class_id):
        c = client.get(f"/api/quizzes/{second}/results?class_id={class_id}").json()["comparison"]
        return next(r["change"] for r in c["rows"] if r["text"] == "POST is encrypted"), len(c["notes"])
    assert change(a) == (-0.4, 1) and change(b) == (0.0, 1)


def history(client, lesson, class_id, *rates):
    """One quiz per (days ago, wrong answers out of 20)."""
    now = time.time()
    first = None
    for i, (days, wrong) in enumerate(rates):
        qid = frozen(lesson, tag=f" v{i}", at=now - days * DAY, parent_id=first)
        first = first or qid
        client.put(f"/api/quizzes/{qid}/totals?class_id={class_id}", json=believers(wrong, 20 - wrong))
    return next(e for e in memory.timeline(class_id) if e["text"] == "POST is encrypted")


def test_memory_statuses_and_spacing(client, lesson):
    def made(*rates):
        c = classes.create(db.new_id())["id"]
        new = db.create_lesson("L", "Explain something to people.", "")
        e = history(client, new, c, *rates)
        return e["status"], round((e["next_check"] - e["history"][-1]["at"]) / DAY), e["due"], len(e["history"])
    assert made((1, 12)) == ("still_common", 3, False, 1)
    assert made((30, 12), (10, 2)) == ("holding", 7, True, 2)
    assert made((60, 12), (30, 1), (10, 1)) == ("holding", 21, False, 3)
    assert made((90, 1), (80, 1), (70, 1), (60, 1)) == ("holding", 56, True, 4)
    assert made((60, 12), (30, 1), (5, 9)) == ("came_back", 3, True, 3)  # not averaged away


def test_most_overdue_comes_first_and_untested_classes_are_empty(client, two):
    old, new = (db.create_lesson(t, "Explain something to people.", "") for t in ("Old", "New"))
    history(client, new, two[0], (10, 1))
    history(client, old, two[0], (40, 1))
    due = [e for e in memory.timeline(two[0]) if e["due"]]
    assert due[0]["lesson_title"] == "Old"
    assert client.get(f"/api/memory?class_id={two[1]}").json() == {"ideas": [], "due": 0, "can_review": False}
    assert client.post(f"/api/memory/review?class_id={two[1]}").status_code == 422
    assert memory.weak(two[0], [old["id"]]) == []


def test_review_quiz_covers_several_lessons(client, two, monkeypatch):
    from app import llm
    made = [db.create_lesson(t, "Explain something to people.", "") for t in ("One", "Two")]
    for i, l in enumerate(made):
        db.save_content(l["id"], f"# {l['title']}\n\n## GET and POST (12 min)\nPOST sends data in the body [S1].\n", "d", "ai")
        history(client, l, two[0], (30 - i, 12))
    prompts = []

    def ai(system, prompt, **k):
        prompts.append(prompt)
        if "answer key" in prompt:
            return {"questions": [{"id": f"Q{i}", "right": [], "bad_links": []} for i in range(1, 6)]}
        # The first three picked ideas are M1 to M3; the shared questions follow the same pattern.
        tags = {t["id"]: f"M{i}" for i, t in enumerate(TARGETS, 1)}
        return {"questions": [{"text": "Fresh: " + q["text"], "options": [
            {"text": o["text"], "correct": o["correct"], "misconception": tags.get(o["misconception_id"], "")} for o in q["options"]]} for q in QUESTIONS]}
    monkeypatch.setattr(llm, "complete_json", ai)
    monkeypatch.setattr(quiz, "ATTEMPTS", 1)
    done = quiz.generate_review(made[0]["id"], two[0])
    made_quiz = loop_db.get_quiz(done["quiz_id"])
    assert made_quiz["kind"] == "review" and made_quiz["class_id"] == two[0] and done["warnings"] == 5
    assert {m["lesson_title"] for m in made_quiz["misconceptions"]} <= {"One", "Two"} and "[S1]" not in prompts[0].split("LESSON:")[1]
    assert "What hides a password? v0" in prompts[0]  # told not to repeat what the class has seen
    quiz.freeze(made_quiz)
    r = client.get(f"/api/quizzes/{made_quiz['id']}/results").json()
    assert all(f["linked"] == bool(f["excerpt"]) for f in r["findings"])
    assert client.post(f"/api/quizzes/{made_quiz['id']}/repair?lesson_id=other").status_code == 422


def test_a_review_is_filled_up_when_fewer_than_three_are_due(monkeypatch):
    """Two overdue ideas and one that isn't yet: the third still joins the quiz."""
    from app import llm, memory
    lesson = db.create_lesson("One", "Explain something to people.", "")
    db.save_content(lesson["id"], "# One\n\n## A (12 min)\nPOST sends data in the body.\n", "d", "ai")
    ideas = [{"misconception_id": t["id"], "text": t["text"], "heading": "", "excerpt": "", "lesson_id": lesson["id"], "lesson_title": "One", "due": i < 2} for i, t in enumerate(TARGETS)]
    monkeypatch.setattr(memory, "timeline", lambda *_: ideas)
    tags = {t["id"]: f"M{i}" for i, t in enumerate(TARGETS, 1)}
    monkeypatch.setattr(llm, "complete_json", lambda system, prompt, **k: {"questions": [] if "answer key" in prompt else [
        {"text": q["text"], "options": [{"text": o["text"], "correct": o["correct"], "misconception": tags.get(o["misconception_id"], "")} for o in q["options"]]} for q in QUESTIONS]})
    made = loop_db.get_quiz(quiz.generate_review(lesson["id"])["quiz_id"])
    assert len(made["misconceptions"]) == 3


def test_a_review_reads_only_the_sections_it_needs():
    lesson = "# T\n\n## Water (5 min)\nRoots drink. LINKED passage here.\n\n## Light (5 min)\nLeaves catch light.\n\n## Air (5 min)\nOxygen leaves the leaf at night and by day.\n"
    got = quiz._around(lesson, [{"text": "x", "heading": "", "excerpt": "LINKED passage"}, {"text": "Oxygen only leaves at night", "heading": "", "excerpt": ""}])
    assert "Roots drink" in got and "Oxygen leaves" in got and "Leaves catch light" not in got
    assert "Leaves catch light" in quiz._around(lesson, [{"text": "", "heading": "Light (5 min)", "excerpt": "gone"}])
    assert quiz._around("no headings", [{"text": "a", "heading": "", "excerpt": ""}])


def test_review_results_show_then_and_now(client, two):
    from app.schema import quizzes
    lesson = db.create_lesson("One", "Explain something to people.", "")
    history(client, lesson, two[0], (30, 6), (20, 1))
    seen = memory.timeline(two[0])[:3]
    targets = [{"id": e["misconception_id"], "text": e["text"], "heading": "", "excerpt": ""} for e in seen]
    review = loop_db.create_quiz(lesson["id"], QUESTIONS, targets, kind="review", class_id=two[0])
    with db.write() as conn:
        conn.execute(quizzes.update().where(quizzes.c.id == review).values(frozen_at=time.time()))
    found = client.get(f"/api/quizzes/{review}/results?class_id={two[0]}").json()["findings"]
    last = [f["last"] for f in found if f["last"]]
    assert last and all(set(x) == {"at", "choices", "answers", "rate"} and x["at"] < time.time() - 15 * 86_400 for x in last)
    assert client.get(f"/api/quizzes/{review}/results?class_id={two[1]}").json()["findings"][0]["last"] is None
