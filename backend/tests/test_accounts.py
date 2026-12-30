"""Google sign-in, and that no teacher can reach another teacher's work."""

import base64
import json
import re
import time
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app import accounts, classes, courses, db, documents, jobs, llm, loop_db, memory, student
from app.main import app
from app.schema import lessons, sessions, users
from app.scope import acting_for
from tests.quizdata import QUESTIONS, TARGETS

HOME = "http://localhost:8420"


def turn_on(monkeypatch, **kw):
    monkeypatch.setattr(accounts, "settings", replace(accounts.settings, google_client_id="cid", google_client_secret="hush", public_url=HOME, allowed_emails="", **kw))


@pytest.fixture
def on(monkeypatch):
    turn_on(monkeypatch)
    with db.write() as conn:
        conn.execute(users.delete())


def teacher(name):
    """A signed-in browser."""
    c = TestClient(app, base_url=HOME, follow_redirects=False)
    c.cookies.set(accounts.cookie_name(), accounts.sign_in(f"g-{name}", f"{name}@school.org", name.title(), "https://x/y.png"))
    return c


@pytest.fixture
def ann(on):
    accounts.sign_in("g-first", "first@school.org", "First", "")  # so nobody inherits other tests' rows
    return teacher("ann")


@pytest.fixture
def ben(ann):
    return teacher("ben")


@pytest.fixture
def work(ann):
    """One of everything, belonging to Ann."""
    with acting_for(accounts.person(ann.cookies.get(accounts.cookie_name()))["id"]):
        lesson = db.create_lesson("Ann's lesson", "Explain something to people.", "")
        db.save_content(lesson["id"], "# T\n\n## A (5 min)\nSECRET words.", "d", "ai")
        quiz_id = loop_db.create_quiz(lesson["id"], QUESTIONS, TARGETS)
        class_id = classes.create("Ann's class")["id"]
        course_id = courses.create("Ann's course", "A syllabus of some length.", {}, None)["id"]
        doc_id = documents.add("ann.txt", b"SECRET notes about plants. " * 20)["id"]
        job = jobs.submit("index_document", None, {"document_id": doc_id})
    loop_db.add_response(quiz_id, "123456", {"Q1": "A"}, {}, class_id)
    return {"lesson_id": lesson["id"], "quiz_id": quiz_id, "class_id": class_id, "course_id": course_id, "document_id": doc_id, "job_id": job["id"]}


# ---------------------------------------------------------------- one teacher, another teacher's work

def test_no_address_in_the_app_shows_or_changes_someone_elses_work(ben, ann, work, monkeypatch):
    monkeypatch.setattr(llm, "is_configured", lambda *_: True)
    other = {"layer": "facts", "kind": "slides", "action": "apply", "version_id": "1", "issue_id": "F1", "response_id": "r", "entry_id": "e", "page": "1", "number": "1", "step": "again"}
    tried = 0
    for path, methods in app.openapi()["paths"].items():
        if path.startswith("/api/auth") or path == "/api/health" or not re.search(r"\{(?:lesson|quiz|class|course|document|job)_id\}", path):
            continue
        url = re.sub(r"{(\w+)}", lambda m: work.get(m[1]) or other[m[1]], path)
        for method in methods:
            got = ben.request(method.upper(), url, **({} if method == "get" else {"json": {}}))
            assert got.status_code == 404 and "SECRET" not in got.text, f"{method} {url}: {got.status_code}"
            tried += 1
    assert tried > 50
    assert ann.get(f"/api/lessons/{work['lesson_id']}").json()["content"].endswith("SECRET words.")
    assert ann.get(f"/api/quizzes/{work['quiz_id']}/results").json()["respondents"] == 1


