import numpy as np
import pytest

from app import scan, sheets
from app.quiz import KEYS
from tests.photos import mark, pages, photograph
from tests.quizdata import quiz

QUIZ = quiz(id="abc123def456")


@pytest.fixture(scope="module")
def blank():
    return pages(sheets.build_pdf("HTTP requests: x² & <tags>", QUIZ, 1))[0]


def read(jpg):
    return scan.read_sheet(scan.images_from("p.jpg", jpg)[0])


PENS = [(40, 30, 30), (150, 60, 30), (50, 40, 200), (110, 110, 110)]  # black, blue, red, pencil (BGR)


@pytest.mark.parametrize("seed", range(24))
def test_reads_photos_in_varied_conditions(blank, seed):
    rng = np.random.default_rng(seed)
    page, want = blank.copy(), {}
    for q in range(5):
        choice = rng.choice([*KEYS, None])
        want[f"Q{q + 1}"] = choice
        if choice:
            mark(page, q, choice, rng, colour=PENS[seed % 4])
    jpg = photograph(
        page, rng, angle=[None, 90, 180, 200][seed % 4], tilt=rng.uniform(0, .08), shade=rng.uniform(0, .65),
        blur=rng.uniform(.5, 1.8), noise=rng.uniform(1, 9), curl=rng.uniform(0, 1.5), quality=int(rng.integers(55, 95)),
        height=int(rng.integers(1700, 2800)),
    )
    sheet = read(jpg)
    assert sheet.quiz_id == QUIZ["id"] and len(sheet.sheet_no) == 6
    assert sheet.answers == want and sheet.review == {}


def test_unclear_marks_go_to_the_teacher(blank):
    rng = np.random.default_rng(1)
    page = blank.copy()
    mark(page, 0, "A", rng)
    mark(page, 0, "C", rng)
    mark(page, 1, "B", rng, style="tick")
    mark(page, 2, "D", rng)
    sheet = read(photograph(page, rng))
    assert sheet.review["Q1"]["marks"] == ["A", "C"]
    assert sheet.review["Q2"]["marks"] == ["B"]
    assert sheet.review["Q1"]["crop"].startswith("data:image/png;base64,")
    assert sheet.answers == {"Q3": "D", "Q4": None, "Q5": None}


def test_bad_photos_say_what_is_wrong(blank):
    rng = np.random.default_rng(2)
    desk = np.full((1200, 900, 3), 128, np.uint8)
    with pytest.raises(scan.ScanError, match="No answer sheet"):
        scan.read_sheet(desk)
    with pytest.raises(scan.ScanError, match="cut off"):
        scan.read_sheet(blank[:, : int(blank.shape[1] * .8)])
    with pytest.raises(scan.ScanError, match="More than one"):
        scan.read_sheet(np.hstack([blank, blank]))
    with pytest.raises(scan.ScanError, match="isn't a photo"):
        scan.images_from("notes.txt", b"hello")
    with pytest.raises(scan.ScanError, match="PDF couldn't be opened"):
        scan.images_from("x.pdf", b"%PDF-1.4 broken")
    with pytest.raises(scan.ScanError, match="code"):
        smudged = blank.copy()
        from tests.photos import at
        (x0, y0), (x1, y1) = at(blank, 110, 13), at(blank, 130, 49)
        smudged[y0:y1, x0:x1] = 60
        scan.read_sheet(smudged)
    assert rng is not None


def test_scanned_pdf_has_one_sheet_per_page():
    pdf = sheets.build_pdf("HTTP", QUIZ, 3)
    read_back = [scan.read_sheet(i) for i in scan.images_from("scan.pdf", pdf)]
    assert len({s.sheet_no for s in read_back}) == 3
    assert all(set(s.answers.values()) == {None} for s in read_back)


def test_long_questions_still_leave_a_readable_strip():
    long = quiz(id="abc123def456")
    for q in long["questions"]:
        q["text"] = "Consider the following case carefully. " * 12
        for o in q["options"]:
            o["text"] = o["text"] + " and a longer reason that runs on" * 4
    found = pages(sheets.build_pdf("Long", long, 1))
    assert len(found) > 1
    assert scan.read_sheet(found[-1]).quiz_id == long["id"]


def test_question_pages_without_a_strip_are_not_answers():
    with pytest.raises(scan.ScanError, match="No answer sheet"):
        scan.read_sheet(np.full((2000, 1400, 3), 255, np.uint8))
