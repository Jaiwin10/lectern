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
    assert len(prompts) == quiz.MOST_ATTEMPTS and "had these problems" in prompts[1]


def scripted(monkeypatch, reviews):
    """Always writes the same valid quiz; each review answers with the real key unless told otherwise."""
    labels = {"enc": "M1", "idem": "M2", "err": "M3"}
    monkeypatch.setattr(quiz, "shuffle", lambda questions, seed: questions)
    calls = []

    def fake(system, prompt, **k):
        if "haven't been given the answer key" in prompt:
            assert "correct\"" not in prompt and "*" not in prompt.split("QUIZ:")[1].split("For every")[0]
            calls.append(prompt)
            return {"questions": [{"id": q["id"], "right": ["A"], **reviews[len(calls) - 1].get(q["id"], {})} for q in QUESTIONS]}
        return {"questions": [{**q, "options": [{**o, "misconception": labels.get(o["misconception_id"], "")} for o in q["options"]]} for q in QUESTIONS]}
    monkeypatch.setattr(llm, "complete_json", fake)
    return calls


def ready(written):
    loop_db.replace_misconceptions(written["id"], [{**t, "id": t["id"] + written["id"], "origin": "ai"} for t in TARGETS])
    return written["id"]


def test_quiz_is_rewritten_when_the_checker_disagrees_with_the_key(written, monkeypatch):
    calls = scripted(monkeypatch, [{"Q2": {"right": ["A", "C"], "note": "C is also true."}}, {}])
    result = quiz.generate(ready(written))
    assert result["warnings"] == 0 and len(calls) == 2


def test_disagreement_that_remains_is_shown_until_the_question_is_edited(written, monkeypatch):
    bad = {"Q2": {"right": []}, "Q4": {"shows": {"B": "", "D": ""}}}
    scripted(monkeypatch, [bad, bad, bad])
    made = loop_db.get_quiz(quiz.generate(ready(written))["quiz_id"])
    assert [w["question_id"] for w in made["warnings"]] == ["Q2", "Q4"]
    assert "no option to be fully correct" in made["warnings"][0]["note"]
    assert made["warnings"][1]["note"].startswith("Option B may not")  # D has no link, so it isn't mentioned
    changed = copy.deepcopy(made["questions"])
    changed[1]["text"] = "Can others read a POST body?"
    quiz.edit(made, changed)
    assert [w["question_id"] for w in loop_db.get_quiz(made["id"])["warnings"]] == ["Q4"]


def test_an_option_that_does_not_show_its_idea_is_no_longer_counted(written, monkeypatch):
    calls = scripted(monkeypatch, [{}])
    monkeypatch.setattr(quiz, "ATTEMPTS", 1)
    quiz.generate(ready(written))
    assert "linked to" not in calls[0].split("QUIZ:")[1]  # the checker decides without being told
    linked = {q["id"]: [o["key"] for o in q["options"] if o["misconception_id"]] for q in QUESTIONS}
    ids = [o["misconception_id"] for q in QUESTIONS for o in q["options"] if o["misconception_id"]]
    fair = quiz.drop_links(QUESTIONS, {"Q1": linked["Q1"]})
    assert [o["misconception_id"] for q in fair for o in q["options"] if o["misconception_id"]] == ids[len(linked["Q1"]):]
    assert [o["text"] for o in fair[0]["options"]] == [o["text"] for o in QUESTIONS[0]["options"]]


def test_only_agreed_links_survive_the_check(monkeypatch):
    labels = {"M1": {"id": "a", "text": "x"}, "M2": {"id": "b", "text": "y"}}
    options = [{"key": k, "text": k, "correct": k == "A", "misconception_id": m} for k, m in zip("ABCD", (None, "a", "b", "a"))]
    said = {"id": "Q1", "right": ["A"], "shows": {"b": "m1", "C": "M1"}}
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"questions": [said]})
    question = {"id": "Q1", "text": "t", "options": options}
    assert quiz.review({"research": {}}, [question], labels) == ([], {"Q1": ["C", "D"]})


def test_an_unchecked_quiz_says_so(written, monkeypatch):
    scripted(monkeypatch, [{}])
    monkeypatch.setattr(quiz, "ATTEMPTS", 1)
    write = llm.complete_json

    def outage(system, prompt, **k):
        if "answer key" in prompt:
            raise llm.LLMError("down")
        return write(system, prompt, **k)
    monkeypatch.setattr(llm, "complete_json", outage)
    made = loop_db.get_quiz(quiz.generate(ready(written))["quiz_id"])
    assert len(made["warnings"]) == 5 and "couldn't be checked" in made["warnings"][0]["note"]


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


def test_a_true_statement_is_never_kept_as_a_wrong_idea(written, monkeypatch):
    ideas = ["POST is encrypted", "Independent events do not affect each other", "GET deletes data", "It depends on the server", "A 404 is a crash"]

    def ai(system, prompt, **k):
        if "collected as wrong ideas" in prompt:
            assert "2. Independent events" in prompt
            return {"statements": [{"id": i, "verdict": v} for i, v in enumerate(["false", "true", "false", "off_topic", "false"], 1)]}
        assert "exactly 5 NEW" in prompt
        return {"misconceptions": [{"text": t} for t in ideas]}
    monkeypatch.setattr(llm, "complete_json", ai)
    quiz.suggest_misconceptions(written["id"])
    assert [m["text"] for m in loop_db.list_misconceptions(written["id"])] == [ideas[0], ideas[2], ideas[4]]


def test_teachers_own_ideas_are_not_second_guessed(written, monkeypatch):
    quiz.save_misconceptions(written, [{"text": f"My idea number {i}"} for i in range(3)])
    monkeypatch.setattr(llm, "complete_json", lambda s, p, **k: {"links": []} if "collected as" not in p else pytest.fail("checked the teacher"))
    assert quiz.suggest_misconceptions(written["id"]) == {"added": 0}


def test_a_second_quiz_is_told_which_ideas_go_in_each_question():
    from app import loop_prompts
    labels = {"M1": {"text": "a"}, "M2": {"text": "b"}, "M3": {"text": "c"}}
    lesson = {"title": "t", "objective": "o", "audience": "", "language": "en", "content": "x"}
    prompt = loop_prompts.quiz_prompt(lesson, labels, {"M1": 2, "M2": 1, "M3": 1}, [], [["M1", "M3"], ["M2"], [], ["M1"], []])
    assert "question 1: M1, M3; question 2: M2; question 3: none; question 4: M1; question 5: none" in prompt and "exactly 2" not in prompt


def test_working_notes_never_reach_students():
    def with_option(text):
        return [{**q, "options": [{**o, "text": text} if (i, o["key"]) == (0, "B") else o for o in q["options"]]} for i, q in enumerate(QUESTIONS)]
    assert any("ID such as M1" in p for p in quiz.problems(with_option("I believe M2, so I answer soil."), TARGETS))
    assert any("ID such as M1" in p for p in quiz.problems(with_option("Soil (M2)"), TARGETS))
    assert quiz.problems(with_option("The M1 motorway"), TARGETS) == []  # M1 is also a road, a galaxy and a measure of money
