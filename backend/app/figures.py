"""Figures that explain the lesson: graphs with sliders, step-by-step processes, timelines, layers, trees, traces and charts.

A model chooses and fills them in from the checked text. They are data, not pictures: the browser makes them interactive
(frontend/src/components/figure/) and figure_art.py draws the same data for the PDF, Word and PowerPoint. Each is stored in the
lesson as one line of JSON in a ```figure block, so it moves, edits and versions with the text around it.
"""

from __future__ import annotations

import ast
import json
import logging
import math
import re
from typing import Any, Callable

from . import llm
from .config import settings
from .locale_data import figure_label, language, students
from .plan_prompts import DATA_RULE, subject_of

log = logging.getLogger("lectern.figures")

Figure = dict[str, Any]
BLOCK = re.compile(r"^```figure[ \t]*\n(.*?)\n```[ \t]*$", re.S | re.M)
HOLD = re.compile(r"\[\[FIGURE (\d+)[^\]\n]*\]\]")
MOST = 4


class BadFigure(ValueError):
    pass


# ---------------------------------------------------------------- formulas

_FUNCTIONS: dict[str, Callable[..., float]] = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan, "sinh": math.sinh, "cosh": math.cosh,
    "tanh": math.tanh, "exp": math.exp, "ln": math.log, "log": math.log10, "log2": math.log2, "sqrt": math.sqrt, "abs": abs, "min": min, "max": max,
}
_NUMBERS = {"pi": math.pi, "e": math.e}
_SUMS: dict[type, Callable[[float, float], float]] = {
    ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b, ast.Pow: lambda a, b: a ** b,
}


def formula(text: str, names: set[str]) -> Callable[[dict[str, float]], float]:
    """A function of the named values, from text such as a*sin(b*x)^2. Only sums and the functions above, never code.

    The browser reads the same formulas (formula.ts), and both are tested on the same cases.
    """
    try:
        tree = ast.parse(str(text).strip().replace("^", "**").replace("−", "-"), mode="eval").body
    except (SyntaxError, ValueError, MemoryError, RecursionError) as exc:
        raise BadFigure(f"the formula {text!r} can't be read") from exc
    if len(str(text)) > 200:
        raise BadFigure("a formula is too long")

    def build(node: ast.AST) -> Callable[[dict[str, float]], float]:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            number = float(node.value)
            return lambda _: number
        if isinstance(node, ast.Name):
            name = node.id
            if name in names:
                return lambda v: v[name]
            if name in _NUMBERS:
                return lambda _: _NUMBERS[name]
            raise BadFigure(f"the formula {text!r} uses {name}, which isn't x or a slider")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            inner, sign = build(node.operand), -1 if isinstance(node.op, ast.USub) else 1
            return lambda v: sign * inner(v)
        if isinstance(node, ast.BinOp) and type(node.op) in _SUMS:
            left, right, work = build(node.left), build(node.right), _SUMS[type(node.op)]
            return lambda v: work(left(v), right(v))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS and node.args and not node.keywords:
            args, call = [build(a) for a in node.args], _FUNCTIONS[node.func.id]
            return lambda v: call(*(a(v) for a in args))
        raise BadFigure(f"the formula {text!r} uses something other than sums and standard functions")

    made = build(tree)

    def value(v: dict[str, float]) -> float:
        try:
            out = made(v)
            return float(out) if isinstance(out, (int, float)) and math.isfinite(out) else math.nan
        except (ArithmeticError, ValueError, TypeError):
            return math.nan  # a gap in the curve, such as 1/x at 0

    return value


# ---------------------------------------------------------------- reading what the model wrote

