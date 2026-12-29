"""PDFs: what each edition says, what it must never say, and text that tries to break it."""

import random
import zipfile
from io import BytesIO

import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient

from app import db, export, pdf, pdf_art
from app.main import app
from tests import lessons


def text_of(data: bytes) -> str:
    doc = pdfium.PdfDocument(data)
    try:
        return "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc))).replace("\r", "").replace("\ufffe", "")
    finally:
        doc.close()


def flat(data: bytes) -> str:
    return " ".join(text_of(data).split())


@pytest.fixture(scope="module")
def teacher():
    return flat(pdf.build(lessons.lesson(), pdf.Options("teacher")))


@pytest.fixture(scope="module")
def student():
    return flat(pdf.build(lessons.lesson(), pdf.Options("student")))


def test_teacher_edition_has_everything(teacher):
    for words in ("Explain how plants make glucose", "45 minutes, section by section", "Instructor note", "Answer key", "Light is the limiting factor, so extra warmth",
                  "Water and carbon dioxide", "Fertiliser", "11 supported or well established, 1 flagged", "Biology 2e", "6CO₂ + 6H₂O → C₆H₁₂O₆"):
        assert words in teacher, words


def test_student_handout_gives_nothing_away(student):
    assert "Where does most of a plant’s dry mass come from?" in student and "Water and carbon dioxide" in student
    for words in ("Instructor note", "Answer key", "extra warmth", "supported or well established", "Teacher edition"):
        assert words not in student, words


def test_only_cited_sources_are_listed_as_sources(teacher):
    assert "Oxygen evolution" in teacher and "Never cited" not in teacher


@pytest.mark.parametrize("key", ["### Answer key\n1. SECRET", "**Answer key:**\n\n1. SECRET", "**Answers**\n1. SECRET", "Answer: SECRET", "#### Answers\nSECRET\n\n#### Marks\nfine"])
def test_answers_in_other_shapes_stay_out_of_the_handout(key):
    content = f"## Knowledge check (5 min)\n1. What is it?\n   - a) One\n   - b) Two\n\n{key}\n\n## Recap (2 min)\nDone here."
    out = flat(pdf.build(lessons.lesson(content), pdf.Options("student")))
    assert "SECRET" not in out and "Done here" in out and "Two" in out


def test_says_plainly_when_nothing_was_checked():
    lesson = lessons.lesson(qc_facts=None, qc_teaching=None)
    assert "The facts have not been checked yet" in flat(pdf.build(lesson, pdf.Options()))
    assert pdf.warnings_for(lesson, pdf.Options()) == ["The facts have not been checked yet."]


def test_says_when_the_text_changed_after_the_check():
    lesson = lessons.lesson()
    lesson["content"] += "\nOne more line."
    assert any("edited since the fact check" in x for x in pdf.checked_lines(lesson))


def test_html_and_markup_in_a_lesson_are_only_text():
    content = "## A <b>bold</b> & <script>alert(1)</script> (5 min)\nUse <img src=x onerror=y> & </para> and `<font>`.\n\n| a <i> | b |\n|---|---|\n| </td> | & |"
    out = flat(pdf.build(lessons.lesson(content, "<Title> & more", "Explain <this> & that."), pdf.Options()))
    assert "<script>alert(1)</script>" in out and "</para>" in out and "<Title> & more" in out


def test_letters_the_main_face_lacks():
    out = flat(pdf.build(lessons.lesson("## Greek (5 min)\nα → β, √2 ≤ π, Dvořák, Łódź, привет 🎉"), pdf.Options()))
    for words in ("α → β", "√2 ≤ π", "Dvořák", "Łódź", "привет"):
        assert words in out, words
    assert "alphabet" in pdf.warnings_for(lessons.lesson("## पाठ\nयह एक पाठ है"), pdf.Options())[0]


NASTY = [
    "## Long cell (5 min)\n| a | b |\n|---|---|\n| " + "word " * 3000 + "| x |",
    "## Long code (5 min)\n```\n" + "\n".join(f"line {i} " + "x" * (i % 200) for i in range(400)) + "\n```",
    "## Unclosed (5 min)\n```python\nprint(1)\n\n## Next (3 min)\ntext",
    "## Deep (5 min)\n- a\n    - b\n        - c\n            - d\n                1. e\n                2. f",
    "## Quote (5 min)\n> " + "quoted " * 2500,
    "## One word (5 min)\n" + "a" * 5000,
    "no headings at all, just text",
    "## \n\n##\n\n## Empty (0 min)\n",
    "## Check (5 min)\n1. " + "long question " * 900 + "\n   a) x\n   b) y",
    "## Table bits (5 min)\n| a |\n|---|\n| b | c | d |\n||||\n",
    "# Only a title",
]


