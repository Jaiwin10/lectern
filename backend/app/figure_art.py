"""Draws a lesson's figures on paper. The same data is interactive in the browser (frontend/src/components/figure/)."""

from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Flowable

from .figures import Figure, formula
from .pdf_para import Para, line_of_text, mirrored, text_width
from .pdf_text import BOLD, SANS, fonts, tidy

RED, INK, SOFT, TINT, EDGE, GRID = HexColor("#8a0b1f"), HexColor("#1b0c0f"), HexColor("#64505a"), HexColor("#fbe7e4"), HexColor("#c98d90"), HexColor("#eadfde")
# Lectern's red first, then hues that stay apart for colour-blind readers and in print. The dashes do the same in black and white.
SERIES = [HexColor(c) for c in ("#a3122a", "#1f77b4", "#c77f12", "#1d8a6b")]
DASHES: list[list[float]] = [[], [7, 3], [2, 2.5], [8, 2.5, 2, 2.5]]


def _words(text: str, size: float, bold: bool = False, colour: Color = INK, centre: bool = False) -> Any:
    return Para(fonts(tidy(text), bold), ParagraphStyle(
        "f", fontName=BOLD if bold else SANS, fontSize=size, leading=size * 1.32, textColor=colour, alignment=1 if centre else 2 if mirrored() else 0))


def nice(low: float, high: float, about: int = 5) -> list[float]:
    """Round numbers that divide an axis into about this many parts."""
    raw = (high - low) / about
    power = 10.0 ** math.floor(math.log10(raw))
    step = min((m * power for m in (1, 2, 2.5, 5, 10)), key=lambda s: abs(s - raw))
    first = math.ceil(low / step - 1e-9)
    return [round(i * step, 12) for i in range(first, int(math.floor(high / step + 1e-9)) + 1)]


def figure(v: float) -> str:
    if abs(v) >= 1e7 or 0 < abs(v) < 1e-3:
        return f"{v:.2g}"
    return f"{v:,.4g}" if abs(v) < 10000 else f"{v:,.0f}"


class Art(Flowable):
    """One figure. `wrap` lays it out and `draw` paints it."""

    def __init__(self, data: Figure) -> None:
        super().__init__()
        self.d = data

    def getSpaceBefore(self) -> float:
        return 8

    def getSpaceAfter(self) -> float:
        return 6

    def _x(self, x: float, wide: float = 0) -> float:
        """A place counted from where reading starts, which is the right in Arabic."""
        return self.w - x - wide if mirrored() else x

    def _put(self, p: Any, x: float, top: float, wide: float) -> float:
        """Set a paragraph with its top at `top`. Returns its height."""
        h = p.wrap(wide, 10_000)[1]
        p.drawOn(self.canv, self._x(x, wide), top - h)
        return h

    def _key(self, names: list[str], y: float, lines: bool = True) -> None:
        """A legend on one line: a mark in the series' colour beside its name in ink."""
        x = 0.0
        size = 9.6
        need = sum(text_width(n, size) + 40 for n in names)
        size *= min(1.0, self.w / need)
        for i, name in enumerate(names):
            self.canv.setStrokeColor(SERIES[i])
            self.canv.setFillColor(SERIES[i])
            if lines:
                self.canv.setLineWidth(2)
                self.canv.setDash(DASHES[i])
                a = self._x(x, 20)
                self.canv.line(a, y + 3.2, a + 20, y + 3.2)
                self.canv.setDash()
            else:
                self.canv.roundRect(self._x(x + 6, 11), y - 1, 11, 9, 2, stroke=0, fill=1)
            line_of_text(self.canv, name, self._x(x + 25), y, size, INK, "right" if mirrored() else "left")
            x += text_width(name, size) + 40

    def _axes(self, box: tuple[float, float, float, float], ys: list[float], low: float, high: float, label: str) -> None:
        """Level lines with their values, and the name of the vertical axis above them."""
        x0, y0, wide, tall = box
        c = self.canv
        c.setLineWidth(0.7)
        for v in ys:
            y = y0 + (v - low) / (high - low) * tall
            c.setStrokeColor(SOFT if v == 0 else GRID)
            c.line(x0, y, x0 + wide, y)
            line_of_text(c, figure(v), x0 - 6, y - 3, 8.6, SOFT, "right")
        line_of_text(c, label, 0, y0 + tall + 11, 9.2, SOFT, "left", most=self.w)


