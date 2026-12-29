"""Quizzes answered on phones: what a phone may see, and what it may not."""

import json
import re
import socket
import threading
import urllib.error
import urllib.request
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import db, loop_db, phones, student
from app.main import app
from tests.quizdata import QUESTIONS, TARGETS

A, B = "a" * 32, "b" * 32
RIGHT = {q["id"]: next(o["key"] for o in q["options"] if o["correct"]) for q in QUESTIONS}
WRONG = {q["id"]: next(o["key"] for o in q["options"] if not o["correct"]) for q in QUESTIONS}


@pytest.fixture
def desk():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def phone():
    with TestClient(student.app) as c:
        yield c


@pytest.fixture
def quiz_id(lesson):
    return loop_db.create_quiz(lesson["id"], QUESTIONS, TARGETS)


@pytest.fixture
def code(desk, quiz_id):
    return desk.post(f"/api/quizzes/{quiz_id}/phones").json()["code"]


def look(phone, code, who=A):
    return phone.get(f"/api/join/{code}", headers={"X-Lectern-Phone": who})


def send(phone, code, answers, who=A):
    return phone.post(f"/api/join/{code}", json={"answers": answers}, headers={"X-Lectern-Phone": who})


def test_opening_locks_the_quiz_and_gives_a_code(desk, quiz_id):
    assert desk.get(f"/api/quizzes/{quiz_id}/phones").json()["open"] is False
    s = desk.post(f"/api/quizzes/{quiz_id}/phones").json()
    assert s["open"] and len(s["code"]) == 6 and s["url"] == f"http://192.168.1.20:8421/{s['code']}"
    assert len(s["qr"]) == len(s["qr"][0]) and set("".join(s["qr"])) == {"0", "1"}
    assert loop_db.get_quiz(quiz_id)["frozen_at"]
    assert desk.post(f"/api/quizzes/{quiz_id}/phones").json()["code"] == s["code"]


def test_the_qr_code_scans(desk, quiz_id):
    import cv2
    import numpy as np

    s = desk.post(f"/api/quizzes/{quiz_id}/phones").json()
    cells = np.array([[0 if c == "1" else 255 for c in row] for row in s["qr"]], np.uint8)
    picture = np.pad(np.kron(cells, np.ones((8, 8), np.uint8)), 40, constant_values=255)
    # OpenCV misses about one random code in 150 at any single size, so look at a few, as a camera would.
    seen = {cv2.QRCodeDetector().detectAndDecode(cv2.resize(picture, None, fx=f, fy=f, interpolation=cv2.INTER_AREA))[0] for f in (1, 0.7, 0.5)}
    assert s["url"] in seen


def test_a_phone_never_sees_the_key_before_it_may(desk, phone, quiz_id, code):
    seen = look(phone, code)
    assert seen.status_code == 200 and seen.json()["questions"] and seen.headers["cache-control"] == "no-store"
    after = send(phone, code, RIGHT)
    for text in (seen.text, after.text):
        assert '"key":null' in text and "correct" not in text and "misconception" not in text
        assert not any(q["explanation"] and q["explanation"] in text for q in QUESTIONS)
    desk.post(f"/api/quizzes/{quiz_id}/phones/close")
    key = look(phone, code).json()["key"]
    assert {i: k["right"] for i, k in key.items()} == RIGHT


def test_answers_can_be_shown_straight_away(desk, phone, quiz_id, code):
    desk.put(f"/api/quizzes/{quiz_id}/phones", json={"show_answers": True})
    assert look(phone, code).json()["key"] is None  # still nothing before answering
    assert send(phone, code, WRONG).json()["key"]


def test_one_phone_answers_once_and_retries_are_safe(desk, phone, quiz_id, code):
    assert send(phone, code, RIGHT).status_code == 200
    again = send(phone, code, WRONG)
    assert again.status_code == 200 and again.json()["answers"] == RIGHT
    send(phone, code, WRONG, B)
    r = desk.get(f"/api/quizzes/{quiz_id}/results").json()
    assert r["respondents"] == 2 and r["phones"] == 2 and r["sheets"] == 0 and r["duplicates"] == []


