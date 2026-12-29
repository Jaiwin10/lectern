# Lectern: study content that learns from students

Design, 29 December 2026. Status: **approved**, then widened at the user's request to an industry-level product. Section 12 holds the wider scope and wins where it differs from sections 1 to 11.

Items marked **(my call)** were not discussed in detail. Change any of them.

## 1. What we're building and why

Lectern turns any topic into checked, cited study content, finds out what students misunderstood, and repairs the exact passage that failed.

- **For:** any teacher, lecturer or study content creator, on any topic, at school or college level.
- **Why:** to be the flagship project on a resume, and to be useful to real teachers.
- **What makes it different:** AI lesson generators are common. Tools that scan quizzes and suggest reteaching exist too. Lectern links each misunderstanding to a passage, repairs it, and records whether the next result improved. We claim that combination, never "nothing like this exists".

### Success

1. A real teacher runs the full loop with a real class: lesson, quiz, repair, second quiz.
2. A teacher can go from a photographed pile of 30 sheets to "what didn't land" in under 5 minutes.
3. We publish how many planted errors the fact checker catches, by subject, including poor results.
4. A visitor can click through a finished example without an account.

### Not in version one

Slides, video, a student chatbot, a marketplace, essay marking, student accounts, individual student tracking, sharing repairs between teachers, languages other than English, Word export.

### This fails if

- It becomes another generator with a quiz attached.
- Teachers need training, or students need logins.
- It presents a guess as a measurement.
- It writes confidently on a topic it found no good sources for.

## 2. What the user sees

Three screens replace today's six tabs.

### Plan

```
What are you teaching?   [ Photosynthesis                    ]
By the end, students can [ Explain how plants make glucose   ]
Level  [ Grade 9 v ]     Length [ 40 min ]
Your material (optional) [ + Add PDF, Word or text ]
                                              [ Make a plan ]

Topic plan                                            [Edit]
  Uses:     labelled diagram, process steps, experiment
  Sources:  your textbook first, then academic and official
  Students often think:
    1. Plants get their food from soil          (from you)
    2. Plants only respire at night             (found in S3)
    3. Oxygen comes from carbon dioxide         (AI suggestion)
                                          [ Write the lesson ]
```

The user can edit, add or remove anything in the plan. Misunderstandings the teacher supplies come first. Every one shows where it came from.

### Lesson

The lesson is on the left, with one list of recommendations on the right. That list merges fact, teaching and classroom findings, with serious ones first. Each has **Apply**, **Apply with AI** and **Dismiss**, as today. Full review reports, sources and history stay available behind a "Details" link.

An **Export** button offers the lesson, study notes, worksheet and exit quiz.

### Results

```
Exit quiz, 32 answer sheets                    Add results v

Didn't land
  "Plants get their food from soil"
  Q2: 14 of 32    Q4: 11 of 32
  Lesson passage: "Roots take in water and minerals..."
  [ See repair ]   [ 5-minute starter ]   [ Question was confusing ]

After the repair
  First quiz 25 of 64 answers   ->   Second quiz 9 of 60 answers
```

The numbers are examples.

## 3. The loop

### Misunderstandings

Each lesson targets **3** misunderstandings. Each is linked to the passage meant to prevent it, stored as a section heading plus an exact quote. The existing passage matcher finds the quote again after edits. If it can't, Lectern asks the user to pick the passage; it never guesses silently.

### Exit quiz

- 5 multiple-choice questions, options A to D, one correct.
- Each wrong option maps to one targeted misunderstanding or is labelled "other mistake". Options are never forced to fit.
- Each misunderstanding is tested by at least 2 questions.
- The user reviews and edits the quiz before use. Printing it or opening its link **freezes** it. Later edits create a new quiz.
- The second quiz uses different questions on the same misunderstandings, with the same number of questions per misunderstanding.

### Adding results

All three routes produce the same thing: how many people chose each option.

**Photographed sheets**
- A one-page printable sheet has questions, answer bubbles, corner markers, and a QR code holding the quiz ID and a random sheet number. No names.
- The user uploads photos (one sheet each) or a multi-page scanned PDF.
- Ordinary image processing straightens the page and measures each bubble. **Photos are never sent to an AI service.**
- Clear answers are read automatically. Faint, double or crossed-out marks are shown to the user as a small crop to settle. Blank is recorded as blank.
- If a sheet number appears twice, Lectern asks whether it's a repeat photo or a photocopied sheet.
- Photos are deleted once read. Unresolved crops are deleted when settled, or after 24 hours.

**Quiz link**
- For content creators or classes with devices. Opens on a phone, needs no login, collects no name.
- One response per browser, best effort. The owner can close the link.
- Answers and explanations appear after submitting; the owner can turn this off. **(my call)**

**Typed totals**
- A small grid: how many chose A, B, C, D and blank for each question. This is the backup when photos fail.

### Deciding what didn't land

This is arithmetic, not AI:

> rate = wrong choices linked to the misunderstanding ÷ answers given to the questions that test it

Blanks are left out of the bottom number and shown separately. This works the same for all three routes.

