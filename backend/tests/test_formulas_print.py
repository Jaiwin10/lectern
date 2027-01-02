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
