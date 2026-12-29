import re
import time
import zipfile
from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pptx import Presentation

from app import db, derived, llm, office
from app.main import app

LESSON = """# Conditional probability

**Learning objective:** Use Bayes' theorem.

## Trees (10 min)
The base rate is 1% [S1]. We write $P(A|B)$ and $x^2 + 1$.

$$P(B) = \\frac{1}{2}$$

> **Teacher note:** Listen for "most people are healthy".

```mermaid
flowchart TD
A["All"] --> B["Sick"]
A --> C["Healthy"]
```

| Group | Share |
|---|---|
| Sick | 1% |

1. First
2. Second

```py
print("hi")
```
"""
WORKSHEET = "# Practice\n\n## Remember\n" + "\n".join(f"{i}. Task number {i}, with enough words to fill the line. ____" for i in range(1, 9)) + "\n=====ANSWERS=====\n## Answers\n" + "\n".join(f"{i}. Answer {i}, because the lesson says so." for i in range(1, 9))


@pytest.fixture
def made(monkeypatch):
    row = db.create_lesson("Conditional probability", "Use Bayes' theorem well.", "", language="es", level="upper_secondary", minutes=45)
    db.save_content(row["id"], LESSON, "d", "ai")
    db.update_lesson(row["id"], research={"web": [{"id": "S1", "kind": "web", "title": "Bayes", "url": "https://en.wikipedia.org/wiki/Bayes", "domain": "wikipedia.org"}]})
    monkeypatch.setattr(llm, "complete", lambda *a, **k: WORKSHEET if "worksheet" in a[1] else "# Notes\n" + "The base rate is 1% [S1]. It was found in 1763 [S9]. " * 8)
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"problems": []})
    return db.get_lesson(row["id"])


def test_worksheet_keeps_answers_apart(made):
    derived.make(made["id"], "worksheet")
    d = derived.get(made, "worksheet")
    assert "\n## Respuestas\n" in d["content"] and d["content"].count("Answer 3") == 1 and "=====" not in d["content"] and "## Answers" not in d["content"]
    student = derived.without_answers(d["content"], made)
    assert "Task number 8" in student and "Answer" not in student


def test_worksheet_without_answers_is_refused(made, monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda *a, **k: "1. Task\n" * 50)
    with pytest.raises(derived.DerivedError, match="without its answers"):
        derived.make(made["id"], "worksheet")


def test_differences_are_fixed_or_reported(made, monkeypatch):
    text = "The base rate is 5%. Bayes was born in 1701. The answer is 7. Tests are never wrong. 2 + 2 = 5."
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"problems": [
        {"kind": "contradicts", "excerpt": "The base rate is 5%.", "fix": "The base rate is 1%.", "note": ""},
        {"kind": "added", "excerpt": " Bayes was born in 1701.", "fix": "", "note": ""},
        {"kind": "wrong_answer", "excerpt": "The answer is 7.", "fix": "", "note": "It is 8."},
        {"kind": "contradicts", "excerpt": "Tests are never wrong.", "fix": "x" * 900, "note": "Too strong."},
        {"kind": "added", "excerpt": "Not there.", "fix": "", "note": ""}]})
    fixed, notes = derived.compare(made, "notes", text)
    assert fixed.startswith("The base rate is 1%.") and "1701" not in fixed and "The answer is 7." in fixed
    assert [n["note"] for n in notes] == ["It is 8.", "Too strong.", "This works out to 4, not 5."]


def test_an_uncompared_copy_says_so(made, monkeypatch):
    def down(*a, **k):
        raise llm.LLMError("down")
    monkeypatch.setattr(llm, "complete_json", down)
    derived.make(made["id"], "notes")
    d = derived.get(made, "notes")
    assert "couldn't be compared" in d["notes"][0]["note"] and "[S9]" not in d["content"] and "[S1]" in d["content"]


SLIDES = {"slides": [
    {"title": "**Trees** help [S1]", "bullets": ["- One", "Two", "", "Three"], "notes": "Say this [S1]. Ask that.", "equation": "$P(B) = 1$", "diagram": ""},
    {"title": "A tree", "bullets": [], "notes": "Look.", "equation": "", "diagram": '```mermaid\nflowchart TD\nA["All"] --> B["Sick"]\n  A --> C["Healthy"]\n```'},
    {"title": "Invented", "bullets": ["x"], "notes": "", "equation": "", "diagram": "flowchart TD\nX --> Y"},
    {"title": "Close", "bullets": ["The base rate is 5%"], "notes": "Bye.", "equation": "", "diagram": ""}]}