A misunderstanding is flagged at **25% or more, with at least 3 such choices (my call)**. Below 10 responses, Lectern shows raw counts and says the group is too small to draw a conclusion.

The user can mark a question as confusing, which removes it from the calculation. A wrong answer can mean a bad question, not a bad lesson.

### Repair and starter

For each flagged misunderstanding, the AI receives the passage, the results and the sources. It returns:

1. A repair to that passage, in the existing issue-and-fix format.
2. A 5-minute starter for the next class: a short activity, a corrected explanation and one check question.

Both are fact-checked against the sources before being shown. If that check fails, they are shown with the problem marked and no one-click Apply. Nothing changes without the user's approval.

### Before and after

Results store the exact lesson version taught. The comparison always shows raw counts and the wording "changed after the repair", never "caused by". Quiz difficulty, extra teaching and who was present can all affect it. If a different group took the second quiz, the user marks it as such and Lectern labels the comparison.

## 4. Covering any topic

### Topic plan

One AI call proposes, and the user can edit:

- the content forms needed: equations, code, diagram, timeline, original documents, cases, data, worked steps, experiment
- the section outline and minutes, adding up to the chosen length (20 to 120 minutes)
- the country or curriculum, asked only when it changes the answer, such as in law or tax
- likely misunderstandings, each with its origin

The writing prompt is assembled from the plan. Today's code-specific instructions become one content form among many.

### Sources

Order: the user's upload, then official and academic sources, then established references, then everything else.

- Reliability stays a fixed, readable list, extended beyond tech. The AI never sets a source's rating.
- MDN is searched only for web and coding topics.
- An academic search is added using a free public index such as OpenAlex. **(my call)**
- **Too few sources:** if there are fewer than 3 relevant sources rated "good" or better, and no upload, Lectern stops. The user can add material, or continue with a warning that stays on the lesson and its exports.
- Uploads are private to their owner, cited by page where possible, and never republished.

### Equations and diagrams

- Equations are written in LaTeX and rendered on screen and in print.
- Processes, timelines and structures use Mermaid diagrams.
- Labelled pictures, such as a cell, come from openly licensed Wikimedia Commons images with credit. If none fits, the lesson describes the picture instead. No AI-generated images.

### Exports

Study notes and the worksheet are made only from the checked lesson and add no new facts. If the lesson changes, they are marked out of date until regenerated. Everything prints from the browser or saves as PDF. The current Markdown and zip exports stay.

## 5. Proving the fact checker works

Today the AI picks 10 to 15 claims itself, so its percentage says little. Changes:

- Check **every** factual claim, section by section, against the sources.
- Replace the percentage with plain counts: supported, unsupported, misleading, incorrect.

**Benchmark:** 12 lessons, 2 in each of 6 subjects (coding, maths, biology, history, economics, law). Each gets 10 planted errors: wrong numbers, reversed relationships, overstatements, invented facts and mismatched citations. A person confirms each planted error is wrong and corrects the unplanted copy first.

We publish errors caught and false alarms per subject, with raw counts. The writer, the error planter and the checker use separate prompts, and different models where possible. The test set and script live in the repository so others can rerun it.

**Photo reading** gets its own test: at least 200 photographed sheets in varied light, angles and pens. Target: at least 99% of automatically accepted answers are correct, with the share sent to the user reported too.

## 6. Accounts, hosting and privacy

