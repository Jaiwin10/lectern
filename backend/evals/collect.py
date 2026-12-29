"""Save finished lessons from the database as benchmark material: python -m evals.collect"""

import json
from pathlib import Path

from app import db, export

KEEP = ("title", "objective", "audience", "level", "minutes", "language", "country", "content")

if __name__ == "__main__":
    for row in db.list_lessons():
        lesson = db.get_lesson(row["id"])
        path = Path(__file__).parent / "lessons" / f"{export.slug(lesson['title'])}.json"
        if path.exists() or not lesson["content"] or lesson["steps"]["draft"]["status"] != "done":
            continue
        web = [{k: s[k] for k in ("id", "kind", "title", "url", "domain", "tier", "tier_label", "content")} for s in lesson["research"]["web"] if s["kind"] != "upload"]
        path.write_text(json.dumps({**{k: lesson[k] for k in KEEP}, "research": {"web": web, "books": lesson["research"]["books"], "videos": []}}, indent=1, ensure_ascii=False))
        print("saved", path.name)
