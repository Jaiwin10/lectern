"""Figures: read strictly, drawn everywhere, never lost when a lesson is rewritten."""

import json
import math
from pathlib import Path

import pytest

from app import db, derived, export, figure_art, figures, llm, office, pdf, pipeline, prompts, timing
from app.pdf_media import diagram
from .figure_data import ALL, CHART, FLOW, PLOT, STEPS, TRACE

CASES = json.loads((Path(__file__).resolve().parents[2] / "frontend/src/components/figure/formula.cases.json").read_text())
LINE = "This paragraph explains the idea in enough words that a figure may be placed right after it. "


def content(*made):
    return "# T\n\n## Ideas (10 min)\n" + LINE + "\n\n" + "\n\n".join(figures.block({**figures.read(f), "label": f"Figure {n}"}) for n, f in enumerate(made, 1)) + "\n\n## End (5 min)\nDone.\n"


@pytest.mark.parametrize("text, values, want", CASES)
def test_formulas_give_what_the_browser_gives(text, values, want):
    got = figures.formula(text, set(values))(values)
    assert math.isnan(got) if want is None else got == pytest.approx(want)


@pytest.mark.parametrize("text", ["__import__('os')", "x.real", "x if x else 1", "[1,2]", "open(x)", "2x", "y+1", "", "lambda: 1", "'a'*9", "x" * 300])
def test_a_formula_is_never_code(text):
    with pytest.raises(figures.BadFigure):
        figures.formula(text, {"x"})


@pytest.mark.parametrize("kind", ALL)
def test_every_kind_is_drawn_everywhere(kind):
    figure = figures.read(ALL[kind])
    assert figures.parse(json.dumps(figure)) == figure  # what is stored reads back the same
    drawn = diagram(json.dumps(figure))
    assert drawn is not None and 30 < drawn.wrap(430, 700)[1] < 560
    png, wide, _ = office.diagram_png(json.dumps(figure))
    assert png[:4] == b"\x89PNG" and wide > 100
    assert figures.lines(figure) and all(line.strip() for line in figures.lines(figure))


@pytest.mark.parametrize("raw, why", [
    ({**PLOT, "curves": [{"name": "D", "f": "b - x"}]}, "isn't x or a slider"), ({**PLOT, "x": {"label": "Q", "min": 5, "max": 1}}, "backwards"),
    ({**PLOT, "curves": [{"name": "D", "f": "sqrt(-1-x)"}]}, "no value"), ({**PLOT, "sliders": [{"name": "a", "min": 1, "max": 3, "value": 9}]}, "outside its range"),
    ({**CHART, "labels": ["one"]}, "2 to 12"), ({**CHART, "series": [{"name": "", "values": [1]}]}, "more or fewer"), ({**STEPS, "items": STEPS["items"][:2]}, "3 to 8"),
    ({**TRACE, "frames": TRACE["frames"][:1]}, "2 to 10"), ({**FLOW, "links": [{"from": "a", "to": "z"}, {"from": "a", "to": "b"}]}, "doesn't exist"),
    ({**FLOW, "links": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}]}, "isn't connected"), ({**STEPS, "title": ""}, "title"), ({"type": "hologram", "title": "x"}, "unknown"), ([], "unknown"),
])
def test_a_figure_that_cannot_be_drawn_is_refused_with_the_reason(raw, why):
    with pytest.raises(figures.BadFigure, match=why):
        figures.read(raw)


def test_moving_a_slider_keeps_the_curve_on_the_graph():
    f = figures.read({**PLOT, "y": {"label": "J", "min": 0, "max": 10}, "points": [], "x": {"label": "t", "min": 0, "max": 5}, "curves": [{"name": "E", "f": "a*x"}], "sliders": [{"name": "a", "min": 1, "max": 4, "value": 2}]})
    assert 20 <= f["y"]["max"] <= 25 and f["y"]["min"] == 0


def test_steep_curves_and_gaps_are_drawn():
    f = figures.read({**PLOT, "y": {"label": "y"}, "sliders": [], "points": [], "curves": [{"name": "r", "f": "1/(x-5)"}]})
    assert isinstance(figure_art.art(f), figure_art.Plot) and office.diagram_png(json.dumps(f))


