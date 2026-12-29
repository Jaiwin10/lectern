"""Levels and languages. Levels use ages because "Grade 9" means different things in different countries."""

from __future__ import annotations

LEVELS: dict[str, dict] = {
    "primary": {
        "label": "Primary (ages 8 to 11)", "wpm": 80, "reading_share": 0.35, "ease": 70,
        "style": "Very short sentences and everyday words. One idea at a time. Examples from home, school, food, animals and games.",
    },
    "lower_secondary": {
        "label": "Lower secondary (ages 11 to 14)", "wpm": 100, "reading_share": 0.4, "ease": 60,
        "style": "Short sentences. Introduce each technical word with a plain meaning and an everyday example.",
    },
    "upper_secondary": {
        "label": "Upper secondary (ages 15 to 18)", "wpm": 115, "reading_share": 0.45, "ease": 50,
        "style": "Clear, direct explanations with correct subject vocabulary. Show the reasoning, not only the result.",
    },
    "undergraduate": {
        "label": "Undergraduate", "wpm": 130, "reading_share": 0.55, "ease": 40,
        "style": "Precise subject vocabulary, defined once. State assumptions, conditions and limits of each claim.",
    },
    "postgraduate": {
        "label": "Postgraduate", "wpm": 140, "reading_share": 0.55, "ease": 25,
        "style": "Assume undergraduate knowledge. Discuss evidence, method and points where experts disagree.",
    },
    "adult": {
        "label": "Adult or professional learners", "wpm": 130, "reading_share": 0.45, "ease": 45,
        "style": "Practical and respectful. Start from tasks learners face at work or in daily life.",
    },
}
DEFAULT_LEVEL = "undergraduate"

# Every language here can be written, searched, timed and printed. Scripts that need
# special fonts or shaping (Hindi, Arabic, Chinese...) wait until all four work.
LANGUAGES: dict[str, dict[str, str]] = {
    "en": {"name": "English", "fill": "Fill in one circle for each question. Leave it empty if you are not sure. Do not write your name.", "sheet": "Sheet", "answers": "Answers"},
    "es": {"name": "Spanish", "fill": "Rellena un círculo por pregunta. Déjalo vacío si no lo sabes. No escribas tu nombre.", "sheet": "Hoja", "answers": "Respuestas"},
    "fr": {"name": "French", "fill": "Remplis un cercle par question. Laisse vide si tu ne sais pas. N'écris pas ton nom.", "sheet": "Feuille", "answers": "Réponses"},
    "pt": {"name": "Portuguese", "fill": "Preencha um círculo por pergunta. Deixe em branco se não souber. Não escreva seu nome.", "sheet": "Folha", "answers": "Respostas"},
    "de": {"name": "German", "fill": "Fülle pro Frage einen Kreis aus. Lass ihn leer, wenn du unsicher bist. Schreib keinen Namen auf.", "sheet": "Blatt", "answers": "Antworten"},
    "it": {"name": "Italian", "fill": "Riempi un cerchio per ogni domanda. Lascialo vuoto se non sai. Non scrivere il tuo nome.", "sheet": "Foglio", "answers": "Risposte"},
    "id": {"name": "Indonesian", "fill": "Hitamkan satu lingkaran untuk setiap soal. Kosongkan jika tidak yakin. Jangan tulis nama.", "sheet": "Lembar", "answers": "Jawaban"},
    "tr": {"name": "Turkish", "fill": "Her soru için bir daire doldurun. Emin değilseniz boş bırakın. Adınızı yazmayın.", "sheet": "Sayfa", "answers": "Cevaplar"},
    "vi": {"name": "Vietnamese", "fill": "Tô một ô tròn cho mỗi câu hỏi. Để trống nếu không chắc. Không viết tên.", "sheet": "Phiếu", "answers": "Trả lời"},
    "sw": {"name": "Swahili", "fill": "Jaza duara moja kwa kila swali. Acha wazi kama huna uhakika. Usiandike jina lako.", "sheet": "Karatasi", "answers": "Majibu"},
    "ru": {"name": "Russian", "fill": "Закрасьте один кружок для каждого вопроса. Оставьте пустым, если не уверены. Не пишите имя.", "sheet": "Лист", "answers": "Ответы"},
    "uk": {"name": "Ukrainian", "fill": "Зафарбуйте один кружок для кожного питання. Залиште порожнім, якщо не впевнені. Не пишіть ім'я.", "sheet": "Аркуш", "answers": "Відповіді"},
}


def level(lesson: dict) -> dict:
    return LEVELS.get(lesson.get("level") or "", LEVELS[DEFAULT_LEVEL])


def language(lesson: dict) -> dict[str, str]:
    return LANGUAGES.get(lesson.get("language") or "en", LANGUAGES["en"])


def students(lesson: dict) -> str:
    """Who the lesson is for, in words, for the prompts."""
    who = level(lesson)["label"]
    extra = (lesson.get("audience") or "").strip()
    return f"{who}. {extra}" if extra else who
