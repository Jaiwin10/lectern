import time

import pytest
from fastapi.testclient import TestClient

from app import classes, courses, db, llm, loop_db, plan_prompts, planner, prompts
from app.main import app
from tests.test_classes import believers, frozen
from tests.test_planner import RAW

MAP = {"lessons": [
    {"title": "Sound waves", "objective": "Describe a sound wave using pitch and loudness.", "needs": []},
    {"title": "Speed of sound", "objective": "Calculate the speed of sound from an echo.", "needs": [1]},
    {"title": "Music and pitch", "objective": "Explain why strings of different lengths sound different.", "needs": [2]},
    {"title": "Hearing", "objective": "Explain how the ear turns sound into signals.", "needs": [1]}]}
SETTINGS = {"level": "lower_secondary", "minutes": 50, "language": "es", "country": "", "audience": "", "document_ids": []}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: MAP)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def course(client):
    row = courses.create("Sound", "Waves, speed, music and hearing for beginners.", SETTINGS, None)
    courses.make_map(None, row["id"])
    return courses.get(row["id"])


def entries(course, **changes):
    out = [{k: e[k] for k in ("id", "title", "objective", "needs")} for e in course["entries"]]
    for i, change in changes.items():
        out[int(i[1:])].update(change)
    return out


def test_map_links_only_backwards(course):
    a, b, c, d = course["entries"]
    assert b["needs"] == [a["id"]] and c["needs"] == [b["id"]]
    assert [e["title"] for e in courses.before(course["entries"], c["id"])] == ["Sound waves", "Speed of sound"]
    assert courses.before(course["entries"], a["id"]) == []


def test_a_link_to_a_later_lesson_is_refused_by_name(course):
    a, _, c, _ = course["entries"]
    with pytest.raises(courses.CourseError, match="“Sound waves” depends on “Music and pitch”, which comes later"):
        courses.edit(course, entries(course, e0={"needs": [c["id"]]}))
    with pytest.raises(courses.CourseError, match="at the same time"):
        courses.edit(course, entries(course, e0={"needs": [a["id"]]}))
    with pytest.raises(courses.CourseError, match="isn't in this course"):
        courses.edit(course, entries(course, e0={"needs": ["ghost"]}))
    with pytest.raises(courses.CourseError, match="same title"):
        courses.edit(course, entries(course, e1={"title": "sound WAVES"}))


def test_bad_map_is_retried_then_explained(monkeypatch):
    asked = []

    def ai(system, prompt, **k):
        asked.append(prompt)
        return {"lessons": [{"title": "One thing", "objective": "Explain the first thing well.", "needs": [2]}, {"title": "Two things", "objective": "Explain the second thing well.", "needs": []}]}
    monkeypatch.setattr(llm, "complete_json", ai)
    row = courses.create("C", "Some syllabus text here.", SETTINGS, None)
    with pytest.raises(courses.CourseError, match="comes later"):
        courses.make_map(None, row["id"])
    assert len(asked) == 3 and "comes later" in asked[1] and courses.get(row["id"])["entries"] == []


def test_lessons_keep_their_place(client, course):
    first = course["entries"][0]
    lesson = courses.start_lesson(course, first["id"])
    assert (lesson["minutes"], lesson["language"], lesson["course_id"]) == (50, "es", course["id"])
    course = courses.get(course["id"])
    with pytest.raises(courses.CourseError, match="already been started"):
        courses.start_lesson(course, first["id"])
    with pytest.raises(courses.CourseError, match="already has a lesson"):
        courses.edit(course, [{**e, "needs": []} for e in entries(course)[1:]])
    courses.edit(course, entries(course, e0={"title": "Waves of sound"}))
    assert courses.get(course["id"])["entries"][0]["lesson_id"] == lesson["id"]
    assert client.post(f"/api/courses/{course['id']}/map").status_code == 409
    db.delete_lesson(lesson["id"])  # then it can be started again
    assert courses.view(courses.get(course["id"]))["entries"][0]["state"] == "none"
    assert courses.start_lesson(courses.get(course["id"]), first["id"])["id"] != lesson["id"]


def test_weak_ideas_reach_the_next_lesson(client, course):
    klass = classes.create(db.new_id())["id"]
    courses.update(course["id"], class_id=klass)
    first = courses.start_lesson(courses.get(course["id"]), course["entries"][0]["id"])
    quiz_id = frozen(first)
    client.put(f"/api/quizzes/{quiz_id}/totals?class_id={klass}", json=believers(12, 8))
    view = client.get(f"/api/courses/{course['id']}").json()["entries"]
    assert view[0]["weak"] == [{"text": "POST is encrypted", "status": "still_common"}] and view[0]["refresh"] == []
    assert view[1]["refresh"] == view[2]["refresh"] == ["POST is encrypted"]  # also through another lesson
    third = courses.start_lesson(courses.get(course["id"]), course["entries"][2]["id"])
    known = third["taught_before"]
    assert [x["title"] for x in known["lessons"]] == ["Sound waves", "Speed of sound"]
    assert known["weak"] == [{"text": "POST is encrypted", "lesson": "Sound waves"}]
    text = plan_prompts.plan_prompt(third, [])
    assert "don't teach it again" in text and '"refresher"' in text and "POST is encrypted" in text
    # Another class hasn't shown this problem, so nothing is carried over.
    courses.update(course["id"], class_id=classes.create(db.new_id())["id"])
    assert courses.view(courses.get(course["id"]))["entries"][3]["refresh"] == []


