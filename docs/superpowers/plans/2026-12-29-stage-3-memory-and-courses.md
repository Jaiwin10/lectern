# Stage 3: Memory and Courses Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Lectern follows a class over a term: separate results per class, misunderstandings that are checked again weeks later, linked lessons, and every format a teacher needs from one checked lesson.

**Architecture:** Class results, memory and scheduling are plain arithmetic over stored answers. Derived material (notes, worksheet, easier and harder versions, slides) is written only from the checked lesson, then compared with it. Word and PowerPoint reuse the parsing, equations and diagrams built for the PDFs.

**Tech Stack:** Stage 2 stack plus python-docx and python-pptx.

**Spec:** `docs/superpowers/specs/2026-12-29-lectern-learning-loop-design.md`, sections 3, 4 and 12

## Global Constraints

- No student names. A class has a name the teacher types, nothing else.
- Existing quizzes and results keep working. Answers without a class stay under "No class".
- Memory reports what was observed. It never says a class "knows" something.
- Derived material adds no facts. When the lesson changes, it is marked out of date.
- PDF export belongs to the front-end chat.

## Review Focus

1. A pile of sheets uploaded under the wrong class: they can be moved, not re-photographed. (Task 1)
2. A class is deleted: its answers stay, under "No class". (Task 1)
3. A misunderstanding that seemed fixed comes back: shown as "came back", not averaged away. (Task 2)
4. A course map with a loop, or a lesson that depends on a later one: refused with the names. (Task 5)
5. A worksheet made before the lesson was corrected: clearly out of date everywhere. (Task 3)

## Tasks

- [x] **1. Classes.** `classes` table; `responses.class_id`, `quizzes.class_totals`; `classes.py`, routes, results per class and side by side. `results(quiz, class_id)` with `None` for everyone and `"none"` for answers without a class.
- [x] **2. Memory.** `memory.py`: `timeline(class_id) -> list`, statuses `still_common`, `came_back`, `holding`; next check after 7, 21, then 56 days, or 3 days if still common. Mixed review quizzes that re-test the three most overdue ideas across lessons.
- [x] **3. Derived material.** `derived.py` and table `derived`: `support`, `stretch`, `notes`, `worksheet`, `slides`. Checked against the lesson; differences are fixed or shown.
- [x] **4. Word and PowerPoint.** `office.py`: `docx(lesson, text) -> bytes`, `pptx(lesson, slides) -> bytes`. Equations and diagrams as pictures, citations and credits kept, teacher notes in the speaker notes.
- [x] **5. Courses.** `courses` table, `lessons.course_id`; `courses.py` turns a syllabus into linked lessons. A new lesson knows what was taught before, and opens with a refresher when memory shows a needed idea is still weak.
- [ ] **6. Live run** on the production stack, documentation, push, and a hand-over to the front-end chat.