class Plot(Art):
    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w, self.h = w, 262.0
        return w, self.h

    def draw(self) -> None:
        c, d = self.canv, self.d
        start = {s["name"]: float(s["value"]) for s in d["sliders"]}
        low, high, x_low, x_high = d["y"]["min"], d["y"]["max"], d["x"]["min"], d["x"]["max"]
        left = max([text_width(figure(v), 8.6) for v in nice(low, high)] or [20]) + 10
        names = [x["name"] for x in d["curves"]]
        foot = 62.0 if len(names) > 1 or d["sliders"] else 36.0
        box = (left, foot, self.w - left - 8, self.h - foot - 24)
        x0, y0, wide, tall = box
        self._axes(box, nice(low, high), low, high, d["y"]["label"])
        for v in nice(x_low, x_high, 7):
            line_of_text(c, figure(v), x0 + (v - x_low) / (x_high - x_low) * wide, y0 - 12, 8.6, SOFT, "center")
        line_of_text(c, d["x"]["label"], x0 + wide, y0 - 25, 9.2, SOFT, "right", most=wide)

        def spot(x: float, y: float) -> tuple[float, float]:
            return x0 + (x - x_low) / (x_high - x_low) * wide, y0 + (y - low) / (high - low) * tall

        c.saveState()
        frame = c.beginPath()
        frame.rect(x0, y0 - 1, wide, tall + 2)
        c.clipPath(frame, stroke=0)
        c.setLineWidth(2)
        c.setLineJoin(1)
        for i, curve in enumerate(d["curves"]):
            f = formula(curve["f"], set(start) | {"x"})
            c.setStrokeColor(SERIES[i])
            c.setDash(DASHES[i])
            path, drawing = c.beginPath(), False
            for n in range(241):
                x = x_low + (x_high - x_low) * n / 240
                y = f({**start, "x": x})
                if not math.isfinite(y) or abs(y - (low + high) / 2) > 20 * (high - low):
                    drawing = False
                    continue
                px, py = spot(x, y)
                (path.lineTo if drawing else path.moveTo)(px, py)
                drawing = True
            c.drawPath(path)
        c.setDash()
        c.restoreState()
        for p in d["points"]:
            x, y = (formula(p[k], set(start))(start) for k in ("x", "y"))
            if x_low <= x <= x_high and low <= y <= high:
                px, py = spot(x, y)
                c.setFillColor(white)
                c.circle(px, py, 6, stroke=0, fill=1)
                c.setFillColor(INK)
                c.circle(px, py, 4, stroke=0, fill=1)
                said = f"{p['name']} ({figure(x)}, {figure(y)})"
                size = text_width(said, 9)
                right = px + 10 + size < x0 + wide
                tx = px + 9 if right else px - 9 - size
                c.setFillColor(Color(1, 1, 1, 0.86))
                c.rect(tx - 2, py + 3, size + 4, 13, stroke=0, fill=1)
                line_of_text(c, said, tx, py + 6, 9, INK, bold=True, most=wide)
        if len(names) > 1:
            self._key(names, 16)
        if d["sliders"]:
            said = "   ".join(f"{s['name']} = {figure(s['value'])} ({s['label']})" for s in d["sliders"])
            line_of_text(c, said, self.w if mirrored() else 0, 0 if len(names) > 1 else 14, 9, SOFT, "right" if mirrored() else "left", most=self.w)