def test_plan_must_include_the_refresher(course, monkeypatch):
    lesson = {**courses.start_lesson(course, course["entries"][0]["id"]), "taught_before": {"lessons": [], "weak": [{"text": "x", "lesson": "y"}]}}
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: RAW)
    with pytest.raises(planner.PlanError, match="refresher"):
        planner.make(lesson)
    better = {**RAW, "sections": [RAW["sections"][0], {"title": "Repaso", "kind": "refresher", "minutes": 20, "covers": "r"}, *RAW["sections"][1:]]}
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: better)
    plan = planner.make(lesson)
    refresher = next(s for s in plan["sections"] if s["kind"] == "refresher")
    assert refresher["minutes"] <= 12 and sum(s["minutes"] for s in plan["sections"]) == 50
    assert "refresher:" in prompts.WRITER_PROMPT


def test_routes(client):
    made = client.post("/api/courses", json={"title": "Sound", "syllabus": "Waves, speed, music and hearing.", "level": "primary"})
    assert made.status_code == 202
    cid = made.json()["id"]
    for _ in range(200):
        if client.get(f"/api/jobs/{made.json()['job']['id']}").json()["status"] == "done":
            break
        time.sleep(0.01)
    body = client.get(f"/api/courses/{cid}").json()
    assert [e["state"] for e in body["entries"]] == ["none"] * 4
    assert client.put(f"/api/courses/{cid}", json={"title": "Sound and hearing"}).json()["title"] == "Sound and hearing"
    assert client.put(f"/api/courses/{cid}", json={"class_id": "ghost"}).status_code == 404
    assert client.post("/api/courses", json={"title": "Sound", "syllabus": "Waves, speed, music and hearing.", "level": "x"}).status_code == 422
    assert any(c["id"] == cid and c["lessons"] == 4 for c in client.get("/api/courses").json())
    assert client.delete(f"/api/courses/{cid}").status_code == 204 and client.get(f"/api/courses/{cid}").status_code == 404


def test_deleting_a_class_frees_the_course(course):
    klass = classes.create(db.new_id())["id"]
    courses.update(course["id"], class_id=klass)
    classes.delete(klass)
    assert courses.get(course["id"])["class_id"] is None and loop_db.list_quizzes("none") == []


def gaps(missing=(), extra=()):
    def ai(system, prompt, **k):
        return {"missing": list(missing), "extra": list(extra)} if "Compare this syllabus" in prompt else MAP
    return ai


def test_a_skipped_topic_is_asked_for_once_then_shown(monkeypatch, client):
    asked = []

    def ai(system, prompt, **k):
        if "Compare this syllabus" in prompt:
            return {"missing": ["Noise and safety", "Something the syllabus never said"], "extra": [4]}
        asked.append(prompt)
        return MAP
    monkeypatch.setattr(llm, "complete_json", ai)
    row = courses.create("S", f"Waves. Speed. Music. Hearing. Noise and safety. {db.new_id()}", SETTINGS, None)
    assert courses.make_map(None, row["id"])["missing"] == 1
    assert len(asked) == 2 and "Noise and safety" in asked[1] and "“Hearing” isn't in the syllabus" in asked[1] and "never said" not in asked[1]
    c = courses.get(row["id"])
    assert c["settings"]["coverage"] == {"checked": True, "missing": ["Noise and safety"], "extra": ["Hearing"]} and len(c["entries"]) == 4
    assert "Noise and safety" in courses.as_markdown(c)
    changed = entries(c, e0={"title": "Noise, safety and sound waves"})
    courses.edit(c, changed)
    assert courses.get(row["id"])["settings"]["coverage"]["checked"] is False  # it described the old map
    monkeypatch.setattr(llm, "complete_json", gaps())
    courses.check_again(row["id"])
    assert courses.get(row["id"])["settings"]["coverage"] == {"checked": True, "missing": [], "extra": []}
    lesson = courses.start_lesson(courses.get(row["id"]), c["entries"][0]["id"])  # coverage isn't a lesson setting
    assert lesson["minutes"] == 50


def test_an_unchecked_map_is_not_called_complete(monkeypatch):
    def down(*a, **k):
        raise llm.LLMError("down")
    monkeypatch.setattr(llm, "complete_json", down)
    assert courses.coverage("x", [])["checked"] is False


def test_next_lesson_waits_for_what_it_needs(course):
    a, b, c, d = course["entries"]
    assert courses.view(course)["next"] == a["id"]
    courses.start_lesson(course, a["id"])
    assert courses.view(courses.get(course["id"]))["next"] == b["id"]


def test_syllabus_from_a_file_and_the_plan_on_paper(client):
    from tests.test_derived import words
    text = "Unit 1 is about sound waves and how they travel through different materials. " * 5
    doc = client.post("/api/documents", files={"file": ("syllabus.txt", text.encode(), "text/plain")}).json()
    made = client.post("/api/courses", json={"title": "Sound", "syllabus_document": doc["id"]})
    assert made.status_code == 202, made.text
    cid = made.json()["id"]
    assert "Unit 1 is about sound waves" in courses.get(cid)["syllabus"]
    for _ in range(200):
        if courses.get(cid)["entries"]:
            break
        time.sleep(0.01)
    shown, xml = words(client.get(f"/api/courses/{cid}/docx").content)
    assert "4 lessons of 45 minutes, about 3 hours" in shown and "Speed of sound" in xml
    assert client.post("/api/courses", json={"title": "Sound"}).status_code == 422
    assert client.post("/api/courses", json={"title": "Sound", "syllabus_document": "nope"}).status_code == 422
    big = client.post("/api/documents", files={"file": ("book.txt", (text * 80).encode(), "text/plain")}).json()
    assert "longer than a syllabus" in client.post("/api/courses", json={"title": "Sound", "syllabus_document": big["id"]}).json()["detail"]
