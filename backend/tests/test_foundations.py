import pytest

from app import locale_data, sources, timing
from app.sheets import _FONTS

SPANISH_PLAN = {"sections": [
    {"title": "Cómo comen las plantas", "kind": "explain", "minutes": 10},
    {"title": "Manos a la obra", "kind": "activity", "minutes": 15},
    {"title": "Para ver después", "kind": "watch", "minutes": 0},
]}
SPANISH = f"""# Fotosíntesis

## Cómo comen las plantas (10 min)
{"La planta usa la energía de la luz. " * 125}

## Manos a la obra (15 min)
Observa la hoja.

## Para ver después
{"vídeo " * 500}
"""


def test_plan_gives_section_kinds_in_any_language():
    t = timing.estimate(SPANISH, 25, SPANISH_PLAN, wpm=100)
    explain, activity, watch = t["sections"]
    assert (explain["kind"], activity["kind"], watch["optional"]) == ("reading", "activity", True)
    assert activity["estimated"] == 15 and 9 < explain["estimated"] < 11
    assert t["fits"] and t["target"] == 25


def test_length_scales():
    long = timing.estimate("## A (10 min)\nword\n", 90)
    assert not long["fits"] and "not 90" in " ".join(long["warnings"])


def test_old_lessons_time_as_before():
    lesson = {"content": "## Activity (45 min)\nDo it.\n", "level": "", "minutes": 45, "plan": None}
    assert timing.of(lesson)["fits"] and timing.of(lesson)["wpm"] == 130


@pytest.mark.parametrize("url, tier", [
    ("https://www.sep.gob.mx/a", "high"), ("https://www.iitb.ac.in/x", "high"), ("https://www.mext.go.jp/", "high"),
    ("https://ncert.nic.in/", "unknown"), ("https://history.state.gov/x", "high"), ("https://www.unesco.org/en", "high"),
    ("https://gov.evil.com/", "unknown"), ("https://notgov.in/", "unknown"), ("https://es.wikipedia.org/wiki/X", "good"),
    ("https://es.wikibooks.org/wiki/X", "fair"), ("https://somebody.medium.com/x", "low"),
])
def test_ratings_work_worldwide(url, tier):
    assert sources.rate(url)["tier"] == tier


def test_every_language_can_be_printed():
    from reportlab.pdfbase.ttfonts import TTFont
    glyphs = TTFont("check", str(_FONTS / "DejaVuSans.ttf")).face.charToGlyph
    samples = {"vi": "ăâđêôơưếộữỷ", "tr": "ğışçöü", "ru": "ёжщъыэюя", "uk": "їєґі", "sw": "ng'ombe", "de": "äöüß", "fr": "œçéèêëîïôùû"}
    for code, words in locale_data.LANGUAGES.items():
        text = "".join(words.values()) + samples.get(code, "")
        assert not {ch for ch in text if ord(ch) not in glyphs and ch != " "}, code