def test_the_queries_hold_without_the_gate(ben, work, monkeypatch):
    """The same, with the first of the two checks switched off."""
    monkeypatch.setattr(accounts, "_owns", lambda *_: True)
    for url in (f"/lessons/{work['lesson_id']}", f"/lessons/{work['lesson_id']}/pdf/info", f"/lessons/{work['lesson_id']}/loop", f"/quizzes/{work['quiz_id']}", f"/quizzes/{work['quiz_id']}/results",
                f"/courses/{work['course_id']}", f"/jobs/{work['job_id']}", f"/documents/{work['document_id']}/pages/1", f"/lessons/{work['lesson_id']}/derived"):
        assert ben.get(f"/api{url}").status_code == 404, url
    for url in (f"/classes/{work['class_id']}", f"/documents/{work['document_id']}", f"/courses/{work['course_id']}", f"/quizzes/{work['quiz_id']}"):
        assert ben.delete(f"/api{url}").status_code == 404, url


def test_lists_and_ids_inside_requests_are_kept_apart(ben, ann, work, monkeypatch):
    monkeypatch.setattr(llm, "is_configured", lambda *_: True)
    for url in ("/api/lessons", "/api/classes", "/api/courses", "/api/documents"):
        assert ben.get(url).json() == [] and len(ann.get(url).json()) == 1 and "owner_id" not in ann.get(url).text, url
    lesson = {"title": "Ben's lesson", "objective": "Explain something to people now."}
    assert ben.post("/api/lessons", json={**lesson, "document_ids": [work["document_id"]]}).status_code == 422
    course = {"title": "Ben's", "syllabus": "A long enough syllabus here."}
    assert ben.post("/api/courses", json={**course, "class_id": work["class_id"]}).status_code == 404
    assert ben.post("/api/courses", json={**course, "document_ids": [work["document_id"]]}).status_code == 422
    assert ben.get(f"/api/memory?class_id={work['class_id']}").status_code == 404
    assert ben.post("/api/classes", json={"name": "Ann's class"}).status_code == 201  # names clash only within one account
    assert ben.get("/api/memory").json()["ideas"] == []


def test_background_work_sees_only_its_teacher(ann, ben, work, monkeypatch):
    seen = []
    monkeypatch.setitem(jobs._handlers, "peek", lambda lesson_id: seen.append(([x["title"] for x in db.list_lessons()], len(memory.timeline(None)))))
    jobs.submit("peek", work["lesson_id"])  # started by Lectern itself, for Ann's lesson
    for _ in range(100):
        if seen:
            break
        time.sleep(0.02)
    assert seen and seen[0][0] == ["Ann's lesson"]


def test_students_need_no_account_and_a_teacher_cannot_open_phones_for_others(ann, ben, work):
    assert ben.post(f"/api/quizzes/{work['quiz_id']}/phones").status_code == 404
    code = ann.post(f"/api/quizzes/{work['quiz_id']}/phones").json()["code"]
    with TestClient(student.app) as phone:
        assert phone.get(f"/api/join/{code}").json()["open"] is True


# ---------------------------------------------------------------- the gate

def test_everything_needs_a_sign_in_except_the_door(on):
    c = TestClient(app, base_url=HOME, follow_redirects=False)
    assert c.get("/api/health").status_code == 200 and c.get("/api/auth/me").json() == {"enabled": True, "user": None}
    for path, methods in app.openapi()["paths"].items():
        if path.startswith("/api/") and not accounts.OPEN.fullmatch(path):
            for method in methods:
                assert c.request(method.upper(), re.sub(r"{\w+}", "1", path)).status_code == 401, path
    c.cookies.set(accounts.cookie_name(), "made-up")
    assert c.get("/api/lessons").status_code == 401


