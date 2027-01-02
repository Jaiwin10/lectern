"""The privacy page is public, and what it promises is what the code does."""

from dataclasses import replace

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app import accounts, answers, db, loop_db, privacy, student
from app.main import app
from app.schema import ai_answers, responses
from .test_accounts import ann, ben, on, teacher, turn_on  # noqa: F401


def shown(monkeypatch, **changes):
    monkeypatch.setattr(privacy, "settings", replace(privacy.settings, **changes))
    return TestClient(app).get("/privacy").text


@pytest.mark.parametrize("server", [app, student.app])
def test_anyone_can_read_it_without_signing_in(monkeypatch, server):
    turn_on(monkeypatch)
    reply = TestClient(server).get("/privacy")
    assert reply.status_code == 200 and "Privacy policy" in reply.text and "Delete my account" in reply.text
    assert TestClient(server).head("/privacy").status_code == 200


def test_it_names_the_services_this_copy_uses(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    page = shown(monkeypatch, llm_provider="gemini", database_url="postgresql+psycopg://u:hunter2@ep-x.neon.tech/db", tavily_api_key="")
    assert "Google (Gemini)" in page and "Render" in page and "Neon" in page and "Tavily" not in page and "hunter2" not in page and "ep-x" not in page
    monkeypatch.delenv("RENDER")
    page = shown(monkeypatch, llm_provider="ollama", database_url="sqlite:///x.db", tavily_api_key="k")
    assert "Gemini" not in page and "isn't sent to an AI company" in page and "Render" not in page and "Neon" not in page and "Tavily" in page


def test_the_contact_is_shown_safely_or_explained(monkeypatch):
    assert '<a href="mailto:me@school.org">' in shown(monkeypatch, privacy_contact="me@school.org")
    page = shown(monkeypatch, privacy_contact='<script>x</script> "a"@b.c')
    assert "<script>" not in page and "mailto:" not in page
    assert "Ask the person who gave you access" in shown(monkeypatch, privacy_contact="")


def test_deleting_an_account_leaves_no_ai_answer_behind(ann):  # noqa: F811
    answers.put("k", {"claims": ["words from a lesson"]})
    assert ann.request("DELETE", "/api/auth/account", json={"email": "ann@school.org"}).status_code == 204
    with db.read() as conn:
        assert conn.execute(sa.select(sa.func.count()).select_from(ai_answers)).scalar_one() == 0


def test_the_promised_times_are_the_real_ones():
    page = privacy._page()
    assert loop_db.CROP_LIFETIME == 24 * 3600 and "deleted after 24 hours" in page
    assert accounts.LASTS == 30 * 86_400 and "up to 30 days" in page
    assert answers.KEEP == 7 * 86_400 and "up to a week" in page
    assert not {"name", "email", "age", "ip"} & {c.name for c in responses.columns}
