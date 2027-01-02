"""Levels and languages. Levels use ages because "Grade 9" means different things in different countries."""

from __future__ import annotations

LEVELS: dict[str, dict] = {
    "primary": {
        "label": "Primary (ages 8 to 11)", "wpm": 80, "reading_share": 0.3, "ease": 70,
        "style": "Very short sentences and everyday words. One idea at a time. Examples from home, school, food, animals and games.",
    },
    "lower_secondary": {
        "label": "Lower secondary (ages 11 to 14)", "wpm": 100, "reading_share": 0.33, "ease": 60,
        "style": "Short sentences. Introduce each technical word with a plain meaning and an everyday example.",
    },
    "upper_secondary": {
        "label": "Upper secondary (ages 15 to 18)", "wpm": 115, "reading_share": 0.38, "ease": 50,
        "style": "Clear, direct explanations with correct subject vocabulary. Show the reasoning, not only the result.",
    },
    "undergraduate": {
        "label": "Undergraduate", "wpm": 130, "reading_share": 0.45, "ease": 40,
        "style": "Precise subject vocabulary, defined once. State assumptions, conditions and limits of each claim.",
    },
    "postgraduate": {
        "label": "Postgraduate", "wpm": 140, "reading_share": 0.5, "ease": 25,
        "style": "Assume undergraduate knowledge. Discuss evidence, method and points where experts disagree.",
    },
    "adult": {
        "label": "Adult or professional learners", "wpm": 130, "reading_share": 0.38, "ease": 45,
        "style": "Practical and respectful. Start from tasks learners face at work or in daily life.",
    },
}
DEFAULT_LEVEL = "undergraduate"

# Every language here can be written, searched, timed and printed.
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
    "hi": {"name": "Hindi", "fill": "हर प्रश्न के लिए एक गोला भरें। पक्का न हो तो खाली छोड़ दें। अपना नाम न लिखें।", "sheet": "शीट", "answers": "उत्तर"},
    "ar": {"name": "Arabic", "fill": "ظلّل دائرة واحدة لكل سؤال. اتركها فارغة إن لم تكن متأكدًا. لا تكتب اسمك.", "sheet": "ورقة", "answers": "الإجابات"},
    "zh": {"name": "Chinese (Simplified)", "fill": "每道题涂一个圆圈。不确定就留空。不要写姓名。", "sheet": "答题纸", "answers": "答案"},
}
RIGHT_TO_LEFT = {"ar"}
# The label on every wrong idea a lesson corrects, so nobody takes it for a fact.
MISTAKE = {
    "en": "Common mistake", "es": "Error frecuente", "fr": "Erreur fréquente", "pt": "Erro comum", "de": "Häufiger Irrtum", "it": "Errore comune",
    "id": "Kesalahan umum", "tr": "Yaygın yanılgı", "vi": "Hiểu lầm thường gặp", "sw": "Kosa la kawaida", "ru": "Частая ошибка", "uk": "Поширена помилка",
    "hi": "आम गलती", "ar": "خطأ شائع", "zh": "常见误区",
}


# How a figure is called in its caption and in the text.
FIGURE = {
    "en": "Figure {n}", "es": "Figura {n}", "fr": "Figure {n}", "pt": "Figura {n}", "de": "Abbildung {n}", "it": "Figura {n}", "id": "Gambar {n}", "tr": "Şekil {n}", "vi": "Hình {n}",
    "sw": "Mchoro {n}", "ru": "Рисунок {n}", "uk": "Рисунок {n}", "hi": "चित्र {n}", "ar": "الشكل {n}", "zh": "图{n}",
}


def figure_label(lesson: dict) -> str:
    return FIGURE.get(lesson.get("language") or "en", FIGURE["en"])


def mistake_label(lesson: dict) -> str:
    return MISTAKE.get(lesson.get("language") or "en", MISTAKE["en"])


def level(lesson: dict) -> dict:
    return LEVELS.get(lesson.get("level") or "", LEVELS[DEFAULT_LEVEL])


def language(lesson: dict) -> dict[str, str]:
    return LANGUAGES.get(lesson.get("language") or "en", LANGUAGES["en"])


def students(lesson: dict) -> str:
    """Who the lesson is for, in words, for the prompts."""
    who = level(lesson)["label"]
    extra = (lesson.get("audience") or "").strip()
    return f"{who}. {extra}" if extra else who
