# Lectern: lessons that learn from the class

Lectern researches a topic, writes a cited lesson and has it checked by independent reviewers. Then it finds out what the class misunderstood, points to the passage linked to it, and helps repair it.

1. **Write.** A lesson on any subject, level and length, from real sources or your own textbook, with every claim checked and two separate reviews.
2. **Ask.** A 5-question exit quiz where wrong options reveal specific misunderstandings. A second AI call answers the quiz without seeing the key and flags any disagreement.
3. **Collect.** Students answer on their phones with no app, sign-in or name, or on paper. Photograph the sheets and Lectern reads them with image processing. Photos are never sent to an AI service, and aren't kept: only a small crop of an unclear mark stays, for 24 hours.
4. **Teach each other.** Lectern matches students so each explains something the other got wrong, then checks whether the talk worked.
5. **Repair.** For each common misunderstanding: a fact-checked fix for the linked passage and a 5-minute starter for the next class.
6. **Compare.** A second quiz with new questions shows what changed.
6. **Remember.** Results stay apart by class. Lectern suggests when to check an idea again, and a mixed quiz re-tests the most overdue ones.
7. **Build on it.** A syllabus becomes linked lessons. If a class still gets an earlier idea wrong, the lesson that needs it opens with a refresher.

> **How well does it check facts?** Given 130 planted errors in 13 lessons, the current checker caught 124 and the first version 52. Of the quiz answer keys and worksheet answers it wrote for those lessons, 95% were clearly right (62 of 65 and 120 of 126). See [how it was measured and its limits](docs/EVALUATION.md).
>
> **How well does it find evidence?** When a long page is cut to the short excerpt the AI judges, the answer is still there for 95% of unseen test questions, up from 39%. See [what was tuned](docs/TUNING.md).
>
> **Status:** lessons on any topic, themed PDFs and the learning loop all work, with screens for each. The [design](docs/superpowers/specs/2026-12-29-lectern-learning-loop-design.md) covers what comes next.

---

## Free to run

Lectern needs no paid service. Each teacher uses their own free Gemini key, or a local model with Ollama.

