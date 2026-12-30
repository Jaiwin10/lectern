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


# ---------------------------------------------------------------- the rules each kind must meet

CLASS = {"content": "# T\n\n## One (5 min)\n" + "This sentence has exactly ten words in it for testing purposes. " * 4 + "\n\n```mermaid\nflowchart TD\nA --> B\n```\n\n## Two (10 min)\nMore.\n\n## Watch next\nx",
         "language": "en", "level": "upper_secondary", "title": "T", "objective": "o", "audience": ""}
DIAGRAM = "\n```mermaid\nflowchart TD\nA --> B\n```\n"


def test_versions_must_keep_every_section_and_be_easier():
    short = "Short words here. They help you. Read on now. "
    good = f"## Key words\n- a: b\n\n## One (5 min)\n{short * 4}{DIAGRAM}\n## Two (10 min)\n{short}"
    assert derived.rules(CLASS, "support", good) == []
    assert "sections of the lesson are missing: Two (10 min)" in derived.rules(CLASS, "support", good.replace("## Two (10 min)", "Two"))[0]
    assert "diagram" in derived.rules(CLASS, "support", good.replace(DIAGRAM, ""))[0]
    swapped = f"## Two (10 min)\n{short * 3}\n## One (5 min)\n{short * 3}{DIAGRAM}"
    assert derived.rules(CLASS, "support", swapped) == ["The sections aren't in the lesson's order."]
    assert "Keep all of the lesson's content" in derived.rules(CLASS, "support", f"## One (5 min)\n{short}{DIAGRAM}\n## Two (10 min)\nx")[0]
    long = {**CLASS, "content": CLASS["content"].replace("purposes.", "purposes and for a good many other reasons that we could go on to list.")}
    assert "isn't much easier" in derived.rules(long, "support", long["content"])[0]


def test_reworded_headings_are_restored():
    assert derived.restore_headings("## one\nx\n## Two - (9 min)\ny\n## New\nz", CLASS) == "## One (5 min)\nx\n## Two (10 min)\ny\n## New\nz"


def test_citations_are_thinned_without_losing_a_source():
    text = "## H (5 min)\nA one [S1].\nB two [S1].\nC three [S2]. D four [S1].\n\n- item [S1]\n- other [S1]\n\n```\nx [S1].\ny [S1].\n```\n| a [S1] | b [S1] |\n\nLast [S1][S2]. End [S1]."
    out = derived.thin_citations(text)
    assert "A one. B two [S1]. C three [S2]. D four [S1]." in out
    assert "- item [S1]\n- other [S1]" in out and "x [S1].\ny [S1]." in out and "Last [S1][S2]. End [S1]." in out and out.startswith("## H (5 min)\n")


def test_worksheet_numbering_and_space(made):
    derived.make(made["id"], "worksheet")
    text = derived.get(made, "worksheet")["content"]
    assert "____" not in text and derived.rules(made, "worksheet", text) == []
    assert "Task 8 has no answer." in derived.rules(made, "worksheet", text.replace("8. Answer 8", "Answer 8"))
    assert "Number the tasks" in derived.rules(made, "worksheet", text.replace("3. Task", "7. Task"))[0]
    longer = text.replace("Answer 2, because", "Answer 2, because " + "of many more words " * 12)
    space = derived.answer_space(longer, made)
    assert space[1] == 2 and space[2] == 5 and set(space) == set(range(1, 9))
    xml = words(office.docx(made, derived.without_answers(longer, made), student=True, sources=False, space=space))[1]
    assert xml.count('w:bottom w:val="single" w:sz="4"') == sum(space.values())


def test_a_poor_first_try_is_retried_and_what_remains_is_reported(made, monkeypatch):
    asked = []
    bad = WORKSHEET.replace("8. Answer 8", "Answer 8")

    def write(system, prompt, **k):
        asked.append(prompt)
        return bad
    monkeypatch.setattr(llm, "complete", write)
    derived.make(made["id"], "worksheet")
    assert len(asked) == 2 and "Task 8 has no answer." in asked[1]
    assert {"excerpt": "", "note": "Task 8 has no answer."} in derived.get(made, "worksheet")["notes"]
    monkeypatch.setattr(llm, "complete", lambda s, p, **k: WORKSHEET if "last attempt" in p else bad)
    derived.make(made["id"], "worksheet")
    assert derived.get(made, "worksheet")["notes"] == []


