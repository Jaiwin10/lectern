"""Counting and finding words in every supported script."""

from app import documents, timing
from app.scripts import count_words, terms


def test_hindi_words_are_not_cut_at_vowel_signs():
    assert count_words("पौधे सूर्य की ऊर्जा से भोजन बनाते हैं") == 8


def test_arabic_vowel_marks_do_not_split_words():
    assert count_words("تَمتَصُّ الجُذورُ الماءَ") == 3 and terms("الجُذورُ") == terms("الجذور")


def test_chinese_is_counted_by_characters():
    assert count_words("植物利用光能把水和二氧化碳变成葡萄糖") == 11 and count_words("CO2 进入叶片") == 1 + 2


def test_english_counts_are_unchanged():
    assert count_words("The plant's leaves take in 25 litres, well-lit.") == 8


def test_chinese_and_hindi_uploads_can_be_searched():
    for text, query in (("植物的光合作用发生在叶绿体中，需要光能。" * 8, "光合作用"), ("प्रकाश संश्लेषण क्लोरोप्लास्ट में होता है। " * 8, "प्रकाश संश्लेषण"), ("يحدث التمثيل الضوئي في الأوراق. " * 8, "التمثيل الضوئي")):
        doc = documents.add("note.txt", (text + "\n\n" + "Something else entirely. " * 20).encode())
        hit = documents.search([doc["id"]], query, 1)
        assert hit and query.split()[0][:3] in hit[0]["text"]


def test_a_chinese_lesson_gets_a_sensible_length():
    lesson = "## 光（10 min）\n" + "植物利用光能把水和二氧化碳变成葡萄糖。" * 60
    assert 400 < timing.estimate(lesson, 45)["words"] < 900