class Chart(Art):
    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        self.turned = self.d["kind"] == "bar" and len(self.d["series"]) == 1 and max(len(v) for v in self.d["labels"]) * len(self.d["labels"]) > 60
        self.h = 24.0 + 25 * len(self.d["labels"]) if self.turned else 230.0
        return w, self.h

    def draw(self) -> None:
        c, d = self.canv, self.d
        values = [v for s in d["series"] for v in s["values"]]
        if self.turned:  # long names read better beside level bars
            room = min(self.w * 0.42, max(text_width(v, 9.6) for v in d["labels"]) + 10)
            most = max(*values, 1e-12)
            line_of_text(c, d["unit"], self._x(0), self.h - 9, 9.2, SOFT, "right" if mirrored() else "left", most=self.w)
            for i, (name, v) in enumerate(zip(d["labels"], d["series"][0]["values"])):
                y = self.h - 24 - 25 * i - 17
                line_of_text(c, name, self._x(room - 8), y + 4, 9.6, INK, "left" if mirrored() else "right", most=room - 8)
                long = max(1.5, max(v, 0) / most * (self.w - room - 50))
                c.setFillColor(SERIES[0])
                c.roundRect(self._x(room, long), y, long, 15, min(3, long / 2), stroke=0, fill=1)
                line_of_text(c, figure(v), self._x(room + long + 6), y + 4, 9.6, INK, "right" if mirrored() else "left", True)
            return
        low, high = min(0.0, *values), max(0.0, *values)
        if d["kind"] == "line" and low == 0 and min(values) > 0.5 * high:
            low = min(values) - (high - min(values)) * 0.3  # a line may start above zero; bars may not
        high += (high - low) * 0.06
        ticks = nice(low, high)
        left = max(text_width(figure(v), 8.6) for v in ticks) + 10
        many = len(d["series"]) > 1
        box = (left, 42.0 if many else 22.0, self.w - left, self.h - (66 if many else 46))
        x0, y0, wide, tall = box
        self._axes(box, ticks, low, high, d["unit"])
        slot = wide / len(d["labels"])
        for i, name in enumerate(d["labels"]):
            line_of_text(c, name, x0 + slot * (i + 0.5), y0 - 13, 9, SOFT, "center", most=slot - 4)

        def up(v: float) -> float:
            return y0 + (v - low) / (high - low) * tall

        for n, s in enumerate(d["series"]):
            c.setFillColor(SERIES[n])
            c.setStrokeColor(SERIES[n])
            if d["kind"] == "line":
                c.setLineWidth(2)
                c.setDash(DASHES[n])
                path = c.beginPath()
                for i, v in enumerate(s["values"]):
                    (path.lineTo if i else path.moveTo)(x0 + slot * (i + 0.5), up(v))
                c.drawPath(path)
                c.setDash()
                for i, v in enumerate(s["values"]):
                    c.circle(x0 + slot * (i + 0.5), up(v), 3.6, stroke=0, fill=1)
            else:
                bar = min(24.0, slot * 0.72 / len(d["series"]))
                for i, v in enumerate(s["values"]):
                    x = x0 + slot * (i + 0.5) + (n - len(d["series"]) / 2) * (bar + 2)
                    c.rect(x, min(up(0), up(v)), bar, max(abs(up(v) - up(0)), 0.6), stroke=0, fill=1)
                    if not many:
                        line_of_text(c, figure(v), x + bar / 2, max(up(v), up(0)) + 4, 9, INK, "center", True)
        if many:
            self._key([s["name"] for s in d["series"]], 6, d["kind"] == "line")


