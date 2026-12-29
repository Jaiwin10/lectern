import copy

import pytest

from app import db, llm, loop_db, quiz
from tests.quizdata import QUESTIONS, SECOND, TARGETS

LESSON = """# HTTP

## GET and POST (12 min)
GET reads. POST sends data in the body [S1]. A body is **not** encrypted.
"""


def broken(change):
    questions = copy.deepcopy(QUESTIONS)
    change(questions)
    return " ".join(quiz.problems(questions, TARGETS))


def test_valid_quiz_has_no_problems():
    assert quiz.problems(QUESTIONS, TARGETS) == []
    assert quiz.problems(SECOND, TARGETS, parent=QUESTIONS) == []


@pytest.mark.parametrize("change, message", [
    (lambda q: q.pop(), "needs 5 questions"),
    (lambda q: q[0]["options"].pop(), "four options"),
    (lambda q: q[0]["options"][1].update(correct=True), "exactly one correct"),
    (lambda q: q[0]["options"][0].update(correct=False), "exactly one correct"),
    (lambda q: q[0]["options"][0].update(misconception_id="enc"), "links its correct option"),
    (lambda q: q[0]["options"][1].update(misconception_id="M9"), "doesn't have"),
    (lambda q: q[0]["options"][1].update(text="wrong C1"), "identical"),
    (lambda q: q[0]["options"][1].update(text=" "), "empty option"),
    (lambda q: q[0]["options"][1].update(text="All of the above"), "refers to other"),
    (lambda q: q[0]["options"][1].update(text="Both A and C"), "refers to other"),
    (lambda q: q[1].update(text=q[0]["text"]), "the same"),
    (lambda q: q[4]["options"][1].update(misconception_id=None), "needs at least 2"),
])
def test_each_rule(change, message):
    assert message in broken(change)


def test_options_that_differ_only_in_symbols_are_allowed():
    assert broken(lambda q: [o.update(text=t) for o, t in zip(q[0]["options"], ["x + 1", "x - 1", "x × 1", "-x + 1"])]) == ""


def test_second_quiz_must_match_and_not_repeat():
    assert "repeats one" in " ".join(quiz.problems(QUESTIONS, TARGETS, parent=QUESTIONS))
    fewer = copy.deepcopy(SECOND)
    fewer[0]["options"][2]["misconception_id"] = None
    assert "the first quiz used 2" in " ".join(quiz.problems(fewer, TARGETS, parent=QUESTIONS))


def test_shuffle_keeps_meaning():
    mixed = quiz.shuffle(QUESTIONS, "seed")
    assert quiz.problems(mixed, TARGETS) == []
    for before, after in zip(QUESTIONS, mixed):
        def by_text(q):
            return {o["text"]: (o["correct"], o["misconception_id"]) for o in q["options"]}
        assert by_text(before) == by_text(after)
    assert len({next(o["key"] for o in q["options"] if o["correct"]) for s in "abc" for q in quiz.shuffle(QUESTIONS, s)}) > 1


@pytest.fixture
def written(lesson):
    db.save_content(lesson["id"], LESSON, "draft", "ai")
    db.update_lesson(lesson["id"], research={"web": [{
        "id": "S1", "title": "t", "url": "u", "tier_label": "x",
        "content": "Many developers wrongly believe that POST requests are encrypted.",
    }], "books": [], "videos": []})
    return db.get_lesson(lesson["id"])


def test_origin_is_only_source_when_the_quote_is_real(written, monkeypatch):
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"misconceptions": [
        {"text": "POST is encrypted", "excerpt": "A body is **not** encrypted.", "source_id": "S1",
         "source_quote": "wrongly believe that POST requests are encrypted"},
        {"text": "GET is faster", "excerpt": "This is not in the lesson.", "source_id": "S1", "source_quote": "a quote that was made up entirely"},
        {"text": "POST never fails", "excerpt": "", "source_id": "S7", "source_quote": ""},
    ]})
    quiz.suggest_misconceptions(written["id"])
    a, b, c = loop_db.list_misconceptions(written["id"])
    assert (a["origin"], a["source_id"], a["heading"]) == ("source", "S1", "GET and POST (12 min)")
    assert (b["origin"], b["source_id"], b["excerpt"]) == ("ai", None, "")
    assert c["origin"] == "ai"


def test_teachers_wording_comes_first_and_becomes_theirs(written, monkeypatch):
    quiz.save_misconceptions(written, [{"text": "404 means a crash"}])
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {
        "misconceptions": [{"text": "404 means a CRASH"}, {"text": "GET deletes data"}, {"text": "POST is encrypted"}, {"text": "extra idea"}]})
    quiz.suggest_misconceptions(written["id"])
    rows = loop_db.list_misconceptions(written["id"])
    assert [(m["text"], m["origin"]) for m in rows] == [
        ("404 means a crash", "teacher"), ("GET deletes data", "ai"), ("POST is encrypted", "ai")]
    rows[1]["text"] = "GET can delete data"
    quiz.save_misconceptions(written, rows)
    edited = loop_db.list_misconceptions(written["id"])
    assert edited[1]["origin"] == "teacher" and edited[1]["id"] != rows[1]["id"]
    assert edited[2]["origin"] == "ai" and edited[2]["id"] == rows[2]["id"]
    with pytest.raises(quiz.QuizError, match="isn't in the saved lesson"):
        quiz.save_misconceptions(written, [{"text": "Something wrong", "excerpt": "Not there at all."}])


def test_bad_quiz_gets_one_retry_then_a_clear_error(written, monkeypatch):
    loop_db.replace_misconceptions(written["id"], [{**t, "id": t["id"] + written["id"], "origin": "ai"} for t in TARGETS])
    prompts = []

    def fake(system, prompt, **k):
        prompts.append(prompt)
        return {"questions": [{"text": "Only one?", "options": []}]}
    monkeypatch.setattr(llm, "complete_json", fake)
    with pytest.raises(quiz.QuizError, match="follows the rules"):
        quiz.generate(written["id"])
    assert len(prompts) == 2 and "broke these rules" in prompts[1]


def test_frozen_quiz_cannot_change(written):
    qid = loop_db.create_quiz(written["id"], QUESTIONS, TARGETS)
    quiz.edit(loop_db.get_quiz(qid), QUESTIONS)
    quiz.freeze(loop_db.get_quiz(qid))
    frozen = loop_db.get_quiz(qid)
    assert frozen["version_id"] == db.latest_version_id(written["id"])
    db.save_content(written["id"], LESSON + "more", "edit", "instructor")
    quiz.freeze(frozen)
    assert loop_db.get_quiz(qid)["version_id"] == frozen["version_id"]
    with pytest.raises(quiz.QuizError, match="already been used"):
        quiz.edit(frozen, SECOND)
