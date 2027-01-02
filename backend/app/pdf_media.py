"""Equations, diagrams and pictures for PDFs."""

from __future__ import annotations

import base64
import math
import re
from collections import OrderedDict
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache
from io import BytesIO
from urllib.parse import urlparse

import httpx
import numpy as np
from PIL import Image as Pil
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Flowable

from . import figure_art, figures
from .pdf_para import Para, line_of_text, mirrored, text_width
from .pdf_text import BOLD, SANS, fonts, tidy

RED, INK, SOFT, TINT, EDGE = HexColor("#8a0b1f"), HexColor("#1b0c0f"), HexColor("#64505a"), HexColor("#fbe7e4"), HexColor("#c98d90")

# ---------------------------------------------------------------- equations

DPI = 432  # six times print points, so equations stay sharp


# LaTeX the renderer doesn't know, in words it does. Without these, x \le 5 was printed as code.
_SAME = {
    "le": r"\leq", "ge": r"\geq", "lt": "<", "gt": ">", "gets": r"\leftarrow", "implies": r"\Rightarrow", "impliedby": r"\Leftarrow", "iff": r"\Leftrightarrow",
    "land": r"\wedge", "lor": r"\vee", "lnot": r"\neg", "lvert": "|", "rvert": "|", "lVert": r"\|", "rVert": r"\|", "coloneqq": ":=",
    "limits": "", "nolimits": "", "displaystyle": "", "textstyle": "", "scriptstyle": "", "bmod": r"\ \mathrm{mod}\ ", "xrightarrow": r"\rightarrow",
}
_ARG = r"\{((?:[^{}]|\{[^{}]*\})*)\}"
_TABLES = {"pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "vmatrix": ("|", "|"), "matrix": ("", ""), "cases": (r"\{", "")}


def one_line(latex: str) -> str:
    """Matrices and cases written in a line, rows apart by semicolons, because the renderer sets single lines only."""
    def line(m: re.Match[str]) -> str:
        opening, closing = _TABLES[m.group(1)]
        between = r",\ " if m.group(1) == "cases" else r"\ \ "
        rows = [between.join(cell.strip() for cell in row.split("&")) for row in re.split(r"\\\\(?:\[[^\]]*\])?", m.group(2)) if row.strip()]
        return opening + r" ;\ \ ".join(rows) + closing

    return re.sub(r"\\begin\{(" + "|".join(_TABLES) + r")\}(.*?)\\end\{\1\}", line, latex, flags=re.S)


def _plain_latex(latex: str) -> str:
    latex = one_line(latex)
    latex = re.sub(r"\\pmod\s*" + _ARG, r"\\ (\\mathrm{mod}\\ \1)", latex)
    latex = re.sub(r"\\(?:boxed|cancel|underbrace|overbrace|color\{\w+\})\s*" + _ARG, r"{\1}", re.sub(r"\\color\{\w+\}(?!\{)", "", latex))
    latex = re.sub(r"\\[dt]?binom", r"\\binom", latex).replace(r"\stackrel", r"\overset").replace(r"\operatorname*", r"\operatorname")
    latex = re.sub(r"\\text(bf|it)" + _ARG, lambda m: r"\math" + m.group(1) + "{" + m.group(2).replace(" ", r"\ ") + "}", latex)
    latex = re.sub(r"\\(" + "|".join(_SAME) + r")(?![a-zA-Z])", lambda m: _SAME[m.group(1)] + " ", latex)
    latex = re.sub(r"\\(?:begin|end)\{(?:aligned|align\*?|gathered|equation\*?|split)\}", "", latex)
    latex = latex.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac").replace(r"\,", r"\ ").replace(r"\!", "").replace("&", "")
    latex = re.sub(r"\\frac\s*(\w)\s*(\w)", r"\\frac{\1}{\2}", latex)
    latex = re.sub(r"\\(?:text|mathrm|textrm)\{([^{}]*)\}", lambda m: r"\mathrm{" + m.group(1).replace(" ", r"\ ") + "}", latex)
    latex = re.sub(r"\\ce\{([^{}]*)\}", lambda m: r"\mathrm{" + re.sub(r"(?<=[A-Za-z)])(\d+)", r"_{\1}", m.group(1)).replace("->", r"\rightarrow ") + "}", latex)
    latex = re.sub(r"\\(?:[bB]ig{1,2}|[bB]igg)[lrm]?(?=[\\()\[\]|{}./])", "", latex)  # sized brackets, which the renderer doesn't know
    return latex.strip()


@lru_cache(maxsize=512)
def equation(latex: str, size: float, colour: tuple[int, int, int] = (27, 12, 15)) -> tuple[bytes, float, float, float] | None:
    """(PNG, width, height, depth below the baseline) in points, or None if it can't be set."""
    from matplotlib.font_manager import FontProperties  # slow to import, so only when a lesson has equations
    from matplotlib.mathtext import MathTextParser

    try:
        r = MathTextParser("agg").parse(f"${_plain_latex(latex)}$", DPI, FontProperties(family="DejaVu Sans", size=size))
        ink = np.asarray(r.image)
    except Exception:  # matplotlib raises several kinds of error for LaTeX it doesn't know
        return None
    if not ink.size:
        return None
    rgba = np.zeros((*ink.shape, 4), np.uint8)
    rgba[..., :3], rgba[..., 3] = colour, ink
    out = BytesIO()
    Pil.fromarray(rgba, "RGBA").save(out, "PNG")
    k = 72 / DPI
    return out.getvalue(), ink.shape[1] * k, ink.shape[0] * k, float(r.depth) * k


# The ink and the room of the paragraph being set, so a formula is white in a red heading and never runs off the page.
_around: ContextVar[tuple[tuple[int, int, int], float]] = ContextVar("lectern_maths", default=((27, 12, 15), 340.0))


def setting(colour: tuple[int, int, int], most: float) -> None:
    _around.set((colour, most))


def inline_equation(latex: str, size: float, bold: bool = False) -> str:
    colour, most = _around.get()
    made = equation(latex, size * 0.93, colour)
    if made is None:
        return fonts(latex, bold)
    png, w, h, depth = made
    k = min(1.0, max(most, 24) / w)
    w, h, depth = w * k, h * k, depth * k
    return f'<img src="data:image/png;base64,{base64.b64encode(png).decode()}" width="{w:.2f}" height="{h:.2f}" valign="{-depth:.2f}"/>'


class Equation(Flowable):
    """One displayed equation, shrunk if the column is too narrow."""

    def __init__(self, latex: str) -> None:
        super().__init__()
        self.lines = [line for part in re.split(r"\\\\", one_line(latex)) if (line := part.strip())]
        self.made = [equation(line, 14) for line in self.lines]

    def getSpaceBefore(self) -> float:
        return 6

    def getSpaceAfter(self) -> float:
        return 11

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        self.k = min(1.0, w / max((m[1] for m in self.made if m), default=1))
        return w, sum((m[2] * self.k if m else 16) + 7 for m in self.made)

    def draw(self) -> None:
        y = sum((m[2] * self.k if m else 16) + 7 for m in self.made)
        for m, line in zip(self.made, self.lines):
            if m:
                y -= m[2] * self.k + 7
                self.canv.drawImage(ImageReader(BytesIO(m[0])), self.w - m[1] * self.k if mirrored() else 0, y + 3, m[1] * self.k, m[2] * self.k, mask="auto")
            else:
                y -= 23
                p = Para(fonts(line), ParagraphStyle("raw", fontName=SANS, fontSize=11, leading=14))
                p.wrap(self.w, 40)
                p.drawOn(self.canv, 0, y + 4)


# ---------------------------------------------------------------- pictures

HOSTS = {"upload.wikimedia.org"}
_pictures: OrderedDict[str, bytes | None] = OrderedDict()


def fetch(url: str) -> bytes | None:
    """A picture's bytes. Only Wikimedia's image server is ever contacted."""
    if urlparse(url).scheme != "https" or urlparse(url).hostname not in HOSTS:
        return None
    if url not in _pictures:
        try:
            r = httpx.get(url, timeout=6, follow_redirects=False, headers={"User-Agent": "Lectern/1.0 (lesson PDF)"})
            _pictures[url] = r.content if r.status_code == 200 and len(r.content) < 8_000_000 else None
        except httpx.HTTPError:
            return None  # not remembered, so the next PDF tries again
        while len(_pictures) > 24:
            _pictures.popitem(last=False)
    return _pictures[url]


class Picture(Flowable):
    def __init__(self, data: bytes, most: float = 270) -> None:
        super().__init__()
        img = Pil.open(BytesIO(data))
        img.load()
        self.img, self.ratio, self.most = img.convert("RGBA"), img.height / img.width, most

    def getSpaceBefore(self) -> float:
        return 6

    def getSpaceAfter(self) -> float:
        return 6

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.dw = min(w, self.most / self.ratio)
        return w, self.dw * self.ratio

    def draw(self) -> None:
        c, h = self.canv, self.dw * self.ratio
        flat = Pil.new("RGB", self.img.size, "white")
        flat.paste(self.img, mask=self.img.getchannel("A"))
        c.saveState()
        p = c.beginPath()
        p.roundRect(0, 0, self.dw, h, 11)
        c.clipPath(p, stroke=0)
        c.drawImage(ImageReader(flat), 0, 0, self.dw, h)
        c.restoreState()


# ---------------------------------------------------------------- diagrams

@dataclass
class Graph:
    names: dict[str, str] = field(default_factory=dict)
    edges: list[tuple[str, str, str]] = field(default_factory=list)


_SHAPE = r"(?:\(\[(?P<a>.+?)\]\)|\[\[(?P<b>.+?)\]\]|\(\((?P<c>.+?)\)\)|\{\{(?P<d>.+?)\}\}|\[(?P<e>.+?)\]|\((?P<f>.+?)\)|\{(?P<g>.+?)\}|>(?P<h>.+?)\])"
_NODE = re.compile(rf"\s*(?P<id>[\w-]+?)\s*(?:{_SHAPE})?(?::::\w+)?\s*$")
_LINK = re.compile(r"\s*(?:--\s*(?!>|-)(?P<t1>[^-|>]+?)\s*-->|==\s*(?!>|=)(?P<t2>[^=|>]+?)\s*==>|-\.\s*(?P<t3>[^.|>]+?)\s*\.->|<?(?:-{2,}|={2,}|-\.+-)[>xo]?)(?:\s*\|(?P<t4>[^|]*)\|)?\s*")


def _clean(label: str) -> str:
    label = re.sub(r"<br\s*/?>", " ", label.strip().strip("\"'"))
    return re.sub(r"\s+", " ", re.sub(r"</?\w+>|#quot;", "", label)).strip()


def _outside_quotes(text: str) -> list[str]:
    """Split a flowchart line into nodes and links, ignoring arrows inside quoted labels."""
    held: list[str] = []
    text = re.sub(r'"[^"]*"', lambda m: held.append(m.group()) or f"\x00{len(held) - 1}\x00", text)
    parts: list[str] = []
    at = 0
    for m in _LINK.finditer(text):
        parts += [text[at : m.start()], next((m.group(k) for k in ("t1", "t2", "t3", "t4") if m.group(k)), "")]
        at = m.end()
    parts.append(text[at:])
    return [re.sub(r"\x00(\d+)\x00", lambda m: held[int(m.group(1))], p) for p in parts]


def read_flow(source: str) -> Graph | None:
    g = Graph()
    for raw in re.split(r"[\n;]", source):
        line = raw.split("%%")[0].strip()
        if not line or re.match(r"(flowchart|graph|subgraph|end|direction|style|classDef|class|click|linkStyle)\b", line):
            continue
        parts = _outside_quotes(line)
        groups = []
        for chunk in parts[0::2]:
            ids = []
            for one in re.split(r"\s&\s", chunk):
                m = _NODE.match(one)
                if not m:
                    return None
                label = next((m.group(k) for k in "abcdefgh" if m.group(k)), None)
                if label or m["id"] not in g.names:
                    g.names[m["id"]] = _clean(label or m["id"])
                ids.append(m["id"])
            groups.append(ids)
        for i, label in enumerate(parts[1::2]):
            g.edges += [(a, b, _clean(label)) for a in groups[i] for b in groups[i + 1]]
    return g if g.edges and len(g.names) <= 24 else None


def read_state(source: str) -> Graph | None:
    g = Graph()
    for raw in source.split("\n")[1:]:
        line = raw.strip()
        named = re.match(r'state\s+"(.+?)"\s+as\s+(\w+)', line)
        edge = re.match(r"(\[\*\]|\w+)\s*-->\s*(\[\*\]|\w+)\s*(?::\s*(.+))?$", line)
        note = re.match(r"(\w+)\s*:\s*(.+)$", line)
        if named:
            g.names[named[2]] = _clean(named[1])
        elif edge:
            if "[*]" in edge.groups()[:2]:
                continue
            for k in edge.groups()[:2]:
                g.names.setdefault(k, k)
            g.edges.append((edge[1], edge[2], _clean(edge[3] or "")))
        elif note:
            g.names[note[1]] = _clean(note[2])
    return g if g.edges and len(g.names) <= 24 else None


def _layers(g: Graph) -> tuple[list[list[str]], set[int]]:
    """Longest-path layers. Returns the edges that point backwards, which close a cycle."""
    out: dict[str, list[tuple[str, int]]] = {n: [] for n in g.names}
    for i, (a, b, _) in enumerate(g.edges):
        out[a].append((b, i))
    back: set[int] = set()
    seen: dict[str, int] = {}

    def visit(n: str) -> None:
        seen[n] = 1
        for m, i in out[n]:
            if seen.get(m) == 1:
                back.add(i)
            elif m not in seen:
                visit(m)
        seen[n] = 2

    into = {b for _, b, _ in g.edges}
    for n in [n for n in g.names if n not in into] + list(g.names):
        if n not in seen:
            visit(n)
    depth = dict.fromkeys(g.names, 0)
    for _ in g.names:
        for i, (a, b, _l) in enumerate(g.edges):
            if i not in back and a != b:
                depth[b] = max(depth[b], depth[a] + 1)
    rows: list[list[str]] = [[] for _ in range(max(depth.values()) + 1)]
    for n in g.names:
        rows[depth[n]].append(n)
    # One pass of the usual trick: order each row by where its parents sit.
    for r in range(1, len(rows)):
        spot = {n: i / max(1, len(rows[r - 1]) - 1) for i, n in enumerate(rows[r - 1])}
        rows[r].sort(key=lambda n: np.mean([spot[a] for a, b, _l in g.edges if b == n and a in spot] or [0.5]))
    return rows, back


class Flow(Flowable):
    """A flowchart or state diagram, top to bottom, in Lectern's shapes."""

    GAP, SIDE = 34, 12

    def __init__(self, g: Graph) -> None:
        super().__init__()
        self.g = g
        self.rows, self.back = _layers(g)

    def getSpaceBefore(self) -> float:
        return 8

    def getSpaceAfter(self) -> float:
        return 14

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        room = w - (26 if self.back else 0)
        self.box: dict[str, tuple[float, float, float, float]] = {}
        self.text: dict[str, Para] = {}
        heights = []
        for row in self.rows:
            bw = min(190.0, (room - self.SIDE * (len(row) - 1)) / len(row))
            size = 10.5 if bw > 90 else 8.8
            tall = 0.0
            for n in row:
                p = Para(fonts(tidy(self.g.names[n]), True), ParagraphStyle("n", fontName=BOLD, fontSize=size, leading=size * 1.22, textColor=INK, alignment=1))
                tall = max(tall, p.wrap(bw - 20, 1000)[1])
                self.text[n] = p
            heights.append((bw, tall + 17))
        total = sum(b for _, b in heights) + self.GAP * (len(heights) - 1)
        y = total
        for row, (bw, bh) in zip(self.rows, heights):
            x = (room - (bw * len(row) + self.SIDE * (len(row) - 1))) / 2
            for n in row:
                self.box[n] = (x, y - bh, bw, bh)
                x += bw + self.SIDE
            y -= bh + self.GAP
        self.h = total
        return w, total

    def _arrow(self, x: float, y: float, angle: float) -> None:
        c = self.canv
        p = c.beginPath()
        p.moveTo(x, y)
        for turn in (2.75, -2.75):
            p.lineTo(x + 6.5 * math.cos(angle + turn), y + 6.5 * math.sin(angle + turn))
        p.close()
        c.drawPath(p, stroke=0, fill=1)

    def draw(self) -> None:
        c = self.canv
        c.setStrokeColor(EDGE)
        c.setFillColor(RED)
        c.setLineWidth(1.3)
        labels = []
        for i, (a, b, label) in enumerate(self.g.edges):
            ax, ay, aw, ah = self.box[a]
            bx, by, bw, bh = self.box[b]
            if i in self.back or a == b:
                x = self.w - 8
                y0, y1 = ay + ah / 2, by + bh / 2 - (6 if a == b else 0)
                p = c.beginPath()
                p.moveTo(ax + aw, y0)
                p.curveTo(x, y0, x, y0, x, y0 + (10 if y1 > y0 else -10))
                p.lineTo(x, y1 - (10 if y1 > y0 else -10))
                p.curveTo(x, y1, x, y1, bx + bw + 6, y1)
                c.drawPath(p)
                self._arrow(bx + bw + 1, y1, math.pi)
                spot = (x - 4, (y0 + y1) / 2)
            else:
                x0, y0, x1, y1 = ax + aw / 2, ay, bx + bw / 2, by + bh
                bend = (y0 - y1) * 0.5
                p = c.beginPath()
                p.moveTo(x0, y0)
                p.curveTo(x0, y0 - bend, x1, y1 + bend, x1, y1 + 5)
                c.drawPath(p)
                self._arrow(x1, y1 + 0.5, -math.pi / 2)
                spot = ((x0 + x1) / 2, (y0 + y1) / 2)
            if label:
                labels.append((label, spot))
        for n, (x, y, w, h) in self.box.items():
            first = n in self.rows[0]
            c.setFillColor(RED if first else TINT)
            c.roundRect(x, y, w, h, min(h / 2, 15), stroke=0, fill=1)
            p = self.text[n]
            if first:
                p.style.textColor = white
                p = Para(fonts(tidy(self.g.names[n]), True), p.style)
                p.wrap(w - 20, 1000)
            p.drawOn(c, x + 10, y + (h - p.height) / 2 + 0.6)
        for label, (x, y) in labels:
            p = Para(fonts(tidy(label)), ParagraphStyle("l", fontName=SANS, fontSize=8.4, leading=10, textColor=SOFT, alignment=1))
            wide = min(110.0, text_width(label, 8.4) + 9)
            _, h = p.wrap(wide, 100)
            x = min(max(x - wide / 2, 0), self.w - wide)
            c.setFillColor(white)
            c.roundRect(x, y - h / 2 - 1, wide, h + 3, 5, stroke=0, fill=1)
            p.drawOn(c, x, y - h / 2 + 0.5)


class Sequence(Flowable):
    """Who sends what to whom, in order."""

    def __init__(self, people: dict[str, str], steps: list[tuple[str, str, str]]) -> None:
        super().__init__()
        self.people, self.steps = people, steps

    def getSpaceBefore(self) -> float:
        return 8

    def getSpaceAfter(self) -> float:
        return 14

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        self.lane = w / len(self.people)
        self.text = []
        tall = 0.0
        for a, b, text in self.steps:
            ia, ib = (list(self.people).index(k) for k in (a, b))
            p = Para(fonts(tidy(text)), ParagraphStyle("m", fontName=SANS, fontSize=9.4, leading=11.6, textColor=INK, alignment=1))
            ph = p.wrap(max(self.lane * 0.9, abs(ia - ib) * self.lane - 14), 400)[1]
            self.text.append((ia, ib, p, ph))
            tall += ph + 17
        self.h = tall + 40
        return w, self.h

    def draw(self) -> None:
        c = self.canv
        mid = [self.lane * (i + 0.5) for i in range(len(self.people))]
        c.setStrokeColor(EDGE)
        c.setDash(2, 3)
        for x in mid:
            c.line(x, 0, x, self.h - 26)
        c.setDash()
        for x, name in zip(mid, self.people.values()):
            wide = min(self.lane - 8, text_width(name, 10.5, True) + 26)
            c.setFillColor(RED)
            c.roundRect(x - wide / 2, self.h - 26, wide, 26, 13, stroke=0, fill=1)
            c.setFillColor(white)
            size = min(10.5, 10.5 * (wide - 12) / max(1, text_width(name, 10.5, True)))
            line_of_text(c, name, x, self.h - 26 + 13 - size * 0.34, size, white, "center", True)
        y = self.h - 40
        c.setLineWidth(1.3)
        for ia, ib, p, ph in self.text:
            y -= ph
            left = (mid[ia] + mid[ib]) / 2 - p.width / 2
            c.setFillColor(white)
            c.rect(left, y - 1, p.width, ph + 2, stroke=0, fill=1)
            p.drawOn(c, left, y)
            y -= 6
            c.setStrokeColor(RED)
            c.setFillColor(RED)
            x0, x1 = mid[ia], mid[ib] if ia != ib else mid[ia] + 24
            c.line(x0, y, x1 - (5 if x1 > x0 else -5), y)
            Flow._arrow(self, x1, y, 0 if x1 > x0 else math.pi)  # type: ignore[arg-type]
            y -= 11


def read_sequence(source: str) -> Sequence | None:
    people: dict[str, str] = {}
    steps = []
    for raw in source.split("\n")[1:]:
        line = raw.strip()
        who = re.match(r"(?:participant|actor)\s+(\w+)(?:\s+as\s+(.+))?$", line)
        say = re.match(r"(\w+)\s*-?->>?[+-]?\s*(\w+)\s*:\s*(.+)$", line) or re.match(r"(\w+)\s*-{1,2}[x)]\s*(\w+)\s*:\s*(.+)$", line)
        if who:
            people[who[1]] = _clean(who[2] or who[1])
        elif say:
            for k in say.groups()[:2]:
                people.setdefault(k, k)
            steps.append((say[1], say[2], _clean(say[3])))
    return Sequence(people, steps) if steps and 1 < len(people) <= 6 and len(steps) <= 24 else None


def diagram(source: str) -> Flowable | None:
    """A figure, or a Mermaid diagram Lectern can draw itself. None if it can't."""
    if source.lstrip().startswith("{"):
        figure = figures.parse(source)
        return None if figure is None else diagram(figures.mermaid(figure)) if figure["type"] == "flow" else figure_art.art(figure)
    source = re.sub(r"^---\n.*?\n---\n", "", source.strip(), flags=re.S)
    kind = source.split(None, 1)[0] if source else ""
    try:
        if kind in ("flowchart", "graph"):
            g = read_flow(source)
            return Flow(g) if g else None
        if kind.startswith("stateDiagram"):
            g = read_state(source)
            return Flow(g) if g else None
        if kind == "sequenceDiagram":
            return read_sequence(source)
    except (ValueError, KeyError, RecursionError):
        return None
    return None


def diagram_lines(source: str) -> list[str]:
    """The words of a diagram Lectern can't draw, so no information is lost."""
    if source.lstrip().startswith("{"):
        figure = figures.parse(source)
        return [figures.heading(figure), *(line.strip() for line in figures.lines(figure))] if figure else []
    out = []
    for line in source.strip().split("\n")[1:]:
        text = _clean(re.sub(r"[-=.~]+[>x)]+|[\[\]{}()]+", " ", line))
        if text and not re.match(r"(%%|style|classDef|class|end$)", text):
            out.append(text)
    return out