def _text(value: Any, most: int, what: str = "") -> str:
    text = " ".join(re.sub(r"\s*\[[SBV]\d+\]|\*\*|`", "", str(value if value is not None else "")).split())
    if what and not text:
        raise BadFigure(f"{what} is missing")
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _number(value: Any, what: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise BadFigure(f"{what} isn't a number") from exc
    if not math.isfinite(number) or abs(number) > 1e15:
        raise BadFigure(f"{what} is out of range")
    return int(number) if number == int(number) else number


def _rows(raw: Any, least: int, most: int, what: str) -> list[dict[str, Any]]:
    rows = [r for r in raw or [] if isinstance(r, dict)] if isinstance(raw, list) else []
    if not least <= len(rows) <= most:
        raise BadFigure(f"it needs {least} to {most} {what}, not {len(rows)}")
    return rows


def _items(raw: Any, least: int, most: int) -> list[dict[str, str]]:
    return [{"name": _text(r.get("name"), 60, "a name"), "detail": _text(r.get("detail"), 260)} for r in _rows(raw, least, most, "items")]


def _plot(d: dict[str, Any]) -> Figure:
    raw_x = d["x"] if isinstance(d.get("x"), dict) else {}
    raw_y = d["y"] if isinstance(d.get("y"), dict) else {}
    x: dict[str, Any] = {"label": _text(raw_x.get("label"), 60, "the x axis label"), "min": _number(raw_x.get("min"), "x min"), "max": _number(raw_x.get("max"), "x max")}
    if x["max"] <= x["min"]:
        raise BadFigure("the x axis runs backwards")
    sliders = []
    for s in [s for s in d.get("sliders") or [] if isinstance(s, dict)][:3]:
        name = str(s.get("name") or "")
        if not re.fullmatch(r"[A-Za-z]\w{0,11}", name) or name in ("x", "e", "pi", *_FUNCTIONS):
            raise BadFigure(f"a slider can't be called {name!r}")
        low, high, value = (_number(s.get(k), f"slider {name}") for k in ("min", "max", "value"))
        if not low <= value <= high or low == high:
            raise BadFigure(f"slider {name} starts outside its range")
        sliders.append({"name": name, "label": _text(s.get("label"), 60) or name, "min": low, "max": high, "value": value})
    names = {s["name"] for s in sliders}
    start: dict[str, float] = {str(s["name"]): float(s["value"]) for s in sliders}
    curves: list[dict[str, Any]] = []
    for c in _rows(d.get("curves"), 1, 4, "curves"):
        f = formula(str(c.get("f") or ""), names | {"x"})
        at = [f({**start, "x": x["min"] + (x["max"] - x["min"]) * i / 60}) for i in range(61)]
        if sum(math.isfinite(v) for v in at) < 20:
            raise BadFigure(f"the formula {c.get('f')!r} has no value on most of the x axis")
        curves.append({"name": _text(c.get("name"), 50, "a curve's name"), "f": str(c["f"]).strip(), "_at": [v for v in at if math.isfinite(v)]})
    points: list[dict[str, Any]] = []
    for p in [p for p in d.get("points") or [] if isinstance(p, dict)][:5]:
        px, py = (formula(str(p.get(k)), names) for k in ("x", "y"))
        if math.isfinite(px(start)) and math.isfinite(py(start)):
            points.append({"name": _text(p.get("name"), 50, "a point's name"), "x": str(p["x"]), "y": str(p["y"]), "_at": py(start)})
    seen = sorted(v for c in curves for v in c.pop("_at"))
    marked = [p.pop("_at") for p in points]
    # A steep curve must not flatten the rest, so the axis follows all but its most extreme values.
    low, high = min([seen[len(seen) // 50], *marked]), max([seen[-1 - len(seen) // 50], *marked])
    try:
        low, high = _number(raw_y.get("min"), "y min"), _number(raw_y.get("max"), "y max")
    except BadFigure:
        room = (high - low or abs(high) or 1) * 0.08
        low, high = (0 if low >= 0 and low < (high - low) else float(f"{low - room:.3g}")), float(f"{high + room:.3g}")
    # Moving a slider mustn't push the curves off the graph, as far as the picture at the start stays readable.
    for s in sliders:
        for end in (s["min"], s["max"]):
            reach = [v for c in curves for i in range(31) if math.isfinite(v := formula(c["f"], names | {"x"})({**start, str(s["name"]): float(end), "x": x["min"] + (x["max"] - x["min"]) * i / 30}))]
            if high > 0 and reach:
                high = max(high, float(f"{min(max(reach) * 1.05, 2.5 * high):.3g}"))
            if low < 0 and reach:
                low = min(low, float(f"{max(min(reach) * 1.05, 2.5 * low):.3g}"))
    if high <= low or sum(low <= v <= high for v in seen) < len(seen) / 4:
        raise BadFigure("the y axis doesn't show the curves")
    return {"x": x, "y": {"label": _text(raw_y.get("label"), 60, "the y axis label"), "min": low, "max": high}, "curves": curves, "sliders": sliders, "points": points}


def _chart(d: dict[str, Any]) -> Figure:
    labels = [_text(v, 28, "a label") for v in d.get("labels") or []]
    if not 2 <= len(labels) <= 12:
        raise BadFigure("a chart needs 2 to 12 labels")
    series = []
    for s in _rows(d.get("series"), 1, 3, "series"):
        values = [_number(v, "a value") for v in s.get("values") or []]
        if len(values) != len(labels):
            raise BadFigure("a series has more or fewer values than labels")
        series.append({"name": _text(s.get("name"), 40), "values": values})
    return {"kind": "line" if d.get("kind") == "line" else "bar", "labels": labels, "series": series, "unit": _text(d.get("unit"), 50, "the unit")}


def every(part: dict[str, Any]) -> list[dict[str, Any]]:
    """A part of a tree and everything below it."""
    return [part, *(p for k in part["kids"] for p in every(k))]


def _tree(d: dict[str, Any]) -> Figure:
    count = 0

    def node(raw: Any, depth: int) -> dict[str, Any]:
        nonlocal count
        count += 1
        if not isinstance(raw, dict) or depth > 5 or count > 24:
            raise BadFigure("a tree has at most 5 levels and 24 parts")
        kids = [node(k, depth + 1) for k in raw.get("kids") or []]
        # A part without a name is an empty place, such as the missing left child of a node.
        return {"name": _text(raw.get("name"), 48, "a name" if kids or depth == 1 else ""), "detail": _text(raw.get("detail"), 220), "kids": kids}

    root = node(d.get("root"), 1)
    parts = every(root)
    if sum(1 for p in parts if p["name"]) < 3:
        raise BadFigure("a tree needs at least 3 parts")
    nodes = not any(p["detail"] for p in parts) and max(len(p["name"]) for p in parts) <= 14
    if not nodes:
        for p in parts:
            p["kids"] = [k for k in p["kids"] if k["name"]]
    return {"root": root, "nodes": nodes}


def _trace(d: dict[str, Any]) -> Figure:
    frames = []
    for f in _rows(d.get("frames"), 2, 10, "frames"):
        cells = [_text(c, 14) for c in f.get("cells") or []]
        if not 2 <= len(cells) <= 12:
            raise BadFigure("each frame needs 2 to 12 cells")
        raw: dict[str, list[int]] = {k: [int(i) for i in f.get(k) or [] if str(i).isdigit() and int(i) < len(cells)] for k in ("on", "off")}
        tags = f["tags"] if isinstance(f.get("tags"), dict) else {}
        frames.append({
            "cells": cells, "on": raw["on"], "off": [i for i in raw["off"] if i not in raw["on"]],
            "tags": {str(k): _text(v, 14) for k, v in tags.items() if str(k).isdigit() and int(k) < len(cells) and str(v).strip()}, "note": _text(f.get("note"), 200, "a frame's note"),
        })
    return {"frames": frames}


def _flow(d: dict[str, Any]) -> Figure:
    nodes = [{"id": str(n.get("id") or ""), "name": _text(n.get("name"), 60, "a name")} for n in _rows(d.get("nodes"), 3, 12, "boxes")]
    known = {n["id"] for n in nodes}
    if "" in known or len(known) != len(nodes) or not all(re.fullmatch(r"\w{1,12}", i) for i in known):
        raise BadFigure("each box needs its own short id")
    links = [{"from": str(e.get("from")), "to": str(e.get("to")), "name": _text(e.get("name"), 48)} for e in _rows(d.get("links"), 2, 18, "arrows")]
    if any(e["from"] not in known or e["to"] not in known for e in links):
        raise BadFigure("an arrow leads to a box that doesn't exist")
    if known - {e[k] for e in links for k in ("from", "to")}:
        raise BadFigure("a box isn't connected to anything")
    return {"nodes": nodes, "links": links}


_READ: dict[str, Callable[[dict[str, Any]], Figure]] = {
    "plot": _plot, "chart": _chart, "tree": _tree, "trace": _trace, "flow": _flow,
    "steps": lambda d: {"loop": d.get("loop") is True, "items": _items(d.get("items"), 3, 8)},
    "layers": lambda d: {"items": _items(d.get("items"), 3, 9)},
    "timeline": lambda d: {"items": [{"when": _text(r.get("when"), 24, "a date"), **i} for r, i in zip(_rows(d.get("items"), 3, 9, "events"), _items(d.get("items"), 3, 9))]},
}


# "Three Kinds of Anomaly" names things side by side. Numbered steps would say that one leads to the next.
_KINDS = re.compile(r"^(?:the )?(?:main |two |three |four |five |six |seven |eight |types? |kinds? |examples? |categories |forms? of )+", re.I)
_ORDER = re.compile(r"\b(?:steps?|stages?|phases?|process|procedure|sequence|order|cycle|how|from)\b", re.I)


def _side_by_side(raw: dict[str, Any]) -> dict[str, Any]:
    title = str(raw.get("title") or "")
    if raw.get("type") != "steps" or raw.get("loop") is True or not _KINDS.match(title) or _ORDER.search(title) or not isinstance(raw.get("items"), list):
        return raw
    whole = re.sub(r"^of ", "", _KINDS.sub("", title)).strip()
    return {**raw, "type": "tree", "root": {"name": whole[:1].upper() + whole[1:], "kids": raw["items"]}}


def read(raw: Any) -> Figure:
    """A figure every renderer can draw, or BadFigure with the reason."""
    if not isinstance(raw, dict) or raw.get("type") not in _READ:
        raise BadFigure("the type is unknown")
    raw = _side_by_side(raw)
    return {"type": raw["type"], "label": _text(raw.get("label"), 24), "title": _text(raw.get("title"), 110, "the title"), **_READ[raw["type"]](raw), "caption": _text(raw.get("caption"), 320), "try": _text(raw.get("try"), 220)}


def parse(source: str) -> Figure | None:
    """The figure in a block of a lesson. None if a teacher's edit broke it."""
    try:
        return read(json.loads(source))
    except ValueError:  # BadFigure and broken JSON
        return None


def block(figure: Figure) -> str:
    return "```figure\n" + json.dumps(figure, ensure_ascii=False, separators=(",", ":")).replace("```", "") + "\n```"


# ---------------------------------------------------------------- in words

def mermaid(figure: Figure) -> str:
    """A flow figure for the drawing code that flowcharts already had."""
    def quoted(text: str) -> str:
        return '"' + text.replace('"', "'") + '"'

    lines = [f"    n{n['id']}[{quoted(n['name'])}]" for n in figure["nodes"]]
    lines += [f"    n{e['from']} -->{'|' + quoted(e['name']) + '|' if e['name'] else ''} n{e['to']}" for e in figure["links"]]
    return "flowchart TD\n" + "\n".join(lines)


def lines(f: Figure) -> list[str]:
    """What a figure says, for readers and programs that can't see it."""
    def named(i: dict[str, Any]) -> str:
        return f"{i['name']}: {i['detail']}" if i.get("detail") else i["name"]

    kind = f["type"]
    if kind == "plot":
        said = [f"{c['name']}: y = {c['f']}" for c in f["curves"]] + [f"{s['label']}: {s['name']} = {s['value']}, from {s['min']} to {s['max']}" for s in f["sliders"]]
        start = {s["name"]: s["value"] for s in f["sliders"]}
        said += [f"{p['name']}: ({formula(p['x'], set(start))(start):.4g}, {formula(p['y'], set(start))(start):.4g})" for p in f["points"]]
        return [f"Horizontal axis: {f['x']['label']}. Vertical axis: {f['y']['label']}.", *said]
    if kind == "chart":
        return [f"{s['name'] or f['unit']}: " + ", ".join(f"{n} {v}" for n, v in zip(f["labels"], s["values"])) + f" ({f['unit']})" for s in f["series"]]
    if kind == "timeline":
        return [f"{i['when']}: {named(i)}" for i in f["items"]]
    if kind == "trace":
        return [f"{n}. [{', '.join(r['cells'])}] {r['note']}" for n, r in enumerate(f["frames"], 1)]
    if kind == "flow":
        name = {n["id"]: n["name"] for n in f["nodes"]}
        return [f"{name[e['from']]} → {name[e['to']]}" + (f" ({e['name']})" if e["name"] else "") for e in f["links"]]
    if kind == "tree":
        def walk(n: dict[str, Any], depth: int) -> list[str]:
            return ["  " * depth + named(n)] + [t for k in n["kids"] if k["name"] for t in walk(k, depth + 1)]
        if f.get("nodes"):  # indents are lost in a list, so each line says what hangs under what
            return [f"{p['name']}: " + ", ".join(k["name"] or "(empty)" for k in p["kids"]) for p in every(f["root"]) if p["kids"]]
        return walk(f["root"], 0)
    return [f"{n}. {named(i)}" for n, i in enumerate(f["items"], 1)]


def heading(f: Figure) -> str:
    return f"{f['label']}. {f['title']}" if f["label"] else f["title"]


def plain(text: str) -> str:
    """A lesson with each figure written out in words, for prompts that read it and for plain Markdown."""
    def said(m: re.Match[str]) -> str:
        f = parse(m.group(1))
        return "" if f is None else "\n".join([f"**{heading(f)}**", "", *(f"- {line.strip()}" for line in lines(f)), *(["", f["caption"]] if f["caption"] else [])])

    return BLOCK.sub(said, text)


def hide(text: str) -> str:
    """A lesson with a short marker in place of each figure, for prompts that write it again."""
    numbers = iter(range(1, 1000))

    def mark(m: re.Match[str]) -> str:
        f = parse(m.group(1))
        return f"[[FIGURE {next(numbers)}{': ' + f['title'].replace(']', ')') if f else ''}]]"

    return BLOCK.sub(mark, text)


def show(text: str, original: str, keep: bool = False) -> str:
    """Put the original's figures back where their markers are. With `keep`, one whose marker was lost returns to its section."""
    blocks = [m.group(0) for m in BLOCK.finditer(original)]
    used: set[int] = set()

    def back(m: re.Match[str]) -> str:
        n = int(m.group(1))
        if not 1 <= n <= len(blocks) or n in used:
            return ""
        used.add(n)
        return f"\n\n{blocks[n - 1]}\n\n"

    out = re.sub(r"\n{3,}", "\n\n", HOLD.sub(back, text))
    for n, was in enumerate(blocks, 1):
        if keep and n not in used:
            heads = re.findall(r"^## .+$", original[: original.find(was)], re.M)
            at = out.find(heads[-1] + "\n") if heads else -1
            end = out.find("\n## ", at + 1) if at >= 0 else -1
            out = f"{out[:end].rstrip()}\n\n{was}\n{out[end:]}" if end > 0 else f"{out.rstrip()}\n\n{was}\n"
    return out


# ---------------------------------------------------------------- designing them

SYSTEM = f"""You design figures for textbooks. Each of yours makes one idea of the text clear at a glance, is exactly right in every
label, number and arrow, and shows something words alone explain badly. {DATA_RULE}"""

DESIGN = """Design the figures for this lesson: 2 to 4, as many as really help. Each goes beside the paragraph it explains.

LESSON: {title}
SUBJECT: {subject}
STUDENTS: {students}
LANGUAGE OF EVERY WORD IN THE FIGURES: {language}

THE LESSON, with the places where a figure may go marked as [[1]], [[2]] and so on:
<<<LESSON
{lesson}
LESSON>>>

Choose the kinds an expert teacher of this subject would draw on the board for exactly this topic. At least two different kinds if you make
more than one. Students can work with each on a screen, and it is also printed. The kinds:

- "plot": curves from formulas, with sliders students move. For any relationship between quantities: functions, motion, growth, waves, supply and
  demand, probability, rates. {{"type": "plot", "x": {{"label": "Quantity (units)", "min": 0, "max": 10}}, "y": {{"label": "Price (dollars)"}},
  "curves": [{{"name": "Demand", "f": "a - 2*x"}}, {{"name": "Supply", "f": "2 + x"}}], "sliders": [{{"name": "a", "label": "Highest price buyers pay", "min": 8, "max": 20,
  "value": 14}}], "points": [{{"name": "Equilibrium", "x": "(a-2)/3", "y": "2 + (a-2)/3"}}]}}. A formula uses x, slider names, numbers, + - * / ^ ( ), sin cos tan exp ln log
  sqrt abs, pi and e. Always write * for times. 1 or 2 sliders for what students should explore. Points follow the sliders.
- "chart": numbers in the lesson text that are themselves what students must learn from, never the sample data of an example. {{"type": "chart", "kind": "bar" or "line", "labels": ["A", "B"], "series": [{{"name": "...", "values": [3, 5]}}], "unit": "kg per year"}}
- "steps": a process, method or cause-and-effect chain students walk through, each item happening after and because of the one before. Kinds,
  types, examples or properties are not steps; use a "tree" for them. {{"type": "steps", "loop": false, "items": [{{"name": "Short name", "detail": "One full
  sentence on what happens and why"}}]}}, 3 to 8 items. "loop": true only for a real cycle, whose last step leads back to the first.
- "timeline": dated events. {{"type": "timeline", "items": [{{"when": "1789", "name": "...", "detail": "..."}}]}}
  Use one whenever the lesson gives three or more dates, as in history, law or the story of a discovery.
- "layers": things stacked on, built on or inside one another, from top to bottom. {{"type": "layers", "items": [{{"name": "...", "detail": "..."}}]}}
- "tree": a classification, hierarchy or whole and parts. {{"type": "tree", "root": {{"name": "...", "detail": "...", "kids": [{{"name": "...", "detail": "...", "kids": []}}]}}}}, at most 3 levels.
  Leave out every "detail" and keep names under 14 characters to draw circles joined by lines, up to 5 levels: a binary search tree with its values, a family
  tree, a syntax tree, a probability tree. Kids are drawn left to right. {{"name": ""}} keeps the place of a missing left or right child.
- "trace": a row of cells that changes from frame to frame: an array while an algorithm runs, a tape, a sentence being analysed, a strand of DNA. {{"type": "trace",
  "frames": [{{"cells": ["2", "5", "8"], "on": [1], "off": [0], "tags": {{"0": "low", "1": "mid"}}, "note": "What happens in this frame and why"}}]}}. "on" are the cells in use now, "off" the
  ones ruled out or finished, counted from 0. Show every step of one full run with real values.
- "flow": boxes joined by arrows, for decisions, dependencies, structures with several paths. {{"type": "flow", "nodes": [{{"id": "a", "name": "..."}}], "links": [{{"from": "a", "to": "b",
  "name": "label or empty"}}]}}, 3 to 10 boxes.

Every figure also has:
- "after": the number of the place where it goes. Different places, in the sections that explain or work an example, never in an exercise's answers.
- "title": what it shows, as a caption in a textbook, at most 12 words.
- "caption": one or two full sentences that tell students what to notice. It is also printed, so it never mentions sliders, buttons or a screen.
- "try": only for a plot with sliders, one sentence that tells students what to change and what to watch. Otherwise "".

Rules:
- Show only what the lesson says or what follows from it by correct calculation. No new facts, names or dates. Use the lesson's own example and values.
- Be exact about what acts on what, in which order, and which part belongs to which whole. Follow each arrow and say the sentence it makes: it must be true.
- Show the whole of it: a process with every input and output the lesson names, a cycle with all its stages.
- Names are 1 to 5 words; details are full sentences that add the how or the why, not the name again. Write naturally and correctly in {language}.
- A plot's axes start and end where the values make sense: no negative prices, lengths or times unless the lesson has them.
- No Markdown, no LaTeX and no citations inside a figure. Write H₂O, x² or → directly.
- Leave out a figure rather than draw one that is decorative, obvious or doubtful.

Return JSON only: {{"figures": [{{"after": 3, "title": "...", "caption": "...", "try": "", "type": "...", ...}}]}}"""

CHECK = """Check these figures, made for a lesson, before students see them. You did not make them.

LESSON: {title}
SUBJECT: {subject}

THE LESSON:
<<<LESSON
{lesson}
LESSON>>>

THE FIGURES:
{figures}

For each figure, go through every label, number, step, arrow and formula in turn and ask whether it is true in this subject and agrees with the lesson.
Say each arrow or step as a sentence. Work each formula out at two values of x, compare them with what the lesson says, and check that each marked
point lies where its name says. In a trace, run the method yourself from the first frame. Check that "steps" really follow one another (drop a list of types or examples drawn as steps), that the order is right, that nothing is attributed
to the wrong part, and that the caption matches what is drawn. Then give a "verdict":
- "ok": everything is right and it helps.
- "fix": something is wrong, missing or oddly worded and can be put right. Give the whole corrected figure in "figure", with the same fields and the same type.
- "drop": wrong in a way that can't be repaired, or beside the point: a student who understood the figure would know nothing more about {title}. A chart
  of numbers that only happen to be in an example, such as the hours in a table that is being normalized, is beside the point.

Return JSON only: {{"checks": [{{"n": 1, "verdict": "ok", "note": "", "figure": null}}]}}"""


def places(text: str, kinds: dict[str, str]) -> tuple[str, list[int]]:
    """The lesson with numbered marks after the paragraphs a figure may follow, and where each mark is."""
    from .timing import bare

    spots: list[int] = []
    out, at, kind, code = "", 0, "", False
    for m in re.finditer(r"[^\n]*(?:\n|\Z)", text):
        line = m.group(0)
        if not line:
            break
        stripped = line.strip()
        if stripped.startswith("```"):
            code = not code
        head = None if code else re.match(r"##\s+(?!#)(.+)", line)
        if head:
            kind = kinds.get(bare(head.group(1)).casefold(), "")
        out += line
        at = m.end()
        prose = len(stripped) > 80 and not re.match(r"[#>|`!*_\-\d$]|\[\[", stripped.replace("**", ""))
        following = text[at:at + 400].lstrip("\n")
        # Never between a sentence and the list, table or equation it introduces.
        if prose and not code and kind in ("hook", "explain", "example") and not stripped.endswith((":", "：")) and not re.match(r"\$\$|\|", following):
            spots.append(at)
            out = out.rstrip("\n") + f"\n[[{len(spots)}]]\n"
    return out, spots


def design(lesson: dict[str, Any], text: str) -> str:
    """The lesson with its figures. A lesson without any is still a lesson, so no failure here stops it."""
    from .timing import kinds_from

    marked, spots = places(text, kinds_from(lesson.get("plan")))
    if not spots:
        return text
    said = {"title": lesson["title"], "subject": subject_of(lesson.get("plan") or {}, lesson), "students": students(lesson), "language": language(lesson)["name"]}
    try:
        data = llm.complete_json(SYSTEM, DESIGN.format(**said, lesson=marked), model=settings.llm_model, temperature=0.3, reason=True, list_key="figures")
    except llm.AllowanceUsed:
        raise
    except llm.LLMError as exc:
        log.warning("no figures for this lesson: %s", exc)
        return text
    made: dict[int, Figure] = {}
    for raw in [f for f in data.get("figures") or [] if isinstance(f, dict)][: MOST + 2]:
        try:
            after = int(raw.get("after") or 0)
            if not 1 <= after <= len(spots) or after in made:
                raise BadFigure("its place doesn't exist or is taken")
            made[after] = read(raw)
        except (BadFigure, TypeError, ValueError) as exc:
            log.warning("left out a figure (%s): %s", raw.get("title"), exc)
    chosen = checked(said, text, [made[k] for k in sorted(made)][:MOST])
    word = figure_label(lesson)
    for n, (after, figure) in reversed(list(enumerate([(k, f) for k, f in zip(sorted(made), chosen) if f], 1))):
        at = spots[after - 1]
        text = f"{text[:at].rstrip()}\n\n{block({**figure, 'label': word.format(n=n)})}\n\n{text[at:].lstrip()}"
    return text


def checked(said: dict[str, str], text: str, made: list[Figure]) -> list[Figure | None]:
    """A second model goes through every label and arrow. What it can't repair is left out."""
    if not made:
        return []
    listing = "\n\n".join(f"FIGURE {n}\n{json.dumps(f, ensure_ascii=False)}\nIn words:\n" + "\n".join(lines(f)) + _sample(f) for n, f in enumerate(made, 1))
    try:
        data = llm.complete_json(
            SYSTEM, CHECK.format(title=said["title"], subject=said["subject"], lesson=text, figures=listing), model=settings.qc_model, temperature=0.1, reason=True, list_key="checks")
    except llm.AllowanceUsed:
        raise
    except llm.LLMError as exc:
        log.warning("the figures couldn't be checked, so they are left out: %s", exc)
        return [None] * len(made)
    found = {str(c.get("n")): c for c in data.get("checks") or [] if isinstance(c, dict)}
    out: list[Figure | None] = []
    for n, f in enumerate(made, 1):
        c = found.get(str(n), {})
        if c.get("verdict") == "drop":
            log.info("dropped a figure (%s): %s", f["title"], c.get("note"))
            out.append(None)
        elif c.get("verdict") == "fix":
            log.info("corrected a figure (%s): %s", f["title"], c.get("note"))
            try:
                better = read({**(c["figure"] if isinstance(c.get("figure"), dict) else {}), "type": f["type"]})
                out.append(better)
            except BadFigure:
                out.append(None)  # known to be wrong, and the repair can't be drawn
        else:
            out.append(f)
    return out


def _sample(f: Figure) -> str:
    """Values worked out by code, so the checker compares numbers instead of guessing them."""
    if f["type"] != "plot":
        return ""
    start = {s["name"]: s["value"] for s in f["sliders"]}
    at = [f["x"]["min"] + (f["x"]["max"] - f["x"]["min"]) * i / 4 for i in range(5)]
    return "\nCalculated: " + "; ".join(
        f"{c['name']}: " + ", ".join(f"x={x:g} y={formula(c['f'], set(start) | {'x'})({**start, 'x': x}):.4g}" for x in at) for c in f["curves"])