def test_question_slides(made):
    def one(**kw):
        return {"kind": "question", "title": "Which?", "bullets": ["A. first", "b) second", "third"], "answer": 2, "notes": "n", **kw}
    rows = [one(), one(answer=9), one(bullets=["x", "y"]), one(answer="3"), {"kind": "activity", "title": "Do", "bullets": ["a"], "minutes": "12"}, {"kind": "poem", "title": "T"}]
    s = derived.read_slides({"slides": rows}, made)
    assert [(x["kind"], x["answer"], x["minutes"]) for x in s] == [("question", 2, 0), ("idea", 0, 0), ("idea", 0, 0), ("question", 3, 0), ("activity", 0, 12), ("idea", 0, 0)]
    assert s[0]["bullets"] == ["first", "second", "third"]
    deck = Presentation(BytesIO(office.pptx(made, s)))
    slides = list(deck.slides)
    # cover, a question and its answer twice, two plain, the activity, the last idea, sources
    assert len(slides) == 1 + 2 + 1 + 1 + 2 + 1 + 1 + 1
    before, after = ([sh.text_frame.text for sh in x.shapes if sh.name.startswith("Option")] for x in slides[1:3])
    assert before == ["A.  first", "B.  second", "C.  third"] and after[1].startswith("✓") and not any("✓" in t for t in before)
    assert any(sh.name == "Time" and sh.text_frame.text == "12 min" for sh in slides[7].shapes)
    for x in slides:
        for sh in x.shapes:
            assert sh.left >= 0 and sh.top >= 0 and sh.left + sh.width <= deck.slide_width and sh.top + sh.height <= deck.slide_height


def test_removing_an_option_never_moves_the_right_answer(made):
    slides = derived.read_slides({"slides": [{"kind": "question", "title": f"Q{i}", "bullets": ["one", "two", "three"], "answer": 3, "notes": "n"} for i in range(4)]}, made)
    text = derived._slides_text(slides).replace("@0.b0 one", "@0.b0 ").replace("@1.b1 two", "@1.b1 2")
    back = derived._slides_from(text, slides)
    assert back[0]["bullets"] == ["one", "two", "three"] and back[1]["bullets"] == ["one", "2", "three"] and back[0]["answer"] == 3
    assert "Option 3 is marked as the right answer" in text


def test_slides_use_only_the_lessons_pictures(made, monkeypatch):
    from PIL import Image
    png = BytesIO()
    Image.new("RGBA", (300, 200), "red").save(png, "PNG")
    lesson = {**made, "content": made["content"] + "\n![A leaf](https://upload.wikimedia.org/a.png)\n\n*A leaf. Picture: Ann, CC BY 4.0, [Wikimedia Commons](https://commons.wikimedia.org/a).*\n"}
    rows = [{"kind": "idea", "title": f"T{i}", "bullets": ["b"], "picture": i, "notes": "n"} for i in range(4)]
    s = derived.read_slides({"slides": rows}, lesson)
    assert [bool(x["picture"]) for x in s] == [False, True, False, False]
    assert s[1]["picture"]["credit"] == "A leaf. Picture: Ann, CC BY 4.0, Wikimedia Commons."
    monkeypatch.setattr(office, "fetch", lambda url: png.getvalue())
    slide = list(Presentation(BytesIO(office.pptx(lesson, s))).slides)[2]
    assert any(sh.shape_type == 13 for sh in slide.shapes) and any("CC BY 4.0" in sh.text_frame.text for sh in slide.shapes if sh.has_text_frame)
    monkeypatch.setattr(office, "fetch", lambda url: None)  # offline: no picture, but still a slide
    assert office.pptx(lesson, s)


# ---------------------------------------------------------------- the harder version

TASK = "A gardener says a plant kept in a sealed glass jar must die within a day because it uses up all of its air. Find the step in the argument that goes wrong, then say what has to be true for the plant to live for years."


def challenge(heading, **kw):
    return {"heading": heading, "start": "Plants use one gas and give out another [S1].", "kind": "flaw", "task": TASK, "hint": "Which gas comes out?", "answer": "The plant also makes oxygen, SECRET, as long as it has light.", **kw}