def test_changes_from_another_website_are_refused(ann, work):
    url = f"/api/classes/{work['class_id']}"
    assert ann.delete(url, headers={"Origin": "https://evil.example"}).status_code == 403
    assert ann.delete(url, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert ann.post("/api/auth/signout", headers={"Origin": "https://evil.example"}).status_code == 403
    assert ann.delete(url, headers={"Origin": HOME, "Sec-Fetch-Site": "same-origin"}).status_code == 204


def test_sessions_end(ann):
    token = ann.cookies.get(accounts.cookie_name())
    with db.read() as conn:
        assert token not in str(conn.execute(sessions.select()).all())  # only its hash is stored
    copy = {"Cookie": f"{accounts.cookie_name()}={token}"}
    assert ann.post("/api/auth/signout").status_code == 204
    assert TestClient(app, base_url=HOME).get("/api/lessons", headers=copy).status_code == 401
    old = accounts.sign_in("g-ann", "ann@school.org", "Ann", "")
    with db.write() as conn:
        conn.execute(sessions.update().values(expires_at=time.time() - 1))
    assert accounts.person(old) is None


def test_without_google_settings_nothing_changes(monkeypatch):
    monkeypatch.setattr(accounts, "settings", replace(accounts.settings, google_client_id=""))
    c = TestClient(app)
    assert c.get("/api/auth/me").json() == {"enabled": False, "user": None} and c.get("/api/lessons").status_code == 200
    assert c.get("/api/auth/google").status_code == 404 and c.get("/api/auth/callback?code=1&state=2").status_code == 404


# ---------------------------------------------------------------- signing in with Google

class Google:
    def __init__(self, **claims):
        self.claims, self.sent = claims, None

    def __call__(self, url, data, timeout):
        self.sent = data
        body = {"iss": "https://accounts.google.com", "aud": "cid", "exp": time.time() + 600, "nonce": self.nonce, "sub": "g-new", "email": "new@school.org", "email_verified": True, "name": "New Teacher", "picture": "https://p/x", **self.claims}
        token = "x." + base64.urlsafe_b64encode(json.dumps(body).encode()).rstrip(b"=").decode() + ".sig"
        return httpx.Response(200, json={"id_token": token}, request=httpx.Request("POST", url))


def go(monkeypatch, google, next="/", state=None):
    monkeypatch.setattr(accounts.httpx, "post", google)
    c = TestClient(app, base_url=HOME, follow_redirects=False)
    page = c.get("/api/auth/google", params={"next": next})
    asked = {k: v[0] for k, v in parse_qs(urlsplit(page.headers["location"]).query).items()}
    google.nonce = asked["nonce"]
    return c, asked, c.get("/api/auth/callback", params={"code": "abc", "state": state or asked["state"]})


def test_the_whole_sign_in(on, monkeypatch):
    google = Google()
    c, asked, end = go(monkeypatch, google, "/lessons/abc")
    assert asked["redirect_uri"] == f"{HOME}/api/auth/callback" and asked["code_challenge_method"] == "S256" and asked["scope"] == "openid email profile"
    assert google.sent["client_secret"] == "hush" and len(google.sent["code_verifier"]) >= 43
    assert end.status_code == 303 and end.headers["location"] == "/lessons/abc"
    cookie = next(v for v in end.headers.get_list("set-cookie") if v.startswith("lectern_session"))
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert c.get("/api/auth/me").json()["user"] == {"email": "new@school.org", "name": "New Teacher", "picture": "https://p/x"}
    assert c.get("/api/lessons").status_code == 200


@pytest.mark.parametrize("claims", [{"aud": "other"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "x"}, {"email_verified": False}, {"email": ""}, {"sub": ""}])
def test_wrong_answers_from_google_are_refused(on, monkeypatch, claims):
    c, _, end = go(monkeypatch, Google(**claims))
    assert end.headers["location"] == "/?signin=failed" and c.get("/api/lessons").status_code == 401


def test_a_forged_or_cancelled_return_is_refused(on, monkeypatch):
    c, _, end = go(monkeypatch, Google(), state="forged")
    assert end.headers["location"] == "/?signin=again" and c.get("/api/lessons").status_code == 401
    fresh = TestClient(app, base_url=HOME, follow_redirects=False)
    assert fresh.get("/api/auth/callback?code=a&state=b").headers["location"] == "/?signin=again"
    assert fresh.get("/api/auth/callback?error=access_denied").headers["location"] == "/?signin=cancelled"


@pytest.mark.parametrize("next", ["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)", "/a\nb"])
def test_sign_in_never_sends_anyone_to_another_site(on, monkeypatch, next):
    assert go(monkeypatch, Google(), next)[2].headers["location"] == "/"


def test_the_sign_in_starts_at_the_address_google_returns_to(on):
    c = TestClient(app, base_url="http://127.0.0.1:8420", follow_redirects=False)
    assert c.get("/api/auth/google").headers["location"].startswith(f"{HOME}/api/auth/google")


def test_who_may_sign_in(monkeypatch):
    def may(email, rules, url=HOME):
        monkeypatch.setattr(accounts, "settings", replace(accounts.settings, public_url=url, allowed_emails=rules))
        return accounts.allowed(email)
    assert may("a@b.org", "") and not may("a@b.org", "", "https://lectern.example")  # a public server needs a list
    assert may("a@b.org", "A@b.org, c@d.org") and may("x@school.org", "@school.org") and may("a@b.org", "*", "https://lectern.example")
    assert not may("x@notschool.org", "@school.org") and not may("x@school.org.evil", "@school.org")


def test_someone_not_on_the_list_gets_no_account(on, monkeypatch):
    monkeypatch.setattr(accounts, "settings", replace(accounts.settings, allowed_emails="@other.org"))
    _, _, end = go(monkeypatch, Google())
    assert end.headers["location"] == "/?signin=notallowed"
    with db.read() as conn:
        assert conn.execute(users.select()).first() is None


def test_a_public_address_uses_the_strictest_cookie(on, monkeypatch):
    monkeypatch.setattr(accounts, "settings", replace(accounts.settings, public_url="https://lectern.example"))
    assert accounts.cookie_name() == "__Host-lectern"


# ---------------------------------------------------------------- first and last days

def test_the_first_teacher_keeps_the_work_made_before_accounts(on):
    lesson = db.create_lesson("From before", "Explain something to people.", "")
    first = teacher("first")
    assert first.get(f"/api/lessons/{lesson['id']}").status_code == 200
    second = teacher("second")
    later = db.create_lesson("Later, without accounts", "Explain something to people.", "")
    assert second.get(f"/api/lessons/{lesson['id']}").status_code == 404
    accounts.sign_in("g-first", "first@school.org", "First", "")
    assert first.get(f"/api/lessons/{later['id']}").status_code == 404  # two people: whose is it?


def test_deleting_an_account_removes_only_its_own_work(ann, ben, work):
    bens = ben.post("/api/classes", json={"name": "Ben's class"}).json()["id"]
    assert ann.request("DELETE", "/api/auth/account", json={"email": "wrong@school.org"}).status_code == 422
    assert ann.request("DELETE", "/api/auth/account", json={"email": "ANN@school.org"}).status_code == 204
    with db.read() as conn:
        assert conn.execute(lessons.select().where(lessons.c.id == work["lesson_id"])).first() is None
        assert conn.execute(users.select().where(users.c.email == "ann@school.org")).first() is None
    assert loop_db.get_quiz(work["quiz_id"]) is None and documents.existing([work["document_id"]]) == []
    assert classes.get(bens) and ann.get("/api/lessons").status_code == 401


@pytest.mark.parametrize("url, status", [
    ("https://lectern.onrender.com", 503), ("http://52.10.20.30:8420", 503), ("http://localhost:8420", 200), ("http://192.168.1.20:8420", 200),
])
def test_a_public_address_without_sign_in_stays_closed(monkeypatch, url, status):
    monkeypatch.setattr(accounts, "settings", replace(accounts.settings, google_client_id="", google_client_secret="", public_url=url))
    client = TestClient(app, base_url=url)
    assert client.get("/api/lessons").status_code == status and client.get("/api/status").status_code == status
    assert client.get("/api/health").status_code == 200  # the host must still see that it runs
    if status == 503:
        assert "GOOGLE_CLIENT_ID" in client.get("/api/lessons").json()["detail"]


def test_the_host_tells_lectern_its_address(monkeypatch):
    from app.config import load_settings
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://lectern-ab12.onrender.com")
    assert load_settings().public_url == "https://lectern-ab12.onrender.com"
    monkeypatch.setenv("PUBLIC_URL", "https://lectern.example.org/")
    assert load_settings().public_url == "https://lectern.example.org"
