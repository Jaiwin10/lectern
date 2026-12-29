"""Text for PDFs: Markdown to a small tree, tidy typography, and font fallback."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

import markdown as md
from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONTS = Path(__file__).parent / "fonts"
# Faces for writing systems the main face doesn't have. Shaping joins letters into their proper forms.
SCRIPTS = {"Deva": "NotoSansDevanagari", "Arab": "NotoSansArabic", "Hans": "NotoSansSC"}
SANS, BOLD, ITALIC, BOLD_ITALIC, MONO, SPARE, SPARE_BOLD = "Lectern", "Lectern-B", "Lectern-I", "Lectern-BI", "Lectern-Mono", "Spare", "Spare-B"
for _name, _file in (
    (SANS, "FamiljenGrotesk-Regular"), (BOLD, "FamiljenGrotesk-SemiBold"), (ITALIC, "FamiljenGrotesk-Italic"),
    (BOLD_ITALIC, "FamiljenGrotesk-SemiBoldItalic"), (MONO, "DejaVuSansMono"), (SPARE, "DejaVuSans"), (SPARE_BOLD, "DejaVuSans-Bold"),
):
    pdfmetrics.registerFont(TTFont(_name, str(FONTS / f"{_file}.ttf")))
for _family, _faces in ((SANS, (SANS, BOLD, ITALIC, BOLD_ITALIC)), (SPARE, (SPARE, SPARE_BOLD, SPARE, SPARE_BOLD)), (MONO, (MONO,) * 4)):
    for _i, _face in enumerate(_faces):
        addMapping(_family, _i % 2, _i // 2, _face)

for _name, _file in SCRIPTS.items():
    for _face, _weight in ((_name, "Regular"), (f"{_name}-B", "SemiBold")):
        pdfmetrics.registerFont(TTFont(_face, str(FONTS / f"{_file}-{_weight}.ttf"), shapable=_name != "Hans"))
    for _i in range(4):
        addMapping(_name, _i % 2, _i // 2, f"{_name}-B" if _i % 2 else _name)
_SCRIPT_HAS = {n: set(pdfmetrics.getFont(n).face.charToGlyph) for n in SCRIPTS}
_JOINERS = {"\u200c", "\u200d"}

_HAVE = set(pdfmetrics.getFont(SANS).face.charToGlyph)
_SPARE = set(pdfmetrics.getFont(SPARE).face.charToGlyph)
_MONO = set(pdfmetrics.getFont(MONO).face.charToGlyph)

# Equations: $$ … $$ on their own, $ … $ in a line. Prices such as $5 are left alone.
MATH = re.compile(r"(```.*?```|`[^`\n]*`)|\$\$(.+?)\$\$|(?<![\\$\w])\$(?=\S)([^$\n]+?)(?<=\S)\$(?![\w$])", re.S)
_MARK = re.compile("\ue000([ds])([0-9a-f]+)\ue001")
NBSP = "\u00a0"
CITE = re.compile(r"\[([SBV]\d+)\]")
_BLOCK = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "pre", "table", "thead", "tbody", "tr", "th", "td", "hr"}
_VOID = {"br", "hr", "img"}


@dataclass
class Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    kids: list["Node | str"] = field(default_factory=list)

    def text(self) -> str:
        return "".join(k if isinstance(k, str) else k.text() for k in self.kids)

    def blocks(self) -> list["Node"]:
        return [k for k in self.kids if isinstance(k, Node)]


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].kids.append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].kids.append(Node(tag, {k: v or "" for k, v in attrs}))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


def set_aside_math(text: str) -> str:
    """Hide equations from Markdown as hex between two private characters."""
    def swap(m: re.Match[str]) -> str:
        if m.group(1):
            return m.group(1)
        kind, latex = ("d", m.group(2)) if m.group(2) else ("s", m.group(3))
        mark = f"\ue000{kind}{latex.strip().encode().hex()}\ue001"
        return f"\n\n{mark}\n\n" if kind == "d" else mark

    return MATH.sub(swap, text)


def displayed(text: str) -> str | None:
    """The LaTeX, when a paragraph is one displayed equation."""
    m = _MARK.fullmatch(text.strip())
    return bytes.fromhex(m.group(2)).decode() if m and m.group(1) == "d" else None


def words_only(text: str) -> str:
    """Plain text for bookmarks: equations go back to how they were typed."""
    return _MARK.sub(lambda m: bytes.fromhex(m.group(2)).decode(), text)


def words(text: str, bold: bool = False, size: float = 11) -> str:
    """Tidied, escaped text with its equations set."""
    from .pdf_media import inline_equation  # it needs the fonts defined here

    out, at = [], 0
    for m in _MARK.finditer(text):
        out += [fonts(tidy(text[at : m.start()]), bold), inline_equation(bytes.fromhex(m.group(2)).decode(), size, bold)]
        at = m.end()
    out.append(fonts(tidy(text[at:]), bold))
    return "".join(out)


def parse(text: str) -> Node:
    """Markdown to a tree. Raw HTML in a lesson is shown as text, never interpreted."""
    text = _line_breaks(set_aside_math(text))
    parts = re.split(r"(```.*?```|`[^`\n]*`)", text, flags=re.S)
    safe = "".join(p if i % 2 else re.sub(r"<(?!https?://)", "&lt;", p) for i, p in enumerate(parts))
    tree = _Tree()
    tree.feed(md.markdown(safe, extensions=["fenced_code", "tables", "sane_lists"]))
    tree.close()
    return tree.root


def _line_breaks(text: str) -> str:
    """Models often start a list right under a line of text; Markdown needs a gap there.
    Lettered options (a) b) c) d)) become a list of their own."""
    out: list[str] = []
    code = False
    counting = False  # inside a numbered item, whose own bullets need four spaces
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            code = not code
        if not code:
            if re.match(r"\d+[.)]\s", line):
                counting = True
            elif counting and re.match(r" {1,3}(?:[-*+]|\d+[.)])\s", line):
                line = "    " + line.lstrip()
            elif counting and re.match(r"[-*+]\s", line) and out and out[-1].strip():
                line = "    " + line
            elif line.strip() and not line.startswith(" "):
                counting = False
        item = re.match(r"\s*(?:[-*+]|\d+[.)])\s+", line)
        prev = out[-1] if out else ""
        if not code and item and prev.strip() and not re.match(r"\s*(?:[-*+]\s|\d+[.)]\s|>|\|)", prev) and not prev.startswith((" ", "#")):
            out.append("")
        out.append(line)
    return "\n".join(out)


def tidy(text: str) -> str:
    """Curly quotes and real dashes. Leaves the words alone."""
    text = re.sub(r"(^|[\s(\[“‘/–-])\"", r"\1“", text)
    text = text.replace('"', "”")
    text = re.sub(r"(^|[\s(\[“–-])'(?=\w)", r"\1‘", text)
    text = text.replace("'", "’")
    text = re.sub(r"(?<=\d)\s*-\s*(?=\d+\s*(?:min|%|°))", "–", text)
    return text.replace(" -- ", " – ").replace("...", "…")


def _face_for(c: str, have: set[int]) -> str | None:
    """"" for the main face, a face name, or None when nothing can print it (emoji, mostly)."""
    if ord(c) in have:
        return ""
    for name, known in _SCRIPT_HAS.items():
        if ord(c) in known:
            return name
    return "Spare" if ord(c) in _SPARE else None


def fonts(text: str, bold: bool = False, mono: bool = False) -> str:
    """Escape for ReportLab, moving anything the main face lacks to a face that has it."""
    out: list[str] = []
    have = _MONO if mono else _HAVE
    for word in re.split(r"(\s+)", text):
        if all(ord(c) in have or c.isspace() for c in word):
            out.append(escape(word))
            continue
        if any(c.isalpha() and ord(c) not in have and ord(c) < 0x370 for c in word):  # an accented word stays in one face
            groups = [("Spare", word)]
        else:
            groups = []
            for c in word:
                # Joiners shape the letters around them, so they stay with those letters.
                face = groups[-1][0] if c in _JOINERS and groups else _face_for(c, have)
                if face is None:
                    continue
                if groups and groups[-1][0] == face:
                    groups[-1] = (face, groups[-1][1] + c)
                else:
                    groups.append((face, c))
        for face, run in groups:
            if face == "Spare":
                run = "".join(c for c in run if ord(c) in _SPARE)
            if not face:
                out.append(escape(run))
            elif run:
                name = (SPARE_BOLD if bold else SPARE) if face == "Spare" else f"{face}-B" if bold else face
                out.append(f'<font name="{name}">{escape(run)}</font>')
    return "".join(out)


def unreadable(text: str) -> float:
    """Share of letters no bundled face can print (for example Bengali or Korean)."""
    letters = [c for c in text if c.isalpha()]
    return sum(1 for c in letters if _face_for(c, _HAVE) is None) / len(letters) if letters else 0.0


def inline(node: Node | list, cites: set[str], bold: bool = False, size: float = 11) -> str:
    """Inline markup for a ReportLab Paragraph."""
    out: list[str] = []
    for k in node.kids if isinstance(node, Node) else node:
        if isinstance(k, str):
            at = 0
            flat = re.sub(r"\s+", " ", k)
            for m in CITE.finditer(flat):
                out.append(words(flat[at : m.start()].rstrip(), bold, size))
                ref = m.group(1)
                # Codes side by side get a small gap, or S1 and S2 read as "S1S2".
                if at and not flat[at : m.start()].strip():
                    out.append(f'<font size="6.6">{NBSP}</font>')
                mark = f'<super rise="3.6" size="6.6"><font name="{BOLD}" color="#b4152d">{ref}</font></super>'
                out.append(f'<a href="#ref-{ref}">{mark}</a>' if ref in cites else mark)
                at = m.end()
            out.append(words(flat[at:], bold, size))
        elif k.tag in ("strong", "b"):
            out.append(f'<font name="{BOLD}">{inline(k, cites, True, size)}</font>')
        elif k.tag in ("em", "i"):
            out.append(f'<font name="{ITALIC}">{inline(k, cites, bold, size)}</font>')
        elif k.tag == "code":
            out.append(f'<font name="{MONO}" size="-1.4" backColor="#fbe7e4">&nbsp;{fonts(k.text(), mono=True)}&nbsp;</font>')
        elif k.tag == "a":
            href = k.attrs.get("href", "")
            label = inline(k, cites, bold, size)
            out.append(f'<a href="{escape(href, {chr(34): "&quot;"})}" color="#8a0b1f"><u>{label}</u></a>' if re.match(r"https?://", href) else label)
        elif k.tag == "br":
            out.append("<br/>")
        elif k.tag not in _BLOCK:
            out.append(inline(k, cites, bold, size))
    return "".join(out)


def loose(node: Node) -> tuple[list, list[Node]]:
    """Split a list item into its own words and the blocks nested in it."""
    words: list = []
    blocks: list[Node] = []
    for k in node.kids:
        if isinstance(k, Node) and k.tag in _BLOCK:
            if k.tag == "p" and not blocks and not any(not isinstance(w, str) or w.strip() for w in words):
                words = list(k.kids)
            else:
                blocks.append(k)
        elif blocks and isinstance(k, str) and not k.strip():
            continue
        else:
            words.append(k)
    return words, blocks
