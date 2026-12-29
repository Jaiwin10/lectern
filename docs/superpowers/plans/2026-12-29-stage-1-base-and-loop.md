# Stage 1: Production Base and Learning Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run Lectern on production infrastructure and complete the loop: quiz, paper sheets, results, lesson repair, second quiz.

**Architecture:** `db.py` keeps its function names but moves to SQLAlchemy Core, with SQLite for local use and Postgres in production. AI work goes through `jobs.py`, which uses threads locally and Celery in production. The loop is new modules beside the pipeline; its repairs use the existing issue format, so apply and dismiss work unchanged.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, Celery, Redis, OpenCV, ReportLab, Docker, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-29-lectern-learning-loop-design.md`

## Global Constraints

- 3 misunderstandings per lesson; 5 questions; options A to D; one correct; each misunderstanding tested by at least 2 questions.
- Flag at rate >= 0.25 with >= 3 linked choices. Below 10 responses, say the group is too small.
- Photos never go to an AI service and are never stored. Unsettled crops are deleted when settled or after 24 hours.
- No student names. Sheets carry a random number.
- Wording is "changed after the repair", never "caused by".
- `./start.sh` works with no database server or Redis.
- Existing `lessons.db` files keep their data.
- This chat doesn't edit `frontend/src/components`, `App.tsx` or `styles.css`.

## Review Focus

1. A photo that isn't an answer sheet, or is cut off: a clear per-file message; other files still count. (Task 4)
2. The same sheet photographed twice: not counted twice, and the teacher decides. (Task 5)
3. A sheet from another quiz: rejected by name, never counted. (Task 5)
4. Editing the lesson after the quiz is frozen: results still load, and a lost passage is reported as unlinked. (Task 6)
5. A question marked confusing after results arrive: rates recalculate, and nothing divides by zero. (Task 5)

---

### Task 1: Database on SQLAlchemy with migrations

**Files:** Modify `backend/app/db.py`, `backend/app/config.py`, `backend/requirements.txt`. Create `backend/app/schema.py`, `backend/alembic.ini`, `backend/migrations/`. Test `backend/tests/test_db.py`.

**Interfaces:** Every existing `db.*` function keeps its signature. Adds `db.engine()`, `db.claim(lesson_id) -> bool`, `db.release(lesson_id)`, `db.is_claimed(lesson_id) -> bool`, `db.mark_interrupted(older_than: float = 0)`. `settings.database_url` defaults to the SQLite file at `DB_PATH`.

- [x] Tests: `test_old_sqlite_file_keeps_lessons` (create the old schema by hand, run `init_db`, lesson still loads); `test_only_one_claim_wins` (second `claim` is False until `release`).
- [x] Run and see them fail; implement; full suite passes on SQLite and with `DATABASE_URL` set to Postgres. Commit.

### Task 2: Job queue

**Files:** Create `backend/app/jobs.py`, `backend/app/worker.py`. Modify `pipeline.py`, `main.py`. Test `backend/tests/test_jobs.py`.

**Interfaces:** `jobs.submit(kind: str, lesson_id: str, args: dict) -> dict` returns the job row; `jobs.run(job_id)`; `jobs.handler(kind)` decorator. `settings.job_backend` is `thread` or `celery`. `GET /api/jobs/{id}`.

- [x] Tests: a handler's return value is stored with status `done`; an `LLMError` gives `failed` with its text; an unexpected exception gives `failed` without internals.
- [x] Fail, implement, pass, commit.

### Task 3: Misunderstandings and quiz

**Files:** Create `backend/app/quiz.py`, `backend/app/loop_prompts.py`, `backend/app/loop_db.py`. Test `backend/tests/test_quiz.py`.

**Interfaces:** `quiz.problems(questions, misconceptions, parent=None) -> list[str]`; `quiz.shuffle(questions, seed) -> questions`; `quiz.suggest_misconceptions(lesson_id)`; `quiz.generate(lesson_id, parent_id=None)`; `quiz.freeze(quiz_id)`. Question: `{id, text, options: [{key, text, correct, misconception_id}], explanation}`.

- [x] Tests: a valid quiz has no problems; one failing case per rule; a follow-up needs equal question counts per misunderstanding and new wording; shuffling keeps the correct text correct; editing a frozen quiz is refused; an unverifiable source origin becomes `ai`.
- [x] Fail, implement, pass, commit.

### Task 4: Answer sheets and photo reading

**Files:** Create `backend/app/sheets.py`, `backend/app/scan.py`. Test `backend/tests/test_scan.py`.

**Interfaces:** `sheets.build_pdf(title, quiz, count) -> bytes`; `scan.images_from(name, data) -> list[ndarray]`; `scan.read_sheet(image) -> Sheet(quiz_id, sheet_no, answers, review)`; `scan.ScanError`. Both files share one set of layout measurements.

- [x] Tests render the real PDF, draw marks, then rotate, skew, shade, blur and add noise: all clear marks read correctly; double marks and ticks go to review; blank stays blank; a plain photo and a cropped sheet raise `ScanError`; long questions still leave a readable answer strip.
- [x] Fail, implement, pass, commit.

### Task 5: Results

**Files:** Create `backend/app/results.py`. Test `backend/tests/test_results.py`.

**Interfaces:** `results.tally(quiz, responses, totals) -> dict`; `results.analyse(quiz, tally) -> dict`; `results.compare(first, second, repaired) -> list[dict]`.

- [x] Tests: 14 of 32 plus 11 of 32 gives 25 of 64 and is flagged; 2 of 4 isn't flagged; blanks leave the denominator; an excluded question changes the rate and all-excluded gives `None`; duplicates and unsettled answers aren't counted; typed totals add to scanned sheets.
- [x] Fail, implement, pass, commit.

### Task 6: Repair, starter and API

**Files:** Create `backend/app/repair.py`, `backend/app/loop_api.py`. Modify `pipeline.py`, `main.py`, `frontend/src/api.ts`, `frontend/src/types.ts`. Test `backend/tests/test_loop_api.py`.

**Interfaces:** `repair.run(lesson_id, quiz_id)` writes `lesson.qc_class` using the existing issue format, prefix `C`, plus `starters`. Routes live under `/api/lessons/{id}/...` and `/api/quizzes/{id}/...`.

- [x] Tests with a fake AI: the whole loop through HTTP, ending in a comparison marked `repaired`; a repair that fails its fact check can't be applied; an edited-away passage is reported as unlinked; a sheet from another quiz is refused; a repeat sheet waits for a decision.
- [x] Fail, implement, pass, commit.

### Task 7: Containers, CI and a live run

**Files:** Create `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.github/workflows/ci.yml`. Modify `.env.example`, `README.md`.

- [x] `GET /api/health` checks the database and queue. CI runs tests on SQLite and Postgres and builds the frontend.
- [x] Run the full loop on Postgres, Redis and live Gemini. Record what happened, including failures.
- [x] Commit and push.

---

## Outcome

- 94 tests pass; the 65 that use a database pass on SQLite and Postgres.
- The loop ran live with Gemini on Postgres, Redis and a Celery worker, using 12 simulated photos per quiz. The Docker Compose stack started healthy.
- **Added during the work:** the first live quiz had an overstated correct answer. A second AI call now answers each quiz without the key, and unresolved doubts are shown as `warnings`.
- **Still open:** reading real photos of printed sheets (the design asks for 200); screens for the loop; the live lesson measured 34 minutes against its 45-minute target, a weakness that predates this stage.
