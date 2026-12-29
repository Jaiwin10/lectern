# Stage 2: Any Topic, Anywhere Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trustworthy lessons on any subject, level, length and supported language, with quality measured by a benchmark instead of assumed.

**Architecture:** A `plan` step runs first and drives everything after it. A bounded research agent gathers evidence for each planned question. Every claim is checked against sources, once before the teacher sees the draft and once as the independent review. An evaluation harness measures the checker, and prompts and models are chosen by its numbers.

**Tech Stack:** Stage 1 stack plus pgvector, Gemini embeddings, OpenAlex, ERIC, Wikimedia, nh3, latex2mathml.

**Spec:** `docs/superpowers/specs/2026-12-29-lectern-learning-loop-design.md`, sections 4, 5 and 12

## Global Constraints

- Source order: the teacher's upload, official and academic, established references, everything else. The AI never sets a rating.
- Fewer than 3 relevant sources rated "good" or better and no upload: stop, unless the teacher accepts a lasting warning.
- Lesson length 20 to 120 minutes. No AI-generated images. Uploads are private and never republished.
- "Found in research" is shown only when the quoted words are really in the source.
- Old lessons and the current screens keep working.
- OpenStax is not used: its terms restrict use in AI products without permission.

## On "fine-tuning"

There are two ways to tune a model. **Tuning the system** (prompts, evidence, checks and model choice, judged by a benchmark) works now and is done here. **Training model weights** needs hundreds of good examples. Lectern has none yet, and training on AI output would teach a model to copy AI output. The right data is teachers' own corrections, collected with consent. When it exists, the first model to train is the claim checker, because the benchmark can prove whether it improved.

## Review Focus

1. A scanned textbook with no readable text: say so, never index emptiness. (Task 2)
2. Instructions hidden in a source or upload: treated as text, never followed. HTML in lessons can't run scripts. (Tasks 2, 5)
3. A source service that is down or rate-limited: the others still count, and the lesson says what was missed. (Task 3)
4. A topic with almost no reliable sources: stops instead of inventing. (Task 3)
5. Non-English headings: timing and structure checks still recognise the sections. (Task 1)

## Tasks

- [x] **1. Foundations.** `locale_data.py` (levels, 12 languages, sheet strings), migration `0003`, `timing.estimate(markdown, minutes=45, plan=None)`, worldwide source ratings, Unicode keywords. Tests: Spanish plan headings time correctly; `.gob.mx`, `.ac.in`, `.go.jp` rate high; `gov.evil.com` doesn't.
- [x] **2. Uploads.** `documents.py`: PDF, Word, PowerPoint and text by page; `search(document_ids, query, limit)` combining meaning and keyword search. Tests: page numbers survive; an image-only PDF is refused; keyword search works when embeddings fail; SQLite and pgvector agree.
- [x] **3. Research agent.** `providers.py` (Wikimedia, OpenAlex, ERIC, MDN, Tavily) and `agent.py`: at most 3 rounds, a visible trace, coverage per question, the too-few-sources rule. Tests with scripted providers: searches again only for gaps; stops at the budget; survives a dead provider; stops on thin evidence.
- [x] **4. Topic plan.** `planner.py`: content forms, timed sections, evidence questions, misunderstandings from ERIC studies. Tests: minutes always add up; edits are validated; a made-up study quote becomes "AI suggestion".
- [x] **5. Writing and checking.** Writer prompt built from the plan; `verify.py` checks every claim section by section; corrections before delivery are recorded in History; equations, Mermaid and credited Commons pictures; sanitised export. Tests per rule.
- [ ] **6. Benchmark.** `evals/`: plant errors in real lessons across 6 subjects, measure catches and false alarms, compare the old checker, the new checker and models. Publish `docs/EVALUATION.md` with raw counts, including poor results.
- [x] **7. Live lessons** in 6 subjects plus one other language on the production stack, read critically, then documentation and push.

## Outcome so far

- Tasks 1 to 5 are done. **Task 6 is partly done:** 4 lessons and 40 errors measured, of the 12 lessons in 6 subjects the design asks for. Task 7 is done: seven lessons in seven subjects, one of them in Spanish, ran on Postgres, Redis and Celery, and measured within 8% of their planned length.
- **Found by running it live:** research accepted plenty of sources that didn't answer the lesson's questions (coverage now decides); lengthening failed silently on text with equations (sections are now expanded one at a time in plain Markdown); article clean-up took 4.5 seconds and now takes 0.05; quick jobs waited behind whole lessons (they have their own queue).
- **Dropped:** Wikibooks, whose community pages added little for the extra requests. Original upload files aren't stored, so S3-compatible storage isn't needed yet.
- **Open:** pictures from Commons are tested with sample data only, because Wikimedia limited this network. Lessons haven't been read by subject teachers. The strongest writing model was overloaded, so live lessons used a lightweight one. Citation flags are still frequent on law and maths lessons.