def test_sending_twice_at_once_counts_once(phone, quiz_id, code):
    go = threading.Barrier(6)

    def one():
        go.wait()
        send(phone, code, RIGHT)

    threads = [threading.Thread(target=one) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert phones.count(quiz_id) == 1


def test_phones_and_paper_add_up(desk, phone, quiz_id, code):
    loop_db.add_response(quiz_id, "123456", RIGHT, {})
    send(phone, code, WRONG)
    r = desk.get(f"/api/quizzes/{quiz_id}/results").json()
    assert (r["sheets"], r["phones"], r["respondents"]) == (1, 1, 2)


def test_skipped_questions_count_as_blank(desk, phone, quiz_id, code):
    first = QUESTIONS[0]["id"]
    assert send(phone, code, {first: "A"}).status_code == 200
    counts = desk.get(f"/api/quizzes/{quiz_id}/results").json()["counts"]
    assert counts[first]["A"] == 1 and counts[QUESTIONS[1]["id"]]["blank"] == 1


def test_a_closed_quiz_takes_nothing_more(desk, phone, quiz_id, code):
    desk.post(f"/api/quizzes/{quiz_id}/phones/close")
    assert send(phone, code, RIGHT).status_code == 409
    shown = look(phone, code).json()
    assert shown["open"] is False and shown["questions"] == [] and shown["key"] is None
    assert desk.post(f"/api/quizzes/{quiz_id}/phones").json()["code"] == code
    assert send(phone, code, RIGHT).status_code == 200


def test_a_forgotten_quiz_closes_itself(phone, quiz_id, code, monkeypatch):
    phones.change_link(quiz_id, opened_at=1.0)
    assert look(phone, code).json()["open"] is False and send(phone, code, RIGHT).status_code == 409
    assert not phones.is_open(phones.get_link(quiz_id))


@pytest.mark.parametrize("answers", [{}, {"Q1": None}, {"Q99": "A"}, {"Q1": "E"}, {"Q1": "<b>"}, {str(i): "A" for i in range(40)}])
def test_bad_answers_are_refused(phone, code, answers):
    assert send(phone, code, answers).status_code == 422


def test_bad_tokens_codes_and_sizes_are_refused(phone, code):
    assert send(phone, code, RIGHT, "x").status_code == 422
    assert phone.post(f"/api/join/{code}", json={"answers": RIGHT}).status_code == 422
    assert look(phone, "ZZZZZZ").status_code == 404 and look(phone, "%27OR1").status_code == 404
    assert look(phone, code.lower()).status_code == 200
    assert phone.post(f"/api/join/{code}", content=b"x" * 9000, headers={"X-Lectern-Phone": A}).status_code == 413


def test_the_token_is_not_stored(phone, quiz_id, code):
    send(phone, code, RIGHT)
    assert A not in json.dumps(loop_db.list_responses(quiz_id))


def test_phones_reach_nothing_else(phone, quiz_id, lesson, code):
    """Every address of the teacher's app, tried from a phone."""
    known = {"lesson_id": lesson["id"], "quiz_id": quiz_id, "layer": "facts", "kind": "bundle", "action": "apply", "step": "draft"}
    tried = 0
    for path, methods in app.openapi()["paths"].items():
        url = re.sub(r"{(\w+)}", lambda m: str(known.get(m[1], "1")), path)
        for method in methods:
            got = phone.request(method.upper(), url, **({"json": {}} if method != "get" else {}))
            assert got.status_code in (404, 405, 413), f"{method} {url} gave {got.status_code}"
            tried += 1
    assert tried > 40
    assert db.get_lesson(lesson["id"]) and loop_db.get_quiz(quiz_id)
    for path in ("/openapi.json", "/docs", "/redoc"):
        assert "openapi" not in phone.get(path).text.lower()


def test_deleting_the_quiz_ends_the_link(desk, phone, quiz_id, code):
    desk.delete(f"/api/quizzes/{quiz_id}")
    assert look(phone, code).status_code == 404


def test_a_computer_off_the_network_is_told_so(desk, quiz_id, monkeypatch):
    monkeypatch.setattr(phones, "address", lambda: None)
    monkeypatch.setattr(phones, "settings", replace(phones.settings, student_port=8421))
    r = desk.post(f"/api/quizzes/{quiz_id}/phones")
    assert r.status_code == 409 and "network" in r.json()["detail"] and not loop_db.get_quiz(quiz_id)["frozen_at"]


def test_a_server_without_an_address_says_what_to_set(desk, quiz_id, monkeypatch):
    monkeypatch.setattr(phones, "settings", replace(phones.settings, student_port=0, student_url=""))
    r = desk.post(f"/api/quizzes/{quiz_id}/phones")
    assert r.status_code == 409 and "STUDENT_URL" in r.json()["detail"]


@pytest.fixture
def port(monkeypatch):
    with socket.socket() as s:
        s.bind(("", 0))
        n = s.getsockname()[1]
    monkeypatch.setattr(student, "settings", replace(student.settings, student_port=n))
    yield n
    student.stop()


def test_the_students_server_starts_when_a_quiz_opens(desk, quiz_id, port):
    with pytest.raises(urllib.error.URLError):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/join/AAAAAA", timeout=2)
    code = desk.post(f"/api/quizzes/{quiz_id}/phones").json()["code"]
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/join/{code}", timeout=5) as r:
        assert json.load(r)["open"] is True
    student.start()  # a second quiz uses the same server


def test_a_taken_port_is_explained(desk, quiz_id, port):
    with socket.socket() as other:
        other.bind(("0.0.0.0", port))
        other.listen()
        r = desk.post(f"/api/quizzes/{quiz_id}/phones")
    assert r.status_code == 409 and "STUDENT_PORT" in r.json()["detail"]


def test_phone_answers_are_filed_under_the_class_that_is_answering(desk, phone, quiz_id):
    first, second = (desk.post("/api/classes", json={"name": db.new_id()}).json()["id"] for _ in range(2))
    s = desk.post(f"/api/quizzes/{quiz_id}/phones?class_id={first}").json()
    assert s["class_id"] == first
    assert send(phone, s["code"], WRONG).status_code == 200
    desk.post(f"/api/quizzes/{quiz_id}/phones/close")
    assert desk.post(f"/api/quizzes/{quiz_id}/phones?class_id={second}").json()["code"] == s["code"]
    assert send(phone, s["code"], RIGHT, B).status_code == 200
    send(phone, s["code"], RIGHT)  # the first phone again: nothing changes
    results = desk.get(f"/api/quizzes/{quiz_id}/results").json()
    assert [(c["class_id"], c["respondents"]) for c in results["classes"]] == [(first, 1), (second, 1)] and results["phones"] == 2
    assert "class_id" not in look(phone, s["code"]).text  # phones aren't told
    assert desk.post(f"/api/quizzes/{quiz_id}/phones?class_id=ghost").status_code == 404
    desk.delete(f"/api/classes/{second}")
    assert desk.get(f"/api/quizzes/{quiz_id}/phones").json()["class_id"] is None
