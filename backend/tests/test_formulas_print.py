"""Formulas the writer uses must print as mathematics, and correct sums must never be "corrected"."""

import pytest

from app import arithmetic, db, pdf, verify
from app.pdf_media import Equation, equation

COMMON = [
    r"-\log_2 p(x) \ge 0", r"a \le b", r"a < b", r"p \implies q", r"p \iff q", r"p \land q \lor \lnot r", r"\lvert x \rvert", r"\lVert v \rVert", r"\boxed{x = 5}", r"\frac12", r"\dfrac{a}{b}",
    r"\binom{n}{k}", r"\dbinom{n}{k}", r"a \equiv b \pmod{5}", r"a \bmod b", r"\sum\limits_{i=1}^n i", r"\displaystyle \int_0^1 x \, dx", r"\stackrel{a}{b}", r"\operatorname*{argmax}_x f(x)",
    r"\underbrace{a+b}_{c}", r"\textbf{F} = ma", r"\color{red}x", r"\begin{pmatrix}1&2\\3&4\end{pmatrix}", r"f(x) = \begin{cases}1 & x > 0\\0 & x \le 0\end{cases}", r"\mathbb{E}[X]", r"\vec{v}", r"\leftarrow",
    r"\left( \frac{1}{2} \right)", r"\text{if } x \in A", r"30^\circ", r"\mathrm{CO_2}", r"\xrightarrow{k} B",
]


@pytest.mark.parametrize("latex", COMMON)
def test_common_formulas_are_set_as_mathematics(latex):
    assert equation(latex, 11) is not None
    assert all(Equation(latex).made)


@pytest.mark.parametrize("text", [
    r"$H(X) = 0.50 + 0.50 + 0.50 = 1.50 \text{ bits}$", r"0.5 + 0.5 + 0.5 = 1.50 \text{ bits}", r"$= 0.500 + 0.500 + 0.375 + 0.375 = 1.750 \text{ bits}$", r"$500 + 500 = 1,000 \text{ m}$",
    r"$2 \times 3.5 = 7.00 \, \text{kg}$", "2 + 2 = 4.00 m", r"$Q = 0.050 * 335000 = 16,750 \text{ J}$", r"$12.5 + 12.5 = 25.0\ \mathrm{cm}$",
])
def test_a_correct_sum_with_a_unit_is_left_alone(text):
    assert arithmetic.wrong_sums(text) == [] and verify._sums(text) == []


def test_a_wrong_sum_is_still_found_and_mended_whole():
    found, = verify._sums("The total is 0.5 + 0.5 + 0.5 = 1.40 in all.")
    assert found["fix"].endswith("= 1.5") and "1.40" not in found["fix"]


def test_students_see_the_solution_of_a_worked_example_but_not_of_their_tasks(lesson):
    body = (
        "# T\n\n## Example (10 min)\nA problem.\n\n### Step-by-Step Solution\n\nFirst we SHOWNSTEP it.\n\n### Check\n\nDone.\n\n"
        "## Tasks (10 min)\n1. Do it.\n\n### Solutions\n\n1. HIDDENANSWER.\n"
    )
    db.save_content(lesson["id"], body, "x", "ai")
    plan = {"sections": [{"title": "Example", "kind": "example", "minutes": 10}, {"title": "Tasks", "kind": "practice", "minutes": 10}]}
    db.update_lesson(lesson["id"], plan=plan)
    import io

    import pypdfium2
    made = pypdfium2.PdfDocument(io.BytesIO(pdf.build(db.get_lesson(lesson["id"]), pdf.Options("student"))))
    text = "\n".join(page.get_textpage().get_text_bounded() for page in made)
    assert "SHOWNSTEP" in text and "HIDDENANSWER" not in text


def pages(lesson, body, edition="teacher", kind="example"):
    import io

    import pypdfium2
    db.save_content(lesson["id"], body, "x", "ai")
    db.update_lesson(lesson["id"], plan={"sections": [{"title": "Part", "kind": kind, "minutes": 10}]})
    return [page.render(scale=2).to_pil().convert("RGB") for page in pypdfium2.PdfDocument(io.BytesIO(pdf._build(db.get_lesson(lesson["id"]), pdf.Options(edition), simple=False)))][1:]


WIDE = "| Case | Probability $p(1)$ | Probability $p(0)$ | $-p(1)\\log_2 p(1)$ | $-p(0)\\log_2 p(0)$ | Total $H_b(p)$ |\n| --- | --- | --- | --- | --- | --- |\n| Low | 0.10 | 0.90 | 0.3322 bits | 0.1368 bits | 0.4690 bits |"


@pytest.mark.parametrize("kind", ["example", "practice"])
def test_long_formulas_and_wide_tables_stay_on_the_page(lesson, kind):
    long = r"$H(L) = -0.60(-0.7370) - 0.40(-1.3219) = 0.4422 + 0.5288 = 0.9710 \text{ bits in all for this one node}$"
    body = f"# T\n\n## Part (10 min)\nText.\n\n### Solution\n\n1. Then {long}\n\n{WIDE}\n\nDone.\n"
    for page in pages(lesson, body, kind=kind):
        margin = page.crop((page.width - 52, 0, page.width, page.height - 130))  # inside the 20 mm right margin
        assert min(low for low, _ in margin.getextrema()) > 235, "something runs into the margin"


def test_formulas_in_a_red_heading_are_white(monkeypatch):
    from app import pdf_media
    from app.pdf_text import parse
    inks, real = {}, pdf_media.equation
    monkeypatch.setattr(pdf_media, "equation", lambda latex, size, colour=(27, 12, 15): (inks.setdefault(latex, colour), real(latex, size, colour))[1])
    table = next(n for n in parse(WIDE.replace("0.3322", "$x$")).blocks() if n.tag == "table")
    pdf.Setter(400, set(), True).table(table, 400)
    assert inks["p(1)"] == (255, 255, 255) and inks["x"] == (27, 12, 15)