def test_slides_are_cleaned_compared_and_built(made, monkeypatch):
    def ai(system, prompt, **k):
        if "Plan the slides" in prompt:
            return SLIDES
        return {"problems": [{"kind": "contradicts", "excerpt": "The base rate is 5%", "fix": "The base rate is 1%", "note": ""}]}
    monkeypatch.setattr(llm, "complete_json", ai)
    derived.make(made["id"], "slides")
    s = derived.get(made, "slides")["slides"]
    assert s[0]["title"] == "Trees help" and s[0]["bullets"] == ["One", "Two", "Three"] and s[0]["notes"] == "Say this. Ask that."
    assert s[1]["diagram"].startswith("flowchart") and s[2]["diagram"] == "" and s[3]["bullets"] == ["The base rate is 1%"]
    deck = Presentation(BytesIO(office.pptx(made, s)))
    slides = list(deck.slides)
    assert len(slides) == 6 and slides[1].shapes.title.text == "Trees help" and slides[1].notes_slide.notes_text_frame.text == "Say this. Ask that."
    # Decoration has an empty description, so only the diagram and the equation count.
    assert [sum(sh.shape_type == 13 and bool(sh._element.nvPicPr.cNvPr.get("descr")) for sh in x.shapes) for x in slides] == [0, 1, 1, 0, 0, 0] and slides[-1].shapes.title.text == "Fuentes"
    for x in slides:  # nothing runs off the slide
        for sh in x.shapes:
            assert sh.left >= 0 and sh.top >= 0 and sh.left + sh.width <= deck.slide_width and sh.top + sh.height <= deck.slide_height


def words(data):
    doc = Document(BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs), zipfile.ZipFile(BytesIO(data)).read("word/document.xml").decode()


def test_word_file(made):
    text, xml = words(office.docx(made))
    assert "Conditional probability" in text and "Teacher note" in text and "Bayes" in text
    assert xml.count("<m:oMath ") + xml.count("<m:oMath>") == 2 and xml.count("<pic:pic") == 2  # P(A|B) and the diagram are pictures
    assert 'w:val="es"' in zipfile.ZipFile(BytesIO(office.docx(made))).read("word/styles.xml").decode()
    assert "Teacher note" not in words(office.docx(made, student=True))[0]


def test_each_numbered_list_starts_at_one(made):
    _, xml = words(office.docx(made, "1. a\n2. b\n\ntext\n\n1. c\n", sources=False))
    numbers = re.findall(r'<w:numId w:val="(\d+)"', xml)
    assert len(numbers) == 3 and numbers[0] == numbers[1] != numbers[2]


@pytest.mark.parametrize("latex, editable", [
    ("x^2 + 1", True), ("\\frac{1}{2}", True), ("H_2O", True), ("\\sin(x) \\leq 1", True), ("\\begin{pmatrix}a & b\\end{pmatrix}", True),
    ("P(A|B)", False), ("|x|", False), ("\\Big[x\\Big]_0^1", False), ("(0, 1]", False), ("\\lim_{x \\to 0} x", False), ("\\weird{x}", False), ("(x", False),
])
def test_only_equations_that_survive_every_program_are_editable(latex, editable):
    assert (office.word_equation(latex) is not None) is editable


def test_hostile_text_cannot_link_or_break_the_file(made):
    text, xml = words(office.docx(made, "# A\n\n[x](javascript:alert(1)) <script>alert(1)</script> [ok](https://example.org) & \x0b\n", sources=False))
    assert "javascript" not in xml and "ok" in xml


def test_routes_and_staleness(made):
    with TestClient(app) as c:
        base = f"/api/lessons/{made['id']}"
        job = c.post(f"{base}/derived", json={"kind": "worksheet"}).json()
        for _ in range(200):
            if c.get(f"/api/jobs/{job['id']}").json()["status"] == "done":
                break
            time.sleep(0.01)
        assert [d["stale"] for d in c.get(f"{base}/derived").json()] == [False]
        assert "Answer 1" in words(c.get(f"{base}/derived/worksheet/docx").content)[0]
        assert "Answer 1" not in words(c.get(f"{base}/derived/worksheet/docx?student=true").content)[0]
        assert c.get(f"{base}/pptx").status_code == 404 and c.get(f"{base}/docx").status_code == 200
        assert c.post(f"{base}/derived", json={"kind": "poem"}).status_code == 422
        db.save_content(made["id"], LESSON + "More.", "edit", "instructor")
        assert c.get(f"{base}/derived").json()[0]["stale"]
        assert c.put(f"{base}/derived/worksheet", json={"content": "Mine"}).json()["content"] == "Mine"
        assert c.delete(f"{base}/derived/worksheet").status_code == 204


@pytest.mark.parametrize("language,title", [("ar", "التمثيل الضوئي"), ("hi", "प्रकाश संश्लेषण"), ("zh", "光合作用")])
def test_word_and_slides_in_new_scripts(language, title):
    lesson = {**db.create_lesson(title, title, "", language=language), "content": f"# {title}\n\n## {title} (45 min)\n**{title}** CO2\n\n| {title} | x |\n|---|---|\n| 1 | 2 |\n"}
    doc = Document(BytesIO(office.docx(lesson)))
    xml = doc.element.xml
    assert title in "".join(p.text for p in doc.paragraphs) and ("<w:rtl/>" in xml) == ("<w:bidiVisual/>" in xml) == (language == "ar")
    deck = Presentation(BytesIO(office.pptx(lesson, [{"title": title + "؟", "bullets": [], "notes": "", "equation": "", "diagram": ""}, {"title": title, "bullets": [title], "notes": title, "equation": "", "diagram": ""}])))
    last = list(deck.slides)[2]
    assert last.shapes.title.text == title and ('rtl="1"' in last.shapes.title._element.xml) == (language == "ar")
