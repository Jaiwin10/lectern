import pytest

from app import arithmetic, llm, verify


@pytest.mark.parametrize("text", [
    "calculate `mid = 8 + (14 - 8) // 2 = 11`.", "2 + 2 = 4", "so 10 / 4 = 2.5 and 1,000 × 3 = 3,000.", "2/3 = 0.67", "10 / 3 = 3.33",
    "x = 5", "In 1789 = the year", "f(2) = 4", "low = 0 and high = 6", "$x^2 = 4$", "3x + 2 = 14", "5 + 2 = 7x", "sin(30) = 0.5", "pages 3-5 = intro",
    "a ratio of 3:4 = 0.75", "2^10 = 1024", "50% of 10 = 5", "9.8 m/s = 35 km/h", "7 / 2 = 3 remainder 1", "2 + 3 = 5 apples",
])
def test_right_or_unreadable_sums_are_left_alone(text):
    assert arithmetic.wrong_sums(text) == []


@pytest.mark.parametrize("text, value", [
    ("calculate `mid = 8 + (14 - 8) // 2 = 10`.", 11), ("2 + 2 = 5.", 4), ("Total: 1,000 × 3 = 30,000", 3000), ("(4 + 6) × 2 = 24", 20), ("10 / 4 = 2.4", 2.5),
])
def test_wrong_sums_are_found(text, value):
    s, = arithmetic.wrong_sums(text)
    assert s["value"] == value


def test_hostile_powers_do_not_hang():
    assert arithmetic.wrong_sums("9^9^9^9 = 1") == [] and arithmetic.wrong_sums("99999999^50 = 1") == []


def test_wrong_sums_become_fixable_claims(monkeypatch):
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"claims": []})
    lesson = {"title": "t", "objective": "o", "audience": "", "research": {"web": []}, "language": "en"}
    fixed, changed = verify.correct(lesson, "## A (5 min)\nSo 12 × 3 = 38 in total.")
    assert fixed == "## A (5 min)\nSo 12 × 3 = 36 in total." and "Checked by calculation" in changed[0]["note"]