class Steps(Art):
    """Numbered steps down a line. A cycle closes with an arrow back to the first. Also dated events and stacked layers."""

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        kind = self.d["type"]
        self.lead = {"timeline": min(118.0, max(text_width(i.get("when", ""), 10.6, True) for i in self.d["items"]) + 30), "layers": 16.0}.get(kind, 40.0)
        self.tail = 26.0 if self.d.get("loop") else 0.0
        self.rows = []
        for i in self.d["items"]:
            name, detail = _words(i["name"], 11, True), _words(i["detail"], 10, colour=SOFT) if i["detail"] else None
            room = w - self.lead - self.tail - (14 if kind == "layers" else 0)
            tall = name.wrap(room, 10_000)[1] + (detail.wrap(room, 10_000)[1] + 1 if detail else 0)
            self.rows.append((i, name, detail, max(tall + (16 if kind == "layers" else 13), 30.0), room))
        self.h = sum(r[3] for r in self.rows) + (3 * (len(self.rows) - 1) if kind == "layers" else 0)
        return w, self.h

    def draw(self) -> None:
        c, kind = self.canv, self.d["type"]
        y = self.h
        spots = []
        for n, (i, name, detail, tall, room) in enumerate(self.rows):
            if kind == "layers":
                share = n / max(len(self.rows) - 1, 1)
                c.setFillColor(Color(0.984 - 0.06 * share, 0.906 - 0.20 * share, 0.894 - 0.20 * share))
                c.roundRect(0, y - tall, self.w, tall, 8, stroke=0, fill=1)
                used = self._put(name, self.lead, y - 7, room)
                if detail:
                    detail = _words(i["detail"], 10)  # ink, because soft grey fades on the deeper tints
                    self._put(detail, self.lead, y - 7 - used - 1, room)
                y -= tall + 3
                continue
            spots.append(y - 11)
            used = self._put(name, self.lead, y - 3, room)
            if detail:
                self._put(detail, self.lead, y - 3 - used - 1, room)
            y -= tall
        if kind == "layers":
            return
        at = self._x(self.lead - 13 if kind == "timeline" else 13)
        c.setStrokeColor(EDGE)
        c.setLineWidth(1.3)
        c.line(at, spots[0], at, spots[-1])
        for n, (spot, row) in enumerate(zip(spots, self.rows), 1):
            c.setFillColor(white)
            c.circle(at, spot, 14 if kind != "timeline" else 7, stroke=0, fill=1)
            c.setFillColor(RED)
            c.circle(at, spot, 11 if kind != "timeline" else 4.5, stroke=0, fill=1)
            if kind == "timeline":
                line_of_text(c, row[0]["when"], self._x(self.lead - 25), spot - 3.6, 10.6, RED, "left" if mirrored() else "right", True)
            else:
                line_of_text(c, str(n), at, spot - 3.7, 10.5, white, "center", True)
        if self.d.get("loop"):
            side = self._x(self.w - 8)
            way = -1 if mirrored() else 1
            c.setStrokeColor(RED)
            p = c.beginPath()
            p.moveTo(side - way * 14, spots[-1])
            p.curveTo(side, spots[-1], side, spots[-1], side, spots[-1] + 12)
            p.lineTo(side, spots[0] - 12)
            p.curveTo(side, spots[0], side, spots[0], side - way * 8, spots[0])
            c.drawPath(p)
            tip = c.beginPath()
            x = side - way * 14
            tip.moveTo(x, spots[0])
            tip.lineTo(x + way * 7, spots[0] + 3.6)
            tip.lineTo(x + way * 7, spots[0] - 3.6)
            tip.close()
            c.setFillColor(RED)
            c.drawPath(tip, stroke=0, fill=1)


class Tree(Art):
    """Whole and parts as an indented outline with brackets, which fits long names where a spreading tree doesn't."""

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        self.rows: list[tuple[int, int | None, Any, float]] = []

        def walk(node: dict[str, Any], depth: int, parent: int | None) -> None:
            text = fonts(tidy(node["name"]), True) + (f'<font color="#64505a"> &nbsp;{fonts(tidy(node["detail"]))}</font>' if node["detail"] else "")
            size = 11.4 if depth == 0 else 10.4
            p = Para(text, ParagraphStyle("t", fontName=SANS, fontSize=size, leading=size * 1.34, textColor=INK, alignment=2 if mirrored() else 0))
            mine = len(self.rows)
            self.rows.append((depth, parent, p, p.wrap(w - depth * 26 - 12, 10_000)[1] + 11))
            for k in node["kids"]:
                walk(k, depth + 1, mine)

        walk(self.d["root"], 0, None)
        self.h = sum(r[3] for r in self.rows)
        return w, self.h

    def draw(self) -> None:
        c = self.canv
        y = self.h
        mid = []
        for depth, parent, p, tall in self.rows:
            x = depth * 26.0
            centre = y - 11
            if parent is not None:
                px = self._x(x - 20)
                c.setStrokeColor(EDGE)
                c.setLineWidth(1.2)
                c.line(px, mid[parent] - 7, px, centre)
                c.line(px, centre, self._x(x - 5), centre)
            c.setFillColor(RED if depth == 0 else SERIES[0] if self.d["root"]["kids"] and depth == 1 else EDGE)
            c.circle(self._x(x + 1), centre, 4.2 if depth < 2 else 3, stroke=0, fill=1)
            self._put(p, x + 12, y - 3, self.w - x - 12)
            mid.append(centre)
            y -= tall