- One hosted server, Google sign-in, invite-only at first. **(my call)**
- A public, read-only demo class using made-up results, clearly labelled as made up.
- Each account sees only its own lessons, uploads and results.
- Daily limits per account, plus rate limits on public quiz links.
- Local mode without sign-in keeps working through `./start.sh`.
- No student names, emails or accounts anywhere. Sheet numbers aren't linked to people or across quizzes.
- **Free only (the user's decision, 29 December 2026).** Lectern never requires a paid service. Each teacher runs it with their own free key or a local model. There is no shared server that spends one key for everyone; section 13 has the details.

## 7. Approaches considered

| Decision | Options | Picked |
|---|---|---|
| Product direction | Better generator; reteaching tool; lesson that learns | **Lesson that learns**, because generators are crowded |
| Any topic | One general prompt; hand-built subject versions; editable topic plan | **Topic plan**: general prompts are bland, hand-built versions never finish |
| Paper answers | Bubble sheet; AI reads handwriting; typed totals | **Bubble sheet plus typed totals**: accuracy is testable and photos stay private |
| Codebase | Rewrite; build on it | **Build on it**: citations, passage fixes and versions are what the loop needs |

"Any topic", building on the current code, and starting this design were the user's decisions. The other picks were proposed in conversation and are confirmed by approving this document.

## 8. How it fits the current code

Stack stays FastAPI, SQLite, React and TypeScript.

| Area | Change |
|---|---|
| `db.py` | Add plans, misunderstandings, quizzes, questions, options, sheets, result totals, uploads, users. Existing lessons migrate at 45 minutes, with audience as their level |
| `pipeline.py` | Add plan, quiz, repair and derived-export steps. Same retry behaviour |
| `prompts.py` | Assemble the writer prompt from the topic plan. Correct the teaching review's "150 words/min" to match the 130 used by `timing.py` |
| `timing.py` | Replace fixed 45 with the lesson's length; scale the tolerance |
| `research.py`, `sources.py` | Uploads, academic search, wider ratings, too-few-sources rule |
| `checks.py` | Reuse passage matching for misunderstanding links |
| New `quiz.py`, `scan.py`, `results.py` | Quiz rules, sheet reading with OpenCV, arithmetic |
| Frontend | Three screens, quiz link page, print views |

Rules in sections 3 and 4 that don't need AI are plain code with offline tests. If an AI-written quiz breaks the rules, it gets one automatic retry, then a clear error.

## 9. Build order

Each stage is usable on its own and gets its own plan.

1. **Production base and the loop.** Postgres, migrations, job queue, containers, automated tests; then misunderstandings, quiz, sheets, photo reading, typed totals, results, repair, starter, second quiz. *Done when:* the loop runs start to finish with a live AI model on Postgres and Redis.
2. **Any topic.** Research agent, topic plan, uploads with search, wider sources, equations, diagrams. *Done when:* lessons in all 6 benchmark subjects pass a human read. The teacher trial can start here.
3. **Memory and courses.** Misunderstanding memory across lessons, course maps, three difficulty versions, study notes, worksheet, Word and PowerPoint export.
4. **Proof.** Check every claim, run the benchmark, publish results, run a small version on every change.
5. **Launch.** Hosting, sign-in, organisations, quiz links, monitoring, demo class.
6. **Connect.** Google Classroom, LTI 1.3, QTI export, MCP server, more languages.

## 10. Left to the builder

Exact table columns, sheet layout measurements, bubble thresholds (set from the photo test), hosting provider, component structure and prompt wording.

## 11. Known limits

- Multiple choice finds misunderstandings. It doesn't judge essays, speaking or practical skills.
- The link between a wrong answer and a passage is a well-founded guess, and the screen says "linked passage", not "cause".
- One class is promising evidence, not proof.
- People who answer a public link choose to, so they may not represent all students.

## 12. Industry-level scope

Added after approval, when the user asked for major technologies and more functions. Rule: every technology has a job. All picks here are **(my call)**.

### Technology

| Technology | Its job |
|---|---|
| **FastAPI, React, TypeScript** | Already here and suited to the work |
| **PostgreSQL** with SQLAlchemy and Alembic | Several users and workers at once; versioned schema changes |
| **pgvector** | Finds the right page of an uploaded textbook by meaning (stage 2) |
| **Celery and Redis** | AI work survives restarts and scales past one server |
| **OpenCV** | Reads answer sheets without sending photos to an AI service |
| **S3-compatible storage** | Uploaded files (stage 2) |
| **Docker and GitHub Actions** | Same setup everywhere; tests on every change |
| **OpenTelemetry and Sentry** | Speed, errors and AI cost per lesson (stage 5) |
| **Google sign-in, organisations, roles** | Schools and departments (stage 5) |

`./start.sh` keeps working with SQLite and background threads, so anyone can try Lectern without installing servers.

**Left out on purpose:** Kubernetes, Kafka, microservices and custom-trained models. Nothing at this scale needs them.

### New functions

- **Research agent.** Plans searches, reads, notices which parts of the objective lack evidence, and searches again within a fixed budget. Its steps are visible to the user.
- **Misunderstanding memory.** Later quizzes re-test earlier misunderstandings, so Lectern shows whether learning lasted.
- **Course map.** Turns a syllabus into linked lessons. A weak idea in lesson 3 adds a short refresher to the lesson that depends on it.
- **Three versions** of a lesson: extra support, standard and stretch, from the same checked facts.
- **Department library.** Share a lesson with its evidence: which classes used it, what failed and what was repaired. Student answers are never shared.
- **Works where teachers work.** Google Classroom, LTI 1.3 for systems such as Moodle and Canvas, QTI quiz files, Word and PowerPoint.
- **MCP server.** Lets AI assistants use Lectern's checked lessons and results, with the owner's permission.
- **More languages**, with the fact check run in the lesson's language.

These replace the matching "not in version one" entries in section 1. Student accounts, essay marking, individual student tracking and a student chatbot stay out.

## 13. Free only

The user decided that Lectern stays completely free. This replaces anything above that assumes a paid AI plan or a hosted service with a shared key.

- **How teachers get it:** they run it themselves with their own free key, or fully locally with Ollama.
- **What is public:** a read-only demo with finished examples. It makes no AI calls, so it costs nothing to run.
- **Living inside the allowance:** stand-in models, remembered answers, and lessons that continue by themselves when the allowance returns. Free allowances are used as each provider offers them. Lectern doesn't combine several keys to get around a limit.
- **Privacy:** the free Gemini terms let Google use what is sent. The upload screen must say so in plain words, before a file is chosen.
- **What this rules out for now:** a hosted service for whole schools, and live AI features for many users at once. Sign-in, organisations and the department library (section 12) wait until there is a free way to run them.
