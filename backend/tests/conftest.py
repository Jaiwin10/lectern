"""Tests run offline. Set TEST_DATABASE_URL to run them on Postgres instead of SQLite."""

import os
import tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")
os.environ["LLM_PROVIDER"] = "ollama"
os.environ["JOB_BACKEND"] = "thread"
os.environ["STUDENT_PORT"] = "0"  # tests that need the students' server start their own
os.environ["STUDENT_URL"] = "http://192.168.1.20:8421"

import pytest  # noqa: E402

from app import db  # noqa: E402


@pytest.fixture(autouse=True)
def database():
    db.init_db()


@pytest.fixture
def lesson():
    return db.create_lesson("HTTP basics", "Explain GET and POST to beginners.", "")
