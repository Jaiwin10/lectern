from app import results
from tests.quizdata import quiz

ALL = ("Q1", "Q2", "Q3", "Q4", "Q5")


def typed(**per_question):
    return {qid: per_question.get(qid, {}) for qid in ALL}


def finding(analysis, mid):
    return next(f for f in analysis["findings"] if f["misconception_id"] == mid)


def run(q, responses=(), totals=None):
    return results.analyse(q, results.tally(q, list(responses), totals or {}))


def test_rate_adds_up_across_questions():
    a = run(quiz(), totals=typed(Q1={"A": 18, "B": 14}, Q2={"A": 21, "B": 11}))
    f = finding(a, "enc")
    assert (f["choices"], f["answers"], f["rate"], f["flagged"]) == (25, 64, 0.3906, True)
    assert [x["choices"] for x in f["questions"]] == [14, 11]
    assert a["findings"][0]["misconception_id"] == "enc"
    assert a["respondents"] == 32 and not a["small_group"]


def test_flag_needs_a_quarter_and_three_choices():
    assert not finding(run(quiz(), totals=typed(Q1={"A": 1, "B": 1}, Q2={"A": 1, "B": 1})), "enc")["flagged"]  # 2 of 4
    assert finding(run(quiz(), totals=typed(Q1={"A": 9, "B": 3})), "enc")["flagged"]       # 3 of 12, exactly 25%
    assert not finding(run(quiz(), totals=typed(Q1={"A": 10, "B": 3})), "enc")["flagged"]  # 3 of 13


def test_blanks_leave_the_denominator():
    f = finding(run(quiz(), totals=typed(Q1={"A": 2, "B": 4, "blank": 10})), "enc")
    assert (f["choices"], f["answers"]) == (4, 6)


def test_excluding_confusing_questions():
    totals = typed(Q1={"A": 5, "B": 5}, Q2={"A": 10})
    assert finding(run(quiz(excluded=["Q1"]), totals=totals), "enc")["rate"] == 0
    gone = finding(run(quiz(excluded=["Q1", "Q2"]), totals=totals), "enc")
    assert gone["rate"] is None and not gone["flagged"]


def test_no_answers_at_all():
    a = run(quiz())
    assert a["respondents"] == 0 and all(f["rate"] is None for f in a["findings"])


def test_only_settled_answers_on_counted_sheets_count_and_totals_add():
    sheets = [
        {"status": "counted", "answers": {"Q1": "B", "Q2": None}, "review": {"Q3": {}}},
        {"status": "duplicate", "answers": {"Q1": "B"}, "review": {}},
    ]
    counts = results.tally(quiz(), sheets, typed(Q1={"B": 2}))
    assert counts["Q1"]["B"] == 3 and counts["Q2"]["blank"] == 1 and sum(counts["Q3"].values()) == 0


def test_compare_reports_change_without_claiming_cause():
    first = run(quiz(), totals=typed(Q1={"A": 18, "B": 14}, Q2={"A": 21, "B": 11}))
    second = run(quiz(), totals=typed(Q1={"A": 25, "B": 5}, Q2={"A": 26, "B": 4}))
    c = results.compare(first, second, {"enc"}, same_group=True)
    row = next(r for r in c["rows"] if r["misconception_id"] == "enc")
    assert row["repaired"]
    assert abs(row["change"] - (9 / 60 - 25 / 64)) < 1e-3
    assert "not what caused it" in c["notes"][0] and len(c["notes"]) == 1
    small = results.compare(first, run(quiz(), totals=typed(Q1={"A": 2})), set(), same_group=False)
    assert len(small["notes"]) == 3
    assert next(r for r in small["rows"] if r["misconception_id"] == "err")["change"] is None
