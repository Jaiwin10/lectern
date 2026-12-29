"""PDFs: what each edition says, what it must never say, and text that tries to break it."""

import random
import zipfile
import re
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
    assert "alphabet" in pdf.warnings_for(lessons.lesson("## পাঠ\nএটি একটি পাঠ"), pdf.Options())[0]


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


# ---------------------------------------------------------------- any topic, any language

SPANISH = """# La fotosíntesis
**Objetivo de aprendizaje:** Explicar cómo las plantas fabrican glucosa.
**Duración:** 20 min
**Antes de empezar:** Saber qué es una célula.

## La idea (10 min)
La masa crece según $m = m_0 e^{kt}$ [S1].

> **Nota para el docente:** Escucha si dicen que la planta come tierra.

## Comprueba (10 min)
1. ¿Qué gas entra?
   a) Oxígeno
   b) Dióxido de carbono

### Clave de respuestas
1. b SECRETO
"""
PLAN = {"sections": [{"title": "La idea", "kind": "explain", "minutes": 10}, {"title": "Comprueba", "kind": "check", "minutes": 10}]}


def test_a_lesson_in_another_language_is_all_in_that_language():
    lesson = lessons.lesson(SPANISH, "La fotosíntesis", "Explicar cómo las plantas fabrican glucosa.", language="es", plan=PLAN, minutes=20)
    out = flat(pdf.build(lesson, pdf.Options()))
    for words in ("Edición del docente", "Al terminar, los alumnos podrán", "Saber qué es una célula", "Fuentes", "Nota para el docente", "SECRETO"):
        assert words in out, words
    for english in ("Teacher edition", "Before you start", "Sources", "claims checked"):
        assert english not in out, english
    given = flat(pdf.build(lesson, pdf.Options("student")))
    assert "SECRETO" not in given and "Nota para el docente" not in given and "Dióxido de carbono" in given


@pytest.mark.parametrize("heading", ["Respuestas", "Réponses", "Lösungen", "Risposte", "Gabarito", "Kunci jawaban", "Cevap anahtarı", "Đáp án", "Majibu", "Ответы", "Відповіді", "Unheard-of word"])
@pytest.mark.parametrize("kind", ["check", "practice"])
def test_answers_are_found_in_every_language(heading, kind):
    plan = {"sections": [{"title": "Part", "kind": kind, "minutes": 5}]}
    content = f"## Part (5 min)\n1. A question?\n\n### {heading}\n1. SECRET"
    assert "SECRET" not in flat(pdf.build(lessons.lesson(content, plan=plan), pdf.Options("student")))
    assert "SECRET" in flat(pdf.build(lessons.lesson(content, plan=plan), pdf.Options("teacher")))


def test_every_language_has_every_phrase():
    from app.locale_data import LANGUAGES
    from app.pdf_words import WORDS

    assert set(WORDS) == set(LANGUAGES)
    for code, row in WORDS.items():
        out = flat(pdf.build(lessons.lesson(language=code), pdf.Options(ink="light")))
        # Hindi and Arabic letters are stored by shape, so their words are checked in the test below.
        assert (row["checked"] in out or code in ("hi", "ar")) and pdf.unreadable(" ".join(row.values())) == 0, code


def test_joined_letters_carry_their_real_words():
    import base64
    import zlib
    lesson = lessons.lesson("## प्रकाश (5 min)\nपौधे प्रकाश से भोजन बनाते हैं।", language="hi")
    raw = pdf.build(lesson, pdf.Options(ink="light"))
    streams = b""
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", raw, re.S):
        try:
            streams += zlib.decompress(base64.a85decode(b"<~" + m[1].strip(), adobe=True) if m[1].strip().endswith(b"~>") else m[1])
        except Exception:
            continue
    assert "पौधे प्रकाश से भोजन बनाते हैं।".encode("utf-16-be").hex().encode() in streams


@pytest.mark.parametrize("latex", [r"\frac{a}{b}", r"x^2 + y^2 = r^2", r"\sqrt{2} \leq \pi", r"\text{speed} = \frac{d}{t}", r"\begin{aligned} a &= b \\ c &= d \end{aligned}", r"\ce{6CO2 + 6H2O -> C6H12O6}", r"\sum_{i=1}^{n} i"])
def test_equations_are_set(latex):
    from app.pdf_media import Equation, inline_equation

    assert all(Equation(latex).made), latex
    if "aligned" not in latex:
        assert inline_equation(latex, 11).startswith("<img")


