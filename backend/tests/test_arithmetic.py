import pytest

from app import arithmetic, llm, verify


@pytest.mark.parametrize("text", [
    "calculate `mid = 8 + (14 - 8) // 2 = 11`.", "2 + 2 = 4", "so 10 / 4 = 2.5 and 1,000 × 3 = 3,000.", "2/3 = 0.67", "10 / 3 = 3.33",
    "x = 5", "In 1789 = the year", "f(2) = 4", "low = 0 and high = 6", "$x^2 = 4$", "3x + 2 = 14", "5 + 2 = 7x", "sin(30) = 0.5", "pages 3-5 = intro",
    r"$0.999 \times 0.01 = 0.00999$", r"$\frac{4}{12} = \frac{1}{3} \approx 0.33$", r"$$= (e - 0) - (e - 1) = 1$$", r"$P(A) = 6/10 = 60\%$", r"$2\pi \approx 6.28$",
    r"$\sigma = (126)(35)(4) = (126)(35)$", r"$17 \bmod 5 = 2$", r"$f(3) = 2(3) + 1 = 7$", r"$5\,\text{km} = 5000\,\text{m}$", r"$x^2 = 16$", r"$\sqrt{16} = 4$", r"$10^{3} = 1{,}000$",
    r"$\binom{5}{2} = 10$", r"$101_2 = 5$", "It costs $5 or $6 = a bargain", "+ 5 + 8 = 15", r"$1/3 = 0.333$", r"$2(3 + 4) = 14$",
    "a ratio of 3:4 = 0.75", "2^10 = 1024", "50% of 10 = 5", "9.8 m/s = 35 km/h", "7 / 2 = 3 remainder 1", "2 + 3 = 5 apples",
])
def test_right_or_unreadable_sums_are_left_alone(text):
    assert arithmetic.wrong_sums(text) == []


@pytest.mark.parametrize("text, value", [
    ("calculate `mid = 8 + (14 - 8) // 2 = 10`.", 11), ("2 + 2 = 5.", 4), ("Total: 1,000 × 3 = 30,000", 3000), ("(4 + 6) × 2 = 24", 20), ("10 / 4 = 2.4", 2.5),
    (r"so $0.999 \times 0.01 = 0.0999$.", 0.01), (r"$$= (e - 0) - (e - 1) = e - e - 1 = -1$$", 1), (r"$\frac{3}{4} = 0.7$", 0.75), (r"$2(3 + 4) = 13$", 14), (r"$6/10 = 40\%$", 60),
    (r"$P(A) = \frac{2}{5} \approx 0.6$", 0.4), (r"$2^{5} = 25$", 32),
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
