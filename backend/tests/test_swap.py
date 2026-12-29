"""Students teaching each other, and the teacher's guess."""

import random
import time

import pytest

from app import loop_db, swap
from tests.quizdata import QUESTIONS, TARGETS, quiz
from tests.test_phones import RIGHT, WRONG, code, desk, look, phone, quiz_id, send  # noqa: F401

IDS = [q["id"] for q in QUESTIONS]


def person(*wrong):
    return {i: WRONG[i] if i in wrong else RIGHT[i] for i in IDS}


def token(n):
    return f"{n:032x}"


def test_opposites_are_matched_so_both_teach():
    people = {"a": person("Q1"), "b": person("Q3"), "c": person("Q1"), "d": person("Q3")}
    groups = swap.match(quiz(), people, seed=1)
    assert len(groups) == 2
    for g in groups:
        one, two = g["members"]
        assert {one["gets"], two["gets"]} == {"Q1", "Q3"} and one["gives"] == two["gets"] and two["gives"] == one["gets"]


@pytest.mark.parametrize("n", [2, 3, 7, 30, 31, 81, 161])
def test_everyone_gets_a_partner_and_only_explains_what_they_had_right(n):
    r = random.Random(n)
    people = {f"p{i}": {q: r.choice(["A", "B", "C", "D", None]) if r.random() < 0.6 else RIGHT[q] for q in IDS} for i in range(n)}
    start = time.time()
    groups = swap.match(quiz(), people, seed=2)
    assert time.time() - start < 5
    members = [m for g in groups for m in g["members"]]
    assert sorted(m["id"] for m in members) == sorted(people) and [g["n"] for g in groups] == list(range(1, len(groups) + 1))
    assert all(2 <= len(g["members"]) <= 3 for g in groups)
    for g in groups:
        for m in g["members"]:
            others = [o for o in g["members"] if o is not m]
            if m["gives"]:
                assert people[m["id"]][m["gives"]] == RIGHT[m["gives"]] and any(o["gets"] == m["gives"] for o in others)
            if m["gets"]:
                assert people[m["id"]][m["gets"]] != RIGHT[m["gets"]] and any(o["gives"] == m["gets"] for o in others)
            assert m["gives"] or m["gets"] or m["compare"]


def test_matching_beats_pairing_at_random():
    r = random.Random(5)
    people = {f"p{i}": person(*r.sample(IDS, r.choice([1, 2, 3]))) for i in range(30)}
    both = lambda groups: sum(all(m["gives"] and m["gets"] for m in g["members"]) for g in groups)  # noqa: E731
    assert both(swap.match(quiz(), people, seed=1)) == 15


def test_two_people_who_agree_compare_reasons():
    for people in ({"a": person(), "b": person()}, {"a": person(*IDS), "b": person(*IDS)}):
        members = swap.match(quiz(), people)[0]["members"]
        assert all(m["compare"] and not m["gives"] and not m["gets"] for m in members)


def test_the_whole_swap(desk, phone, quiz_id, code):  # noqa: F811
    send(phone, code, person("Q1"), token(1))
    send(phone, code, person("Q3"), token(2))
    s = desk.post(f"/api/quizzes/{quiz_id}/swap").json()
    assert s["open"] is False and s["swap"]["state"] == "talk" and s["swap"]["groups"] == s["swap"]["both_ways"] == 1
    a, b = (look(phone, code, token(n)).json() for n in (1, 2))
    assert a["key"] is None and b["key"] is None  # nothing given away while they talk
    assert a["swap"]["number"] == b["swap"]["number"] == 1
    assert a["swap"]["gets"] == b["swap"]["gives"] == "Q1" and a["swap"]["gives"] == b["swap"]["gets"] == "Q3"
    assert send(phone, code, RIGHT, token(3)).status_code == 409

    def again(n, key):
        return phone.post(f"/api/join/{code}/again", json={"answer": key}, headers={"X-Lectern-Phone": token(n)})

    assert again(1, RIGHT["Q1"]).status_code == 409  # not asked yet
    desk.post(f"/api/quizzes/{quiz_id}/swap/again")
    assert again(1, RIGHT["Q1"]).json()["swap"]["done"] is True
    assert again(2, WRONG["Q3"]).status_code == 200
    again(2, RIGHT["Q3"])  # the first try counts
    r = desk.get(f"/api/quizzes/{quiz_id}/results").json()
    assert (r["swap"]["asked"], r["swap"]["answered"], r["swap"]["right"]) == (2, 2, 1)
    assert r["swap"]["ideas"]["enc"] == {"asked": 1, "still": 0} and r["swap"]["ideas"]["idem"] == {"asked": 1, "still": 1}
    assert r["counts"]["Q1"][WRONG["Q1"]] == 1  # the first answers are untouched
    desk.post(f"/api/quizzes/{quiz_id}/swap/done")
    assert look(phone, code, token(1)).json()["key"] and again(1, "A").status_code == 409


