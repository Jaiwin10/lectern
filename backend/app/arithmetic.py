"""Finds wrong sums with plain code. Language models skim over numbers; Python doesn't."""

from __future__ import annotations

import ast
import operator
import re
from typing import Any

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
# One side of an equation made only of numbers and operators, e.g. "8 + (14 - 8) // 2".
_SIDE = r"[-+(\s]*\d[\d\s.,+\-*/()%^×÷·]*"
_EQUATION = re.compile(rf"(?<![\w.$\\^_{{}}])({_SIDE})((?:=\s*{_SIDE})+)(?![\w\\^_{{%°]|\s*[a-zA-Z\\]\b)")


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


def wrong_sums(text: str) -> list[dict[str, Any]]:
    """Each equation whose two sides differ: where it is, what it says and what it should be."""
    plain = re.sub(r"```.*?```", lambda m: " " * len(m.group(0)), text, flags=re.S)
    found = []
    for m in _EQUATION.finditer(plain):
        if re.match(r"\s*(r\b|rem|rest|ост)", plain[m.end():], re.I):  # "7 / 2 = 3 remainder 1"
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
    return found