class Nodes(Art):
    """A tree of circles joined by lines. Every end gets its own column, and a part sits above the middle of its children."""

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        self.spots: list[tuple[dict[str, Any], float, int]] = []
        self.columns = 0

        def place(part: dict[str, Any], depth: int) -> float:
            below = [(k, place(k, depth + 1)) for k in part["kids"]]
            if below:
                x = (below[0][1] + below[-1][1]) / 2
            else:
                x, self.columns = float(self.columns), self.columns + 1
            self.spots.append((part, x, depth))
            self.links += [(x, depth, kx) for k, kx in below if k["name"]]
            return x

        self.links: list[tuple[float, int, float]] = []
        place(self.d["root"], 0)
        self.step = min(92.0, w / max(self.columns, 1))
        self.tall = 62.0
        self.h = self.tall * max(d for _, _, d in self.spots) + 38
        return w, self.h

    def draw(self) -> None:
        c = self.canv
        left = (self.w - self.step * self.columns) / 2 + self.step / 2

        def at(x: float, depth: int) -> tuple[float, float]:
            return left + x * self.step, self.h - 18 - depth * self.tall

        c.setStrokeColor(EDGE)
        c.setLineWidth(1.5)
        for x, depth, kx in self.links:
            c.line(*at(x, depth), *at(kx, depth + 1))
        for part, x, depth in self.spots:
            if not part["name"]:
                continue
            px, py = at(x, depth)
            wide = max(32.0, min(text_width(part["name"], 11, True) + 18, self.step - 6))
            c.setFillColor(white)
            c.roundRect(px - wide / 2 - 2, py - 18, wide + 4, 36, 18, stroke=0, fill=1)
            c.setFillColor(RED if depth == 0 else TINT)
            c.roundRect(px - wide / 2, py - 16, wide, 32, 16, stroke=0, fill=1)
            line_of_text(c, part["name"], px, py - 4, 11, white if depth == 0 else INK, "center", True, most=wide - 8)


class Trace(Art):
    """Every frame of a trace under the one before, as a printed page can't play them."""

    def wrap(self, w: float, h: float) -> tuple[float, float]:
        self.w = w
        most = max(len(f["cells"]) for f in self.d["frames"])
        self.cell = min(46.0, (w - 26) / most)
        self.rows = []
        for f in self.d["frames"]:
            note = _words(f["note"], 10)
            tags = 13.0 if f["tags"] else 0.0
            self.rows.append((f, note, tags, note.wrap(w - 26, 10_000)[1] + 24 + tags + 15))
        self.h = sum(r[3] for r in self.rows)
        return w, self.h

    def draw(self) -> None:
        c = self.canv
        top = self.h
        for n, (f, note, tags, tall) in enumerate(self.rows, 1):
            line_of_text(c, str(n), self._x(4), top - tags - 16, 11, RED, "right" if mirrored() else "left", True)
            for i, text in enumerate(f["cells"]):
                x = 26 + i * self.cell  # cells keep their order in every language, as the lesson's own code does
                on, off = i in f["on"], i in f["off"]
                c.setFillColor(RED if on else white if off else TINT)
                c.setStrokeColor(GRID if off else RED if on else TINT)
                c.setLineWidth(1)
                c.roundRect(x + 1, top - tags - 24, self.cell - 2, 22, 4, stroke=1, fill=1)
                line_of_text(c, text, x + self.cell / 2, top - tags - 16.5, 10, white if on else HexColor("#9a8a90") if off else INK, "center", on, most=self.cell - 6)
                if str(i) in f["tags"]:
                    line_of_text(c, f["tags"][str(i)], x + self.cell / 2, top - 9, 8.6, SOFT, "center", most=self.cell + 6)
            self._put(note, 26, top - tags - 28, self.w - 26)
            top -= tall


def art(data: Figure) -> Flowable | None:
    if data["type"] == "tree" and data.get("nodes"):
        return Nodes(data)
    return {"plot": Plot, "chart": Chart, "steps": Steps, "timeline": Steps, "layers": Steps, "tree": Tree, "trace": Trace}[data["type"]](data)
