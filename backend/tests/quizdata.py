"""A small valid quiz used by several tests."""

import copy

TARGETS = [
    {"id": "enc", "text": "POST is encrypted", "heading": "GET and POST (12 min)", "excerpt": "POST sends data in the body [S1]."},
    {"id": "idem", "text": "Repeating a POST is always safe", "heading": "", "excerpt": ""},
    {"id": "err", "text": "A 404 means the server crashed", "heading": "", "excerpt": ""},
]


def q(n, text, *tags):
    options = [{"key": "A", "text": f"right {n}", "correct": True, "misconception_id": None}]
    for key, tag in zip("BCD", (*tags, None, None, None)):
        options.append({"key": key, "text": f"wrong {key}{n}", "correct": False, "misconception_id": tag})
    return {"id": f"Q{n}", "text": text, "options": options, "explanation": "Because."}


QUESTIONS = [
    q(1, "What hides a password?", "enc", "idem"),
    q(2, "Is POST private?", "enc"),
    q(3, "You press Buy twice. What may happen?", "idem"),
    q(4, "A page is missing. What is sent?", "err"),
    q(5, "Who caused a 404?", "err"),
]
SECOND = [{**copy.deepcopy(x), "text": "New: " + x["text"]} for x in QUESTIONS]


def quiz(**kw):
    return {"questions": copy.deepcopy(QUESTIONS), "misconceptions": copy.deepcopy(TARGETS), "excluded": [], **kw}
