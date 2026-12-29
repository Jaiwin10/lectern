import sqlite3

import sqlalchemy as sa

from app import db
from app.config import database_url

OLD_SCHEMA = """
CREATE TABLE lessons (id TEXT PRIMARY KEY, title TEXT NOT NULL, objective TEXT NOT NULL,
  audience TEXT NOT NULL DEFAULT '', content TEXT NOT NULL DEFAULT '', research TEXT, qc_facts TEXT,
  qc_teaching TEXT, steps TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE versions (id INTEGER PRIMARY KEY AUTOINCREMENT,
  lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE, content TEXT NOT NULL,
  note TEXT NOT NULL, author TEXT NOT NULL, created_at REAL NOT NULL);
CREATE INDEX versions_lesson ON versions(lesson_id, id);
INSERT INTO lessons (id,title,objective,content,research,steps,created_at,updated_at)
  VALUES ('old1','Old','An old lesson','# Old','{"web": []}','{"research": {"status": "done"}}',1.5,2.5);
INSERT INTO versions (lesson_id,content,note,author,created_at) VALUES ('old1','# Old','AI draft','ai',1.5);
"""


def test_old_sqlite_file_keeps_lessons(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as raw:
        raw.executescript(OLD_SCHEMA)
    raw.close()

    class Old:
        database_url = f"sqlite:///{path}"

    current = db.engine()
    monkeypatch.setattr(db, "settings", Old)
    db.engine.cache_clear()
    try:
        db.init_db()
        db.init_db()  # running twice is harmless
        lesson = db.get_lesson("old1")
        assert lesson["content"] == "# Old"
        assert lesson["research"] == {"web": []}
        assert lesson["qc_facts"] is None and lesson["qc_class"] is None
        assert len(db.list_versions("old1")) == 1
        db.save_content("old1", "# New", "edit", "instructor")
        assert db.count_versions("old1") == 2
        db.engine().dispose()
    finally:
        monkeypatch.undo()
        db.engine.cache_clear()
    assert db.engine().url == current.url


def test_schema_matches_migrations():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from app.schema import metadata

    with db.read() as conn:
        assert compare_metadata(MigrationContext.configure(conn), metadata) == []


def test_only_one_claim_wins(lesson):
    assert db.claim(lesson["id"])
    assert not db.claim(lesson["id"])
    assert db.is_claimed(lesson["id"])
    db.release(lesson["id"])
    assert db.claim(lesson["id"])


def test_a_dead_workers_claim_expires(lesson):
    from app.schema import lessons
    db.claim(lesson["id"])
    with db.write() as conn:
        conn.execute(sa.update(lessons).values(busy_since=1.0))
    assert not db.is_claimed(lesson["id"])
    assert db.claim(lesson["id"])


def test_mark_interrupted_leaves_live_workers_alone(lesson):
    db.claim(lesson["id"])
    db.set_step(lesson["id"], "draft", "running")
    db.mark_interrupted(older_than=db.STALE_AFTER)
    assert db.get_lesson(lesson["id"])["steps"]["draft"]["status"] == "running"
    db.mark_interrupted()
    assert db.get_lesson(lesson["id"])["steps"]["draft"]["status"] == "failed"
    assert not db.is_claimed(lesson["id"])


def test_nul_characters_are_stripped(lesson):
    db.update_lesson(lesson["id"], research={"web": [{"content": "a\x00b"}]})
    assert db.get_lesson(lesson["id"])["research"]["web"][0]["content"] == "ab"


def test_hosted_postgres_addresses_get_the_driver(tmp_path):
    assert database_url("postgres://u:p@h/d", tmp_path) == "postgresql+psycopg://u:p@h/d"


def test_migrations_form_one_line_with_matching_numbers():
    """Two people adding the same number would stop the app from starting."""
    from pathlib import Path

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    root = Path(db.__file__).resolve().parents[1]
    script = ScriptDirectory.from_config(Config(str(root / "alembic.ini")))
    assert len(script.get_heads()) == 1
    for r in script.walk_revisions():
        assert Path(r.path).name.startswith(f"{r.revision}_") and not isinstance(r.down_revision, tuple)
    numbers = [p.name[:4] for p in (root / "migrations" / "versions").glob("[0-9]*.py")]
    assert len(set(numbers)) == len(numbers)