def test_prompts_read_figures_in_words_and_rewrites_keep_them():
    text = content(PLOT, STEPS)
    assert "```" not in figures.plain(text) and "Equilibrium: (4, 6)" in figures.plain(text) and "1. Evaporation: Heat" in figures.plain(text)
    hidden = figures.hide(text)
    assert "[[FIGURE 1: Supply, demand" in hidden and "curves" not in hidden
    assert figures.show(hidden, text) == text
    # A marker used twice or made up adds nothing, and a lost one comes back in its own section only when asked.
    assert figures.show("[[FIGURE 1]] [[FIGURE 1]] [[FIGURE 9]]", text).count("```figure") == 1
    lost = "# T\n\n## Ideas (10 min)\nNew words.\n\n## End (5 min)\nDone.\n"
    assert figures.show(lost, text) == lost
    back = figures.show(lost, text, keep=True)
    assert back.count("```figure") == 2 and back.index("Evaporation") < back.index("## End")


def test_a_figure_takes_half_a_minute_not_its_json():
    assert timing.estimate(content(PLOT))["sections"][1]["reading"] < 1


def test_every_export_has_the_figures(lesson):
    db.save_content(lesson["id"], content(*ALL.values()), "x", "ai")
    lesson = db.get_lesson(lesson["id"])
    page = export.lesson_html(lesson)
    assert page.count("<figure") == len(ALL) and page.count("data:image/png") == len(ALL) and "FIGUREMARK" not in page and "&quot;type&quot;" not in page
    assert '"type"' not in export.lesson_md(lesson) and "Figure 4. The water cycle" in export.lesson_md(lesson)
    assert pdf.build(lesson, pdf.Options("student"))[:5] == b"%PDF-"
    from docx import Document
    from io import BytesIO
    doc = Document(BytesIO(office.docx(lesson)))
    assert len(doc.inline_shapes) == len(ALL) and any(p.text.startswith("Figure 2. Supply") for p in doc.paragraphs)


def test_slides_show_a_figure_by_its_marker(lesson):
    made = {**lesson, "content": content(PLOT, STEPS)}
    raw = {"slides": [{"kind": "idea", "title": f"T{i}", "bullets": ["a"], "notes": "n", "diagram": d} for i, d in enumerate(("[[FIGURE 2]]", "[[FIGURE 2: The water cycle]]", "[[FIGURE 7]]", ""))]}
    shown = [s["diagram"] for s in derived.read_slides(raw, made)]
    assert json.loads(shown[0])["type"] == json.loads(shown[1])["type"] == "steps" and shown[2:] == ["", ""]


PLAN = {"subject": "economics", "sections": [{"title": "Ideas", "kind": "explain", "minutes": 10}, {"title": "Tasks", "kind": "practice", "minutes": 5}]}
TEXT = "# T\n\n## Ideas (10 min)\n" + LINE + "\n\n" + LINE + "For example:\n\n- one\n- two\n\n" + LINE + "\n\n## Tasks (5 min)\n" + LINE + "\n"


def drawn(monkeypatch, made, checks):
    asked = []

    def answer(system, prompt, **_):
        asked.append(prompt)
        return {"figures": made} if prompt.startswith("Design") else {"checks": checks}
    monkeypatch.setattr(llm, "complete_json", answer)
    return figures.design({"title": "T", "plan": PLAN, "language": "es", "level": ""}, TEXT), asked


def test_figures_go_after_a_finished_paragraph_of_an_explanation(monkeypatch):
    out, asked = drawn(monkeypatch, [{**PLOT, "after": 2}, {**STEPS, "after": 1}], [{"n": 1, "verdict": "ok"}, {"n": 2, "verdict": "ok"}])
    # Not between "For example:" and its list, and not among the tasks.
    assert "[[2]]" in asked[0] and "[[3]]" not in asked[0] and "SUBJECT: economics" in asked[0]
    assert "Calculated: Demand: x=0 y=14" in asked[1]
    kinds = [figures.parse(m.group(1)) for m in figures.BLOCK.finditer(out)]
    assert [(k["type"], k["label"]) for k in kinds] == [("steps", "Figura 1"), ("plot", "Figura 2")]
    assert figures.BLOCK.sub("", out).split() == TEXT.split()  # the words stay as they were checked


def test_wrong_figures_are_corrected_or_left_out(monkeypatch):
    better = {**STEPS, "title": "The corrected cycle"}
    out, _ = drawn(monkeypatch, [{**STEPS, "after": 1}, {**PLOT, "after": 2}], [{"n": 1, "verdict": "fix", "note": "n", "figure": better}, {"n": 2, "verdict": "drop"}])
    only, = [figures.parse(m.group(1)) for m in figures.BLOCK.finditer(out)]
    assert only["title"] == "The corrected cycle" and only["label"] == "Figura 1"
    broken, _ = drawn(monkeypatch, [{**STEPS, "after": 1}], [{"n": 1, "verdict": "fix", "figure": {"title": "no items"}}])
    assert broken == TEXT  # known to be wrong, so it isn't shown
    assert drawn(monkeypatch, [{**STEPS, "after": 77}, {"type": "plot", "after": 1}, "junk"], [])[0] == TEXT