def test_harder_tasks_keep_answers_with_the_teacher(made, monkeypatch):
    heads = [h for h in derived.HEADING.findall(made["content"]) if not derived.timing_optional(h)]
    data = {"labels": {"hint": "Pista", "answer": "Respuesta"}, "sections": [challenge(h) for h in heads]}
    monkeypatch.setattr(llm, "complete_json", lambda s, p, **k: data if "harder tasks" in p else {"problems": []})
    derived.make(made["id"], "stretch")
    text = derived.get(made, "stretch")["content"]
    assert derived.HEADING.findall(text) == heads and "> **Respuesta:** The plant also makes" in text and "**Pista:** Which gas" in text
    student, teacher = (words(office.docx(made, text, student=s))[0] for s in (True, False))
    assert "SECRET" not in student and "SECRET" in teacher and "gardener" in student


def test_a_challenge_cannot_break_out_of_its_place(made):
    heads = derived.HEADING.findall(made["content"])
    text, kinds = derived.challenges({"labels": {"answer": "An**swer:\n## x"}, "sections": [challenge(heads[0], task="## New\n> **Q:** do\n\nit", answer="\n\nLeak\n\nthis", kind="poem")]}, made)
    assert derived.HEADING.findall(text) == [heads[0]] and kinds == [""] and "\n> **" in text and "\n\nthis" not in text


def test_easy_copied_or_unanswered_challenges_are_sent_back():
    plain = {**CLASS, "content": "# T\n\n## One (5 min)\nRoots take in water and minerals from the soil and pass them up to the leaves through narrow tubes in the stem of the plant.\n"}
    def wrong(**kw):
        return derived.rules(plain, "stretch", derived.challenges({"sections": [challenge("One (5 min)", **kw)]}, plain)[0])
    assert wrong() == []
    assert "too short" in wrong(task="Explain why.")[0]
    assert "repeat the lesson" in wrong(task="Roots take in water and minerals from the soil and pass them up to the leaves through narrow tubes in the stem of the plant.")[0]
    assert "no answer" in wrong(answer="")[0]


def test_lost_accents_are_put_back():
    lesson = {"content": "La evaporación ocurre. ¿Cómo sube? Sube como vapor. El niño y las montañas. Año."}
    fixed, n = derived.restore_accents("Evaporacion, EVAPORACION y como sube. montanas `x` [a](https://x.org/montanas) $ano$ Ano", lesson)
    assert fixed == "Evaporación, EVAPORACIÓN y como sube. montañas `x` [a](https://x.org/montanas) $ano$ Año" and n == 4
    hindi = {"content": "जल चक्र पानी की गति है। café"}
    assert derived.restore_accents("जल चक्र पानी cafe", hindi) == ("जल चक्र पानी café", 1)


def test_a_long_request_waits_for_a_small_allowance(monkeypatch):
    gaps = []
    monkeypatch.setattr(llm.pace, "wait_turn", lambda name, gap: gaps.append(round(gap)))
    monkeypatch.setattr(llm, "settings", type("S", (), {**llm.settings.__dict__, "llm_rpm": 10})())
    llm._throttle("gemini-x", "a" * 28_000)
    llm._throttle("gemma-4-x", "a" * 28_000)
    llm._throttle("gemma-4-x", "a")
    assert gaps == [6, 33, 6]
    assert llm._fits("gemma-4-x", "a" * 50_000) and not llm._fits("gemma-4-x", "a" * 60_000) and not llm._fits("gemma-4-x", "水" * 16_000)


def test_comparing_never_makes_an_answer_disappear(made, monkeypatch):
    sheet = f"# W\n\n1. What is it?\n2. Why?\n3. How many?\n{derived.ANSWERS_MARK}\n1. A cell.\n2. Because plants glow.\n3. Seven."
    problems = [
        {"kind": "added", "excerpt": "2. Because plants glow.", "note": "Not in the lesson.", "fix": ""},  # would leave task 2 without an answer
        {"kind": "added", "excerpt": "A cell.", "note": "Not said.", "fix": ""},                          # would leave a bare number
        {"kind": "wrong_answer", "excerpt": "3. Seven.", "note": "It is eight.", "fix": "3. Eight."},
    ]
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"problems": problems})
    text, notes = derived.compare(made, "worksheet", sheet)
    assert text == sheet.replace("Seven", "Eight")
    assert [n["excerpt"] for n in notes] == ["2. Because plants glow.", "A cell."]