def test_it_only_starts_when_it_can_help(desk, phone, quiz_id, code):  # noqa: F811
    url = f"/api/quizzes/{quiz_id}/swap"
    send(phone, code, person("Q1"), token(1))
    assert "two phones" in desk.post(url).json()["detail"]
    assert look(phone, code, token(9)).json()["open"] is True  # a refusal leaves the quiz open
    send(phone, code, person("Q3"), token(2))
    desk.put(f"/api/quizzes/{quiz_id}/phones", json={"show_answers": True})
    assert "already seen" in desk.post(url).json()["detail"]
    desk.post(f"/api/quizzes/{quiz_id}/phones/close")
    assert desk.post(url).status_code == 409 and desk.post(url + "/again").status_code == 409


def test_paper_and_earlier_sittings_are_left_out(desk, phone, quiz_id, code):  # noqa: F811
    loop_db.add_response(quiz_id, "123456", person("Q1"), {})
    for n in (1, 2, 3):
        send(phone, code, person("Q1") if n % 2 else person("Q3"), token(n))
    from app import db
    from app.schema import responses

    first = next(r for r in loop_db.list_responses(quiz_id) if r["source"] == "phone")
    with db.write() as conn:
        conn.execute(responses.update().where(responses.c.id == first["id"]).values(created_at=time.time() - 86_400))
    desk.post(f"/api/quizzes/{quiz_id}/swap")
    members = [m["id"] for g in swap.get(quiz_id)["groups"] for m in g["members"]]
    assert len(members) == 2 and first["id"] not in members


def test_a_forgotten_swap_ends_and_reopening_ends_it(desk, phone, quiz_id, code, monkeypatch):  # noqa: F811
    for n in (1, 2):
        send(phone, code, person(f"Q{n}"), token(n))
    desk.post(f"/api/quizzes/{quiz_id}/swap")
    monkeypatch.setattr(swap, "LASTS", -1)
    assert look(phone, code, token(1)).json()["key"]
    monkeypatch.undo()
    desk.post(f"/api/quizzes/{quiz_id}/phones")
    assert swap.get(quiz_id)["state"] == "done"


def test_a_guess_is_only_taken_before_answers(desk, phone, quiz_id, code):  # noqa: F811
    url = f"/api/quizzes/{quiz_id}/guess"
    good = {t["id"]: 30 for t in TARGETS}
    assert desk.put(url, json={"guess": good}).json()["guess"] == good
    for bad in ({}, {"nope": 10}, {"enc": 101}, {"enc": -1}):
        assert desk.put(url, json={"guess": bad}).status_code == 422
    send(phone, code, RIGHT)
    assert desk.put(url, json={"guess": good}).status_code == 409
    assert desk.get(f"/api/quizzes/{quiz_id}/results").json()["guess"] == good


def test_back_to_back_classes_are_never_mixed(desk, phone, quiz_id):  # noqa: F811
    """Two classes take the same quiz in one morning."""
    first, second = (desk.post("/api/classes", json={"name": f"{quiz_id} {n}"}).json()["id"] for n in "AB")
    opened = f"/api/quizzes/{quiz_id}/phones?class_id="
    code = desk.post(opened + first).json()["code"]  # noqa: F811
    for n in (1, 2):
        send(phone, code, person(f"Q{n}"), token(n))
    desk.post(f"/api/quizzes/{quiz_id}/swap")
    desk.post(f"/api/quizzes/{quiz_id}/swap/again")
    for n in (1, 2):
        phone.post(f"/api/join/{code}/again", json={"answer": "A"}, headers={"X-Lectern-Phone": token(n)})
    desk.post(f"/api/quizzes/{quiz_id}/swap/done")

    desk.post(opened + second)
    for n in (3, 4, 5):
        send(phone, code, person(f"Q{n}"), token(n))
    s = desk.post(f"/api/quizzes/{quiz_id}/swap").json()
    assert s["swap"]["groups"] == 1 and s["swap"]["asked"] == 3
    assert look(phone, code, token(3)).json()["swap"] and look(phone, code, token(1)).json()["swap"] is None
    assert look(phone, code, token(1)).json()["key"]  # the first class keeps its answers
    of = lambda c: desk.get(f"/api/quizzes/{quiz_id}/results?class_id={c}").json()["swap"]  # noqa: E731
    assert (of(first)["asked"], of(first)["answered"], of(first)["right"]) == (2, 2, 2)
    assert (of(second)["asked"], of(second)["answered"]) == (3, 0)


def test_three_people_who_each_missed_something_different_all_get_help():
    for seed in range(40):  # it used to depend on the order they were drawn in
        people = {f"p{n}": person(f"Q{n}") for n in (3, 4, 5)}
        group, = swap.match(quiz(), people, seed=seed)
        assert {m["gets"] for m in group["members"]} == {"Q3", "Q4", "Q5"} == {m["gives"] for m in group["members"]}
        assert all(m["gives"] != m["gets"] for m in group["members"])


def test_matching_a_full_class_is_quick():
    rng = random.Random(1)
    people = {f"p{n}": person(*rng.sample(IDS, rng.randint(0, 5))) for n in range(61)}
    start = time.monotonic()
    groups = swap.match(quiz(), people, seed=1)
    assert sum(len(g["members"]) for g in groups) == 61 and time.monotonic() - start < 3