def test_a_lesson_is_still_made_when_no_figure_can_be(monkeypatch):
    def fail(*a, **k):
        raise llm.LLMError("busy")
    monkeypatch.setattr(llm, "complete_json", fail)
    assert figures.design({"title": "T", "plan": PLAN}, TEXT) == TEXT


def test_an_edit_with_ai_keeps_the_figures(monkeypatch, lesson):
    db.save_content(lesson["id"], content(PLOT), "x", "ai")
    issue = {"id": "T1", "status": "open", "problem": "p", "excerpt": "", "fix": {"type": "none", "text": ""}}
    db.update_lesson(lesson["id"], qc_teaching={"issues": [issue]})
    seen = []
    monkeypatch.setattr(llm, "complete", lambda s, p, **k: (seen.append(p), "# T\n\n## Ideas (10 min)\n" + LINE * 12 + "\n\n## End (5 min)\nDone.")[1])
    pipeline.apply_issue(lesson["id"], "qc_teaching", "T1", use_ai=True)
    assert "[[FIGURE 1" in seen[0] and "curves" not in seen[0] and "```figure" in db.get_lesson(lesson["id"])["content"]
    assert "curves" not in prompts.overall_prompt({**lesson, "content": content(PLOT), "research": {}})


def test_a_tree_of_values_keeps_which_side_is_empty():
    f = figures.read(ALL["nodes"])
    assert f["nodes"] is True and isinstance(figure_art.art(f), figure_art.Nodes)
    assert figures.lines(f) == ["14: 6, 19", "6: 4, 12", "19: (empty), 23", "23: 21, (empty)"]
    outline = figures.read(ALL["tree"])
    assert outline["nodes"] is False and isinstance(figure_art.art(outline), figure_art.Tree)


@pytest.mark.parametrize("title, kind", [
    ("Three Operational Database Anomalies", "tree"), ("The Four Types of Market", "tree"), ("Kinds of Joins", "tree"),
    ("Three Steps to Third Normal Form", "steps"), ("Four Stages of Mitosis", "steps"), ("How a Vaccine Works", "steps"), ("Calculating the Entropy of Melting Ice", "steps"),
])
def test_things_side_by_side_are_not_drawn_as_steps(title, kind):
    f = figures.read({**STEPS, "loop": False, "title": title})
    assert f["type"] == kind and f["title"] == title
    if title.startswith("Three Op"):
        assert f["root"]["name"] == "Operational Database Anomalies" and len(f["root"]["kids"]) == 4


def test_a_wide_table_keeps_its_words_whole(lesson):
    import io

    import pypdfium2
    names = ["StudentID", "StudentName", "ProjectID", "ProjectName", "LeaderID", "LeaderName", "LeaderOffice", "HoursWorked"]
    row = ["S101", "Alice Chen", "P201", "Robotics", "L801", "Dr. Aris Thorne", "Room 302", "15"]
    table = "\n".join("| " + " | ".join(r) + " |" for r in (names, ["---"] * 8, row))
    db.save_content(lesson["id"], f"# T\n\n## Ideas (10 min)\nThe table:\n\n{table}\n", "x", "ai")
    doc = pypdfium2.PdfDocument(io.BytesIO(pdf.build(db.get_lesson(lesson["id"]), pdf.Options("student"))))
    text = "\n".join(page.get_textpage().get_text_bounded() for page in doc)
    assert all(word in text for word in [*names, "Robotics"])


@pytest.mark.parametrize("edition", ["teacher", "student"])
@pytest.mark.parametrize("before, after", [
    ("", "> **Teacher note:** Listen.\n\n> **Common mistake:** “It is so.” It is not."), ("> **Common mistake:** “It is so.” It is not.", ""),
    ("1. First step.\n2. Second step.", "| a | b |\n| --- | --- |\n| 1 | 2 |"), ("- A point.\n\n  More of it.", "$$x = 1$$"), ("### Part", "### Next part"), ("", ""),
])
def test_figures_never_push_a_lesson_into_the_plain_layout(lesson, edition, before, after):
    made = "\n\n".join(f"{before}\n\n{figures.block(figures.read(f))}\n\n{after}\n\n{LINE}" for f in ALL.values())
    db.save_content(lesson["id"], f"# T\n\n## Ideas (10 min)\n{LINE}\n\n{made}\n\n## More (5 min)\n{figures.block(figures.read(PLOT))}\n", "x", "ai")
    assert pdf._build(db.get_lesson(lesson["id"]), pdf.Options(edition), simple=False)[:5] == b"%PDF-"
