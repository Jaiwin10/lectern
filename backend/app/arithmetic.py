"""Finds wrong sums with plain code. Language models skim over numbers; Python doesn't."""

from __future__ import annotations

import ast
import math
import operator
import re
from typing import Any

_OPS: dict[type, Any] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
# One side of an equation made only of numbers and operators, e.g. "8 + (14 - 8) // 2".
_SIDE = r"[-+(\s]*\d[\d\s.,+\-*/()%^×÷·]*"
# It may not end inside a number: in "= 1.50 \text{ bits}" it once stopped after the 1 and "corrected" 1.50 to 1.5.50.
_EQUATION = re.compile(rf"(?<![\w.$\\^_{{}}])({_SIDE})((?:=\s*{_SIDE})+)(?![.,]?\d)(?![\w\\^_{{%°]|\s*[a-zA-Z\\]\b)")


def _value(side: str) -> float | None:
    text = side.strip().rstrip(".,")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 1,000 is one number
    text = text.replace("×", "*").replace("·", "*").replace("÷", "/").replace("^", "**")
    if not text or "," in text or len(text) > 120:
        return None
    try:
        return _run(ast.parse(text, mode="eval").body)
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError, RecursionError):
        return None


def _run(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONSTANTS:
        return _CONSTANTS[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_run(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _run(node.left), _run(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e6):
            raise ValueError
        return _OPS[type(node.op)](left, right)
    raise ValueError


def _same(a: float, b: float, shown: str) -> bool:
    """Equal, or equal once rounded to the decimals that are written."""
    decimals = len(shown.strip().rstrip(".,").rpartition(".")[2]) if "." in shown.strip().rstrip(".,") else 0
    return abs(a - b) < 1e-9 or (decimals > 0 or isinstance(a, float)) and abs(round(a, decimals) - b) < 0.5 * 10 ** -decimals + 1e-9


# ---------------------------------------------------------------- sums written as formulas

_FORMULA = re.compile(r"\$\$(.+?)\$\$|(?<![\\$\w])\$(?![\s$])([^$\n]+?)(?<![\s\\])\$(?!\d)", re.S)
_SYMBOLS = {r"\times": "*", r"\cdot": "*", r"\div": "/", r"\left": "", r"\right": "", r"\,": "", r"\;": "", r"\!": "", r"\ ": "", r"\%": "/100", "{,}": ""}
_BRACED = r"\{([^{}]*)\}"
_CONSTANTS = {"e": math.e, "pi": math.pi}


def _formula_value(side: str) -> float | None:
    """The value of one side if it holds nothing but numbers, e and pi. Letters, units and lists give None."""
    text = side.strip().rstrip(".,")
    for a, b in _SYMBOLS.items():
        text = re.sub(re.escape(a) + (r"(?![a-zA-Z])" if a[1:].isalpha() else ""), b, text)
    for _ in range(6):
        before = text
        text = re.sub(r"\\[dt]?frac" + _BRACED + _BRACED, r"((\1)/(\2))", text)
        text = re.sub(r"\\sqrt" + _BRACED, r"((\1)**0.5)", text)
        text = re.sub(r"\^" + _BRACED, r"**(\1)", text)
        if text == before:
            break
    text = re.sub(r"\^(-?\d|e\b)", r"**\1", text.replace(r"\pi", " pi "))
    text = text.replace("[", "(").replace("]", ")")
    if re.search(r"(?<![a-z])[e]\s*\(|\d\s+\d|[^\d\s.+\-*/()epi]", text) or not re.search(r"\d", text) or len(text) > 200:
        return None
    if set(re.findall(r"[a-z]+", text)) - set(_CONSTANTS):
        return None
    text = re.sub(r"(?<=[\d)])\s*(?=\(|e\b|pi\b)|(?<=\bpi)\s*(?=\()|(?<=\))\s*(?=\d)", "*", re.sub(r"\s+", " ", text)).strip()
    try:
        return _run(ast.parse(text, mode="eval").body)
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError, RecursionError):
        return None


def _wrong_formulas(plain: str) -> list[dict[str, Any]]:
    found = []
    for m in _FORMULA.finditer(plain):
        group = 1 if m.group(1) is not None else 2
        body, at = m.group(group), m.start(group)
        if re.search(r"\\(?:p?mod|bmod|equiv|begin|int|sum|lim|log|infty)|[<>|]|\\[gl]e|\(\d+\)\s*\(\d+\)|\d\s*\\[dt]?frac", body):
            continue  # (12)(35) may be a permutation, and 2\frac{1}{4} a mixed number
        sides, start = [], 0
        for cut in [*re.finditer(r"(?<![<>!:])=|\\approx", body), None]:
            sides.append((start, cut.start() if cut else len(body), cut.group() if cut else ""))
            start = cut.end() if cut else 0
        for (a0, a1, sign), (b0, b1, _) in zip(sides, sides[1:]):
            left, right = body[a0:a1], body[b0:b1]
            a, b = _formula_value(left), _formula_value(right)
            if a is None or b is None or not re.search(r"\d.*[-+*/^(]|\\(?:[dt]?frac|sqrt|times|cdot|div|pi)", left, re.S):
                continue
            shown = re.sub(r"\\%|\s|\{,\}", "", right).rstrip(".,")
            if r"\%" in right:
                a, b = a * 100, b * 100
            near = abs(a - b) <= 0.02 * max(abs(a), abs(b))
            if _same(a, b, shown) or (near and (sign != "=" or not re.fullmatch(r"-?\d+(?:\.\d+)?", shown) or "." in shown)):
                continue
            value = int(round(a)) if abs(a - round(a)) < 1e-9 else round(a, 4)
            number = re.search(r"-?\d[\d.]*\d|-?\d", right)
            simple = number and re.fullmatch(r"\s*-?\d+(?:\.\d+)?\s*(?:\\%)?[\s.,]*", right)
            found.append({"start": m.start(), "end": m.end(), "text": m.group(0).strip(), "written": number.group() if simple else "", "value": value})
            break
    return found


def wrong_sums(text: str) -> list[dict[str, Any]]:
    """Each equation whose two sides differ: where it is, what it says and what it should be."""
    plain = re.sub(r"```.*?```", lambda m: " " * len(m.group(0)), text, flags=re.S)
    found = []
    for m in _EQUATION.finditer(plain):
        if re.match(r"\s*(r\b|rem|rest|ост)", plain[m.end():], re.I):  # "7 / 2 = 3 remainder 1"
            continue
        if re.match(r"\s*[+*/×÷·]", m.group(1)):  # the end of a longer sum that began with something else
            continue
        sides = [m.group(1), *m.group(2).split("=")[1:]]
        values = [_value(s) for s in sides]
        if any(v is None for v in values) or not any(re.search(r"\d\s*(?:[-+*/%^×÷·]|//)\s*[(\d]", s) for s in sides):
            continue
        for a, b, shown in zip(values, values[1:], sides[1:]):
            if not _same(a, b, shown):
                value = int(a) if float(a).is_integer() else round(a, 4)
                found.append({"start": m.start(), "end": m.end(), "text": m.group(0).strip(), "written": shown.strip().rstrip(".,"), "value": value})
                break
    return sorted(found + _wrong_formulas(plain), key=lambda f: f["start"])
