"""Make a quiz and a worksheet from each benchmark lesson, through the app's own code: python -m evals.make_set

Results go to evals/made/. Run again to continue after a free limit.
"""

from __future__ import annotations

import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["DATABASE_URL"] = ""
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "made.db")

from app import db, derived, llm, loop_db, planner, quiz  # noqa: E402

HERE = Path(__file__).parent
OUT = HERE / "made"


def one(path: Path) -> str:
    out = OUT / path.name
    done = json.loads(out.read_text()) if out.exists() else {}
    if {"quiz", "worksheet"} <= set(done):
        return f"{path.stem} ready"
    source = json.loads(path.read_text())
    lesson = db.create_lesson(
        source["title"], source["objective"], source["audience"], level=source["level"], minutes=source["minutes"], language=source["language"], country=source["country"],
    )
    db.update_lesson(lesson["id"], content=source["content"], research=source["research"])
    lesson = db.get_lesson(lesson["id"])
    try:
        if "quiz" not in done:
            planner.find_ideas(lesson, {"topic_english": path.stem.replace("-", " ")})
            made = loop_db.get_quiz(quiz.generate(lesson["id"])["quiz_id"])
            done["quiz"] = {k: made[k] for k in ("questions", "misconceptions", "warnings")}
        if "worksheet" not in done:
            derived.make(lesson["id"], "worksheet")
            sheet = derived.get(lesson, "worksheet")
            done["worksheet"] = {"content": sheet["content"], "notes": sheet["notes"]}
    except (llm.LLMError, quiz.QuizError) as exc:
        return f"{path.stem} stopped: {exc}"
    finally:
        OUT.mkdir(exist_ok=True)
        out.write_text(json.dumps(done, indent=1, ensure_ascii=False))
    return f"{path.stem} made, {len(done['quiz']['warnings'])} quiz warnings, {len(done['worksheet']['notes'])} worksheet notes"


if __name__ == "__main__":
    db.init_db()
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(one, sorted((HERE / "lessons").glob("*.json"))):
            print(line, flush=True)