@pytest.mark.parametrize("content", NASTY, ids=range(len(NASTY)))
@pytest.mark.parametrize("edition", ["teacher", "student"])
def test_awkward_lessons_still_make_a_pdf(content, edition):
    assert pdf.build(lessons.lesson(content), pdf.Options(edition, "letter", "light")).startswith(b"%PDF")


def test_random_mixtures():
    rng = random.Random(7)
    pieces = lessons.BIOLOGY.split("\n\n") + lessons.CODE.split("\n\n") + NASTY[2:5]
    for _ in range(25):
        content = "\n\n".join(rng.sample(pieces, 14))
        pdf.build(lessons.lesson(content), pdf.Options(rng.choice(["teacher", "student"]), "a4", "light"))


def test_long_titles_stay_on_the_cover():
    data = pdf.build(lessons.lesson(title="The long-term and short-term causes of the First World War, 1871 to 1914, and why historians still disagree"), pdf.Options(ink="light"))
    first = pdfium.PdfDocument(data)[0].get_textpage().get_text_range()
    assert "still disagree" in " ".join(first.split())


def test_cover_bubbles_never_overlap_and_repeat_exactly():
    for n in (1, 2, 7, 14):
        a = pdf_art.pack([3 + i % 9 for i in range(n)], 0, 0, 1000, 900, "key")
        assert a == pdf_art.pack([3 + i % 9 for i in range(n)], 0, 0, 1000, 900, "key")
        for i, (x, y, r) in enumerate(a):
            assert x - r >= -1 and x + r <= 1001 and y - r >= -1 and y + r <= 901
            for x2, y2, r2 in a[i + 1 :]:
                assert ((x - x2) ** 2 + (y - y2) ** 2) ** 0.5 >= r + r2 - 2


# ---------------------------------------------------------------- over HTTP

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def lid(lesson):
    full = lessons.lesson()
    db.save_content(lesson["id"], full["content"], "draft", "ai")
    db.update_lesson(lesson["id"], research=full["research"], qc_facts=full["qc_facts"])
    return lesson["id"]


def test_download_preview_and_pages(client, lid):
    r = client.get(f"/api/lessons/{lid}/pdf?edition=student")
    assert r.headers["content-type"] == "application/pdf" and "handout.pdf" in r.headers["content-disposition"]
    info = client.get(f"/api/lessons/{lid}/pdf/info?paper=letter").json()
    assert info["pages"] >= 3 and 0.7 < info["ratio"] < 0.8
    page = client.get(f"/api/lessons/{lid}/pdf/pages/1.jpg?paper=letter&width=300")
    assert page.headers["content-type"] == "image/jpeg" and page.content[:2] == b"\xff\xd8"
    assert client.get(f"/api/lessons/{lid}/pdf/pages/99.jpg").status_code == 404
    assert client.get(f"/api/lessons/{lid}/pdf?paper=a3").status_code == 422
    assert client.get("/api/lessons/nope/pdf").status_code == 404


def test_preview_changes_when_the_lesson_does(client, lid):
    before = client.get(f"/api/lessons/{lid}/pdf/info").json()["key"]
    client.put(f"/api/lessons/{lid}/content", json={"content": lessons.CODE})
    assert client.get(f"/api/lessons/{lid}/pdf/info").json()["key"] != before


def test_empty_lesson_has_no_pdf(client, lesson):
    assert client.get(f"/api/lessons/{lesson['id']}/pdf").status_code == 409


def test_bundle_holds_both_pdfs():
    names = zipfile.ZipFile(BytesIO(export.bundle(lessons.lesson()))).namelist()
    assert {"teacher-edition.pdf", "student-handout.pdf", "lesson.md"} <= set(names)


def test_class_report(client, lid):
    from app import loop_db
    from tests.quizdata import QUESTIONS, TARGETS

    qid = loop_db.create_quiz(lid, QUESTIONS, TARGETS)
    assert client.get(f"/api/quizzes/{qid}/report.pdf").status_code == 409
    client.post(f"/api/quizzes/{qid}/freeze")
    client.put(f"/api/quizzes/{qid}/totals", json={"totals": {"Q1": {"A": 8, "B": 12}, "Q2": {"A": 10, "B": 10}}})
    out = flat(client.get(f"/api/quizzes/{qid}/report.pdf").content)
    assert "One idea didn’t land" in out and "“POST is encrypted”" in out and "22 of 40 answers" in out