- **What a free key allowed** when we measured it in December 2026: 500 requests a day on each lightweight model, and 20 on each stronger one. A lesson takes roughly 15 to 20 short requests and up to about 4 for writing. That is enough for several lessons a day for one teacher, but not for a school sharing one key.
- **When a model's allowance runs out**, or it's overloaded, the next one takes over. Reviews show which model did the work.
- **When all are used up**, Lectern says when they come back and continues the lesson by itself.
- **Nothing is asked twice.** Checks on unchanged passages are remembered for a week.
- **Privacy:** Google may use what is sent through a free key to improve its products, and people may read it ([terms](https://ai.google.dev/gemini-api/terms)). Don't upload anything confidential, or material you aren't allowed to share. With Ollama, uploads aren't sent to an AI company, though research still searches the web. Answer sheets and student answers never go to an AI service; only class totals do, when you ask for a repair.

## Quick start

Requirements: Python 3.11+, Node 18+, and one LLM API key. Google Gemini's free key is enough.

```bash
cp .env.example .env        # then paste your key into GEMINI_API_KEY
./start.sh                  # installs dependencies, builds the UI, starts the server
```

Open **http://localhost:8420**. Click **Try an example: HTTP requests**, then **Research and write**. A full run takes a few minutes. Most of it is careful searching and checking.

| Setting in `.env` | Needed? | What it does |
|---|---|---|
| `GEMINI_API_KEY` (or `OPENAI_API_KEY`) | **Yes**, one of them | Writer and reviewers. Set `LLM_PROVIDER` to match. `ollama` runs fully locally. |
| `TAVILY_API_KEY` | Recommended (free tier) | Searches the open web as well as the built-in free sources. |
| `GOOGLE_API_KEY` | Optional | YouTube Data API (durations, views) and Google Books. Without it, YouTube search with oEmbed checks and Open Library are used. |
| `QC_MODEL` | Optional | A different model for the two reviewers than for the writer. |
| `LLM_REQUESTS_PER_MINUTE` | Optional | Pace requests to stay inside free-tier limits (about 10 for free Gemini). |

### Accounts

Lectern works without accounts on your own computer. With Google sign-in, each teacher sees only their own lessons, classes, courses and files.

1. In the [Google Cloud console](https://console.cloud.google.com/auth/clients), create a project and set up the consent screen. It's free, and the basic name, email and picture need no review by Google.
2. Create an OAuth client of type **Web application**. Under **Authorised redirect URIs** add `http://localhost:8420/api/auth/callback`, or the same path on your own address.
3. Put the client ID and secret in `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then restart.

- The first person to sign in keeps everything made before accounts were switched on.
- Lectern asks Google only for a name, email and picture. It stores no Google token, and only a hash of the session.
- Every request is checked twice: once by its address, and again inside each database query.
- Anyone can delete their account with everything in it. Students never need an account.
- To share one Lectern on the internet, with HTTPS and backups, follow [docs/DEPLOY.md](docs/DEPLOY.md). Everyone who signs in shares your AI key.

### Classes, material and courses

- **Classes.** Choose a class beside the quiz steps and its answers stay together. **Classes** shows which wrong ideas came back over time, says when to check again, and writes a review quiz on the most overdue ones. A class is only a name: no students are listed.
- **Material.** From a checked lesson, make an easier version, a harder version, study notes, a worksheet or slides. They use only what the lesson says, and anything that differs from it is listed before you use it. Download as Word or PowerPoint.
  - *Slides* mix ideas with multiple-choice questions for the class and timed activities. Each question comes as two slides, so you can pause before showing the answer. What to say is in the notes.
  - *Harder versions* give each section a real challenge: find the flaw, find the limit, combine two ideas, use one somewhere new, or defend a position. Students get a hint; the answer stays in your copy.
  - *Worksheets* print with ruled lines sized to each answer. Your copy has the answers.
- **Courses.** Paste or upload a syllabus to get a map of lessons and what each one builds on. Lectern then compares the map with the syllabus and lists anything left out. Download the plan as Word. If a class still shows a wrong idea, the next lesson that depends on it opens with a reminder.

### Quizzes on phones

Open a lesson's **Class** tab, make a quiz and press **Open the quiz on phones**. Students on the same Wi-Fi scan the code or type the short address.

- Phones connect to a separate server on port 8421 that can only show a quiz and accept answers. The main app stays on this computer, because it holds the answer keys.
- Right answers are hidden until you close the quiz, unless you choose otherwise. A quiz left open closes itself after 24 hours.
- No names are taken. One phone can answer once; someone determined could get around that by clearing their browser.
- If phones can't connect, your firewall may be blocking port 8421, or the Wi-Fi may stop devices from reaching each other, which is common on school and guest networks. A phone hotspot works. Otherwise use the paper sheets.

### Students teaching each other

Tools for peer discussion usually pair students who disagree on one question, so one teaches and one listens. Lectern looks at the whole quiz and pairs people who can each explain something the other missed. It is a maximum-weight matching over the answers, with no AI, names or seating plan.

1. While the quiz is open, press **Let them teach each other**. Two phones show the same number, and their owners find each other.
2. Each explains one question they had right. Right answers stay hidden from the rest.
3. Press **Ask them again**. Each phone repeats only the question that was explained to it.

The results show which wrong ideas are left. Students have just heard the answer, so a second quiz is still the real test.

**Guess first.** Before the class answers, say how common each wrong idea will be. The results show how close you were. In a [study of science teachers](https://news.harvard.edu/gazette/story/2013/04/understanding-student-weaknesses), those who could predict their students' wrong answers saw larger gains.

To run the tests: `cd backend && .venv/bin/python -m pytest`. Set `TEST_DATABASE_URL` to run them on Postgres.

To run the production setup (API, worker, Postgres, Redis) on one machine: `docker compose up --build`. Before opening it to other people, turn on [accounts](#accounts).

To develop the frontend with hot reload: run `./start.sh`, then `cd frontend && npm run dev`. The dev server on :5173 sends API calls to :8420.

---

## How it works

```
 any topic (level, length, language and objective are optional)      your textbook or notes
        │                                                     │
        ▼                                                     │
 1. Plan        sections and minutes, content forms, questions that need evidence,
        │       wrong ideas students hold (from published studies where possible)
        ▼                                                     │
 2. Research    search ─► judge what is covered ─► search again only for gaps ◄┘
        │       at most 3 rounds; stops if reliable evidence is too thin
        ▼
 3. Draft       written from the plan and evidence; every claim checked and
        │       corrected before you see it (the first version stays in History)
        ├──────────────────────────────┐
        ▼                              ▼
 4. Fact check                  5. Teaching review
    every claim, section           never sees the sources
    by section
        └──────────────┬───────────────┘
                       ▼
 6. Material    slides, worksheet, study notes, easier or harder version: the ones you ticked
                       ▼
     Review · edit · export · exit quiz · results · repair
```

Each step stores its own result in the database. If a step fails, it shows the error and can be retried, and nothing before it is lost.

### Any subject, level and country

- **Subject.** "Normalization" is one lesson in databases and another in statistics. Type the subject with the topic, as in "normalization in DBMS". If a one-word topic belongs to several subjects, the search bar asks which one. The plan, the searches, the sources and the examples then stay inside that subject.
- **Forms.** The plan picks what an expert teacher would use: equations, worked steps, code, timelines, original documents, cases, data, experiments, debates or credited pictures.
- **Figures.** Two to four per lesson, designed from the text after it has been checked, and checked again by a second model. Nine kinds: graphs with sliders, charts, step-by-step processes, cycles, timelines, layers, trees, flowcharts and traces that play an algorithm frame by frame. They are interactive on screen and redrawn for the PDF, Word and PowerPoint. See `backend/app/figures.py`.
- **Level.** Six levels described by age, not grade. Each sets the reading pace, sentence style and how much time goes to reading instead of doing.
- **Length.** 20 to 120 minutes, and the text is measured against it.
- **Language.** 15 languages that can be written, searched, timed and printed. More follow when all four work.
- **Country.** If the right answer depends on the country, as in law, Lectern asks.

### Where facts come from

| Source | Used for |
|---|---|
| **Your upload** (PDF, Word, PowerPoint, text) | First choice, cited by page. Private, and only its text is kept |
| **OpenStax** | Peer-reviewed university textbooks in the lesson's subject, read chapter by chapter. 73 books, mostly in English |
| **OpenAlex** | Published research. Retracted papers are excluded |
| **ERIC** | Studies of what students misunderstand |
| **Wikipedia**, in the lesson's language | Background and definitions |
| **MDN** | Web development |
| **Tavily** (optional key) | Official and educational pages on the open web |

Ratings come from a fixed, readable list that recognises government and university addresses worldwide. The AI never sets a rating.

### The two QC layers

| | QC 1: Research and factual accuracy | QC 2: Instructional quality |
|---|---|---|
| **Role in the prompt** | Skeptical fact-checker who did not write the lesson | Senior instructional designer reviewing a colleague's lesson |
| **Input** | Lesson + full source excerpts | Lesson + objective + measured timing (no sources) |
| **LLM judges** | Every factual claim, section by section, each as *supported / well established / unsupported / misleading / incorrect*, with source IDs. Also relevance and reliability of each source, and gaps and inconsistencies | Coverage of each part of the objective and whether learners *practise* it. 8-point rubric (1–5). Strengths |
| **Automated checks** | Every citation exists. Breadth of sources. Weak sources cited. Explanation sections without citations. Unverified links. YouTube links verified | Planned time adds up to the lesson length. Measured time is within 11% of it. Student work, check and recap present. Quiz size and answer key. Every objective term covered. Readability for the level (English) |
| **Output** | Separate report with issues and ready-to-apply fixes | Separate report with issues and ready-to-apply fixes |

Each issue quotes the exact passage and proposes replacement text, so **Apply change** is a direct text replacement with no extra AI call. If the instructor has since edited that passage, **Apply with AI** makes the change with one targeted call. Every applied fix, edit and draft is saved as a version, and any version can be restored.

---

## The learning loop

| Part | How it works |
|---|---|
| **Misunderstandings** | Three per lesson. Each gets a labelled "Common mistake" box, which is the passage a repair rewrites. "Found in a source" is only claimed when the quoted words are really in that source |
| **Quiz rules** | Plain code checks every quiz: 5 questions, one right answer each, every misunderstanding tested at least twice. Printing locks the quiz |
| **Reading sheets** | Four corner markers flatten the photo, a QR code identifies the quiz, and each bubble's darkness is measured. Doubtful marks go to the teacher |
| **What didn't land** | Arithmetic, not AI: linked wrong choices ÷ answers. Flagged at 25% or more, with at least 3 choices |
| **Repairs** | Fact-checked first. One that fails can't be applied |
| **Comparison** | Says "changed after the repair", never "caused by", and warns when fewer than 10 people answered |

**Reading accuracy so far:** on 400 unseen *simulated* photos with harsh shadows, blur, curl and rotation, 399 were read and 1 was refused with a request to retake. All 1,995 answers it accepted were correct. See [what was tuned](docs/TUNING.md). Real photos haven't been tested yet. Try it with `python -m tests.stress_scan` in `backend/`.

## Courses, memory and other formats

| Part | How it works |
|---|---|
| **Classes** | A class is only a name. Results are kept per class and side by side. A pile added under the wrong class can be moved |
| **Memory** | Bookkeeping, not AI. After a clear check, the next one is due in 7, then 21, then 56 days; after a poor one, in 3. An idea that returns is shown as "came back" |
| **Courses** | Every link points to an earlier lesson, so a course can't contain a loop. Weak ideas are followed through the whole chain of prerequisites |
| **From one lesson** | An easier and a harder version, study notes, a worksheet with answers, and slides. Each is compared with the checked lesson, and marked out of date when the lesson changes |
| **Rules in plain code** | An easier version keeps the lesson's sections, order, diagrams and at least 70% of its length, with clearly shorter sentences. In a harder one, every section has a challenge that is long enough to do alone, isn't copied from the lesson, and has an answer in the teacher's notes only. Every worksheet task needs an answer with the same number. Slides need questions with one right option. Lost accents are restored from the lesson. A draft that breaks a rule is written once more, and anything still wrong is shown to the teacher |
| **Word and PowerPoint** | Editable files with teacher notes, credits and alt text. Simple equations stay editable. Those LibreOffice would misread, such as P(A\|B), become pictures |

## Design decisions

- **Real research, not model memory.** The writer only sees text that was actually fetched, and must cite it by ID. This lets QC 1 check claims against evidence instead of asking the model whether its own text sounds right.
- **Source reliability uses a fixed list, not the LLM.** Publisher tiers (standards and official docs → established references → tutorials → unrated → blogs) live in `backend/app/sources.py`. Anyone can read why a source got its rating, and the result is the same on every run. QC 1 then adds its own judgement on top.
- **Videos are verified.** A video is only offered to the writer if YouTube's oEmbed endpoint confirms it exists. Videos labelled as another language are filtered out. QC 1 fails any YouTube link in the lesson that research did not verify.
- **Time is measured, not just claimed.** `timing.py` reads each `## Section (N min)` heading and estimates real time at the level's reading pace, plus time for code, tables, equations and pictures, and for the questions and pauses while a teacher explains. Student work counts at its planned time.
- **Two independent reviewers.** Different roles, different inputs, no access to each other's output, and optionally a different model (`QC_MODEL`). This keeps the reviews from being the writer marking its own work.
- **Fixes that apply without AI.** Reviewers must quote the exact passage. The tool finds it even if whitespace or quote styles differ, and replaces it. This is fast, uses no extra AI calls, and is reproducible.
- **Each model has a job.** The strongest model writes. A fast one plans, judges sources and checks claims, about 15 to 20 short calls per lesson. Workers share one queue so they stay inside provider limits.
- **Nothing is lost.** Every draft, save, applied fix and restore is a row in `versions`. Unsaved editor text is also kept in the browser and offered back after a refresh. Steps that were cut off by a server restart are marked as failed and can be retried.

## Error handling

| Situation | What happens |
|---|---|
| Empty topic, or an objective of under four words | Checked in the form or on the server, with a message under the search bar |
| A bare or misspelt topic, such as "teach me about pythagorus for class 8" | The plan corrects the title and chooses an objective that fits one lesson |
| Slides, worksheet or notes can't be made | The lesson is kept. **Retry this step** makes only what is missing |
| No API key | The form explains which key is missing. Nothing is queued |
| The model hangs or reasons for too long (a minute for lightweight models) | That passage is asked again without reasoning |
| Rate limit, 5xx error or timeout from the LLM | Up to 7 attempts with growing waits (respects `Retry-After`), then a readable error and **Retry** |
| Truncated, empty or non-JSON model output | Rejected with a clear message. JSON gets one automatic repair attempt |
| A research provider fails | Falls back to the next provider and records a note on the Sources tab |
| Server or worker stopped mid-run | The lesson goes on by itself from the step it was at. After three times in a day it waits for you |
| The job queue is lost | The database knows what is waiting and sends it again within two minutes |
| Unsaved edits | Warning before leaving the page. A copy is kept in the browser. QC fixes are blocked until you save, so they can't overwrite your edits |

## Project structure

```
backend/app/
  main.py        API routes, health check, serves the built UI
  planner.py     the topic plan (plan_prompts.py)
  agent.py       the research agent
  providers.py   Wikipedia, OpenAlex, ERIC, Commons pictures
  openstax.py    textbook chapters, chosen by subject
  subject.py     which subject a searched topic is for
  figures.py     designs and checks the figures; figure_art.py draws them on paper
  research.py    MDN, Tavily, books, YouTube
  documents.py   uploads and passage search (library_api.py)
  verify.py      checks every claim
  pipeline.py    runs the steps, retries, applies fixes
  matching.py    finds passages by words, in any language
  sources.py     source ratings; locale_data.py has levels and languages
  prompts.py     writer, QC 1, QC 2 and revision prompts
  checks.py      automated QC checks and exact-passage matching
  timing.py      measures lessons against their planned time
  export.py      Markdown, HTML and ZIP exports
  llm.py         Gemini / OpenAI / Ollama over plain HTTP
  loop_api.py    routes for the learning loop
  quiz.py        misunderstandings, quiz rules, answer-key check
  sheets.py      printable answer sheets
  scan.py        reads photographed sheets
  results.py     what didn't land, before and after
  repair.py      lesson repairs and starters
  classes.py     results per class
  memory.py      what to check again, and when
  courses.py     syllabus to linked lessons (course_api.py)
  derived.py     versions, notes, worksheet, slides
  office.py      Word and PowerPoint files
  jobs.py        background jobs on threads or Celery (worker.py)
  schema.py      tables; db.py and loop_db.py read and write them
backend/migrations/  database changes, applied on start
backend/evals/   benchmark for the fact checker
backend/tests/   offline tests
frontend/src/    React + TypeScript UI
docs/            fact-verification notes and demo script
```

## Tested topics

1. **HTTP Requests and Responses**: the sample from the brief.
2. **Git Branching and Merging**: *Create and switch between Git branches, merge a branch into main, and resolve a simple merge conflict.*

See [docs/FACT_VERIFICATION.md](docs/FACT_VERIFICATION.md) for the key facts in each lesson, checked against authoritative sources, and examples of what each QC layer caught.

## Known limitations

- Without a Tavily key, research uses encyclopedias and paper abstracts, not the open web. Uploading your own material gives the best results.
- The stronger free models are often overloaded. A lightweight model then writes the lesson, and the checks matter more.
- Reviewers are LLMs and can be wrong. Their findings are recommendations for the instructor, not automatic edits.
- Timing is an estimate based on reading speed. Instructor-led delivery will vary.

## Acknowledgements

Open-source libraries: FastAPI, Uvicorn, SQLAlchemy, Alembic, Celery, OpenCV, ReportLab, python-docx, python-pptx, pypdfium2, Pillow, httpx, python-dotenv, Python-Markdown, pytest, React, React Router, react-markdown, remark-gfm, Vite, and the Source Serif 4, IBM Plex Sans and IBM Plex Mono typefaces (via Fontsource, SIL Open Font License) and DejaVu Sans.
Data sources: Tavily, MDN Web Docs (CC-BY-SA), Wikipedia (CC BY-SA), OpenStax (CC BY or CC BY-NC-SA, used as evidence and linked, never copied), OpenAlex (CC0), ERIC, Wikimedia Commons (credited per picture), Google Books, Open Library, YouTube.
