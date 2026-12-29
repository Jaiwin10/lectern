from app import matching, research

BOOK = ["Chloroplasts capture light and make glucose in the leaves.", "Rivers carry sediment to the sea.", "Кошка спит на диване, а собаки лают во дворе."]


def best(query):
    fit = matching.score(BOOK, query)
    return int(fit.argmax()) if fit.any() else None


def test_words_match_in_other_forms():
    assert best("chloroplast") == 0 and best("captured lights") == 0 and best("собака лаяла") == 2
    assert best("volcano") is None and best("") is None and list(matching.score([], "x")) == []


def test_scores_compare_across_queries():
    assert 0 < matching.score(BOOK, "river volcano magma eruption").max() < matching.score(BOOK, "rivers sediment").max() <= 1


def page():
    filler = [f"Paragraph {n} is about the history of the town and its many markets. It goes on for a while. " * 3 for n in range(40)]
    filler[20] += "The bridge was opened by the mayor in 1897."
    filler[33] = "Notes. " + "This long paragraph never ends and keeps repeating itself. " * 60 + "The tower is 84 metres tall."
    return "The town is old and lies on a wide river near the sea.\n\n" + "\n\n".join(filler)


def test_an_excerpt_keeps_the_answers_even_in_very_long_paragraphs():
    short = research.select_relevant(page(), ["when was the bridge opened", "how tall is the tower"], 900)
    assert len(short) <= 900 and "in 1897" in short and "84 metres" in short
    assert short.startswith("The town is old") and short.index("1897") < short.index("84 metres")  # in the page's own order


def test_short_pages_are_kept_whole_and_odd_ones_do_not_fail():
    text = "One paragraph that is long enough to keep around.\n\nAnother paragraph that is also long enough to keep."
    assert research.select_relevant(text, ["anything"], 500) == text
    assert research.select_relevant("", ["x"], 500) == ""
    assert len(research.select_relevant("x" * 9000, ["y"], 1000)) <= 1000
    other = research.select_relevant(page(), ["¿Cuándo?"], 600)  # nothing in common: the start of the page
    assert other.startswith("The town is old") and 300 < len(other) <= 600