def test_unknown_equations_and_prices_are_shown_as_typed():
    out = flat(pdf.build(lessons.lesson("## Costs (5 min)\nIt costs $5 and then $10. Odd: $\\nosuch{x}$. Code: `$a$`."), pdf.Options()))
    assert "$5 and then $10" in out and "nosuch" in out and "$a$" in out


FLOW = 'flowchart LR\n  A["Light hits the leaf"] --> B{Is there water?}\n  B -->|yes| C("Water splits")\n  B -- no --> D[Stomata close]\n  C --> E & F\n  E["Oxygen --> air"]\n  F[Glucose]\n  D -.-> A\n  style A fill:#fff'


def test_flowcharts_are_read_and_drawn():
    from app.pdf_media import diagram, read_flow

    g = read_flow(FLOW)
    assert g.names["B"] == "Is there water?" and g.names["E"] == "Oxygen --> air" and len(g.edges) == 6
    assert ("B", "C", "yes") in g.edges and ("B", "D", "no") in g.edges
    out = flat(pdf.build(lessons.lesson(f"## D (5 min)\n```mermaid\n{FLOW}\n```"), pdf.Options()))
    assert "Water splits" in out and "flowchart" not in out and "-->" in out
    assert diagram("sequenceDiagram\n  participant A as Browser\n  A->>B: GET /page\n  B-->>A: 200 OK") is not None
    assert diagram("stateDiagram-v2\n  [*] --> Solid\n  Solid --> Liquid: melts\n  Liquid --> Solid: freezes") is not None


@pytest.mark.parametrize("source", ["pie title Pets\n \"Dogs\" : 38", "flowchart TD\n A[[[", "", "mindmap\n root((Trees))\n  Roots", "flowchart TD\n" + "\n".join(f"A{i} --> A{i+1}" for i in range(60))])
def test_diagrams_lectern_cannot_draw_keep_their_words(source):
    out = flat(pdf.build(lessons.lesson(f"## D (5 min)\nBefore.\n\n```mermaid\n{source}\n```\n\nAfter."), pdf.Options()))
    assert "Before." in out and "After." in out and ("Dogs" in out or "Dogs" not in source)


def test_pictures_come_only_from_wikimedia(monkeypatch):
    from PIL import Image

    from app import pdf_media

    asked = []

    class Reply:
        status_code = 200
        content = (lambda b: (Image.new("RGB", (90, 60), "red").save(b, "PNG"), b.getvalue())[1])(BytesIO())

    monkeypatch.setattr(pdf_media.httpx, "get", lambda url, **_: asked.append(url) or Reply)
    content = "## P (5 min)\n![A leaf](https://upload.wikimedia.org/a.png)\n\n*A leaf. Picture: X, CC BY.*\n\n![Trap](http://169.254.169.254/x.png)\n\n![Trap2](https://upload.wikimedia.org.evil.com/x.png)"
    out = flat(pdf.build(lessons.lesson(content), pdf.Options()))
    assert asked == ["https://upload.wikimedia.org/a.png"] and "CC BY" in out and "Trap" in out


def test_own_material_and_thin_evidence_are_named():
    lesson = lessons.lesson("## A (5 min)\nFrom the book [S9].")
    lesson["research"]["web"].append({"id": "S9", "kind": "upload", "title": "Our textbook, page 12", "url": "/api/documents/x/pages/12", "domain": "", "tier_label": "Teacher's own"})
    lesson["research"]["thin"] = True
    out = flat(pdf.build(lesson, pdf.Options()))
    assert "Our textbook, page 12" in out and "Your material" in out and "/api/documents" not in out and "Few reliable sources" in out


def test_bullets_inside_numbered_steps_stay_a_list():
    out = text_of(pdf.build(lessons.lesson("## Do (5 min)\n1. Sort these:\n- Alliances\n- The assassination\n2. Compare."), pdf.Options()))
    assert "- Alliances" not in out and "Alliances" in out


def test_table_words_are_not_broken():
    rows = "| Factor | What it means for everyone involved | Effect |\n|---|---|---|\n| Militarism | " + "a long description " * 12 + "| " + "another long one " * 12 + "|"
    assert "Militarism" in flat(pdf.build(lessons.lesson("## T (5 min)\n" + rows), pdf.Options()))


def test_neighbouring_codes_do_not_run_together():
    out = pdf_text_of("## A (5 min)\nA claim [S1][S2] and another [S1] [S2].")
    assert "S1S2" not in out


@pytest.mark.parametrize("line", ["Listen for this answer: SECRET", "*Listen for:* SECRET", "**Listen for:** SECRET"])
def test_what_to_listen_for_stays_with_the_teacher(line):
    content = f"## A (5 min)\nWhy did it start?\n\n{line}"
    assert "SECRET" in flat(pdf.build(lessons.lesson(content), pdf.Options("teacher")))
    assert "SECRET" not in flat(pdf.build(lessons.lesson(content), pdf.Options("student")))


def pdf_text_of(content):
    return text_of(pdf.build(lessons.lesson(content), pdf.Options()))


# ---------------------------------------------------------------- Hindi, Arabic and Chinese

def glyph_order(markup, width=400, language="ar"):
    """The pieces of each line, from left to right as printed."""
    from app import pdf_para
    from app.pdf import BODY
    pdf_para.set_language(language)
    p = pdf_para.Para(markup, BODY)
    p.wrap(width, 1000)
    pdf_para.set_language("en")
    return [[(q.text, rtl) for q, rtl in p._visual(line) if q.text.strip()] for line in p.set_lines]


def test_arabic_lines_run_right_to_left_with_latin_words_kept_in_order():
    line = glyph_order("تمتص stomata cells الماء")[0]
    words = [t for t, _ in line]
    assert words[1:3] == ["stomata", "cells"] and len(words) == 4


def test_brackets_round_numbers_and_latin_words_stay_round_them():
    line = [t.translate({ord("("): ")", ord(")"): "("}) if rtl else t for t, rtl in glyph_order("منها 12 (29.12.2026) مدعومة (stomata) 25%")[0]]
    text = " ".join(line)
    assert "( 29.12.2026 )" in text and "( stomata )" in text and "25%" in text
    assert text.index("25%") < text.index("stomata") < text.index("29.12.2026") < text.index("12", text.index("29.12.2026") + 9)


def test_long_arabic_and_hindi_paragraphs_split_without_losing_words():
    from app import pdf_para
    from app.pdf import BODY
    for language, word in (("ar", "الماء"), ("hi", "प्रकाश")):
        pdf_para.set_language(language)
        p = pdf_para.Para(" ".join([word] * 300), BODY)
        _, tall = p.wrap(300, 10_000)
        top, rest = p.split(300, tall / 2)
        count = lambda x: sum(1 for q in x.pieces if q.kind not in "SB")  # noqa: E731
        assert count(top) + count(rest) == 300 and top.wrap(300, 10_000)[1] <= tall / 2
        assert p.split(300, 5) == []
    pdf_para.set_language("en")


@pytest.mark.parametrize("language,title,answers,secret", [("hi", "प्रकाश संश्लेषण", "उत्तर", "गुप्त"), ("ar", "التمثيل الضوئي", "الإجابات", "سر"), ("zh", "光合作用", "答案", "秘密")])
def test_whole_lessons_in_new_scripts(language, title, answers, secret):
    plan = {"sections": [{"title": title, "kind": "check", "minutes": 45}]}
    content = f"# {title}\n\n## {title} (45 min)\n1. {title} CO2 (stomata)?\n   a) {title}\n   b) {title}\n\n| {title} | {title} |\n|---|---|\n| {title} | $x^2$ |\n\n> **{title}：** {secret}\n\n### {answers}\n1. {secret}"
    lesson = lessons.lesson(content, title, title + " " + title, language=language, plan=plan)
    assert not any("alphabet" in w for w in pdf.warnings_for(lesson, pdf.Options()))
    sizes = [len(pdf.build(lesson, pdf.Options(edition))) for edition in ("teacher", "student")]
    assert min(sizes) > 20_000
    from app.pdf_text import parse
    parts = pdf.parts_of(content, True, plan)[1]
    kept = "".join(n.text() for n in pdf._drop_answers(parse(parts[0].body).blocks(), "check") if not pdf._for_teacher(n))
    assert parts[0].minutes == 45 and secret not in kept


@pytest.mark.parametrize("heading,minutes", [("光（10 分钟）", 10), ("光 (10 min)", 10), ("प्रकाश (12 मिनट)", 12), ("الضوء (8 دقائق)", 8)])
def test_minutes_are_read_in_every_script(heading, minutes):
    assert pdf.parts_of(f"## {heading}\ntext", False)[1][0].minutes == minutes


def test_north_india_is_not_an_answer_key():
    from app.pdf_words import ANSWERS
    assert not ANSWERS.search("उत्तर भारत की नदियाँ") and ANSWERS.search("उत्तर कुंजी") and ANSWERS.search("उत्तर")
