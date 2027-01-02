# What was tuned, and how it was measured

Lectern uses free models from Google that can't be retrained: in December 2026, none of the 75 models a free key could see allowed tuning. What can be tuned is everything around them: which evidence they read, what plain code checks, and how photos are read. The fact checker has [its own page](EVALUATION.md).

Settings were chosen on one half of the data and measured on the other half, except where a table says so.

## Knowing which subject a topic is for

"Entropy" is one lesson in physics and another in information theory. Lectern asks only when a single word names several different lessons. An AI assistant wrote 114 topics for this. The question was improved on the first 90. On the last 24, which weren't used for that:

| Topics | Right |
|---|---|
| Belongs to several subjects, so Lectern should ask | 10 of 12 |
| One subject, or the teacher already named it, so it shouldn't | 8 of 12 |

The wrong questions were about *Macbeth*, monopoly, apartheid and haiku. Pressing the button again goes on without an answer, so a wrong question costs one press. The answer takes about a second. If the model is busy, Lectern doesn't ask. Run it with `python -m evals.subjects fresh`.

**Textbooks.** OpenStax's search finds only paragraphs that hold every word of a question, and its best matches were pages of key terms and review questions. Six of nine test questions found nothing. Now a long question is shortened word by word until something is found, pages that only list are left out, and a chapter named after the topic comes first. All of 11 test questions then found a chapter, though for two of them (the 10 percent rule in ecology, and the causes of the First World War) it wasn't a good one. The model that judges sources leaves those out.

## Finding evidence

**Cutting a long page to an excerpt.** Articles average about 30,000 characters. The model that judges sources reads 1,400 of them. The writer read 3,500 when this was measured, and reads 5,000 now. If the answer isn't in the excerpt, the lesson can't use it. 936 questions on 24 unseen SQuAD articles:

| Excerpt | Questions sharing it | Answer kept, before | Now |
|---|---|---|---|
| 1,400 characters | 1 | 38.8% | **95.0%** |
| 1,400 characters | 3 | 22.6% | **84.9%** |
| 3,500 characters | 1 | 89.2% | **97.2%** |
| 3,500 characters | 3 | 60.1% | **94.7%** |

Before, whole paragraphs were picked by counting shared words, and one that didn't fit was skipped. Now each question takes turns picking its best one or two sentences, and rare words count for more.

**Finding the right page of a teacher's file, by words.** 558 unseen XQuAD questions per language, about 120 pages each. How often the right page came first:

| | English | Spanish | German | Arabic | Hindi | Chinese | Turkish | Vietnamese | Russian | Average |
|---|---|---|---|---|---|---|---|---|---|---|
| Before | 92.5% | 90.0% | 86.0% | 83.9% | 89.4% | 92.5% | 82.3% | 90.0% | 80.5% | 87.5% |
| Now | 92.5% | 93.4% | 91.9% | 90.1% | 88.4% | 92.5% | 90.0% | 90.5% | 91.6% | **91.2%** |

Words now also match by four-letter pieces, which helps where endings change. Hindi lost one point. A search takes about 7 ms instead of 53.

**Words and meaning together.** The two searches used to be merged by position, so a chance word match counted as much as a real answer. Now their scores are added. How often the right page came first, for 80 unseen questions per pair of languages, in English, Spanish and Hindi:

| | Before | Now |
|---|---|---|
| Question and file in the same language | 94.6% | **97.5%** |
| Question and file in different languages | 82.5% | **94.8%** |

The weights were chosen on the other half, where every value from 0.1 to 0.5 gave nearly the same result.

**Large files.** The free allowance covers about 100 passages a minute. A big textbook used to stop part-way and never continue, and search then favoured the pages it had reached. Indexing now keeps to the limit, continues by itself, and is used only when the whole file is done.

## Reading answer sheets

Simulated photos with blur, shadow, curl, noise and any rotation, five answers each:

| | Photos | Read | Refused | Answers wrong |
|---|---|---|---|---|
| Before | 400 | 329 | 71 | 0 |
| Now, the same photos | 400 | 400 | 0 | 0 of 2,000 |
| Now, unseen photos | 400 | 399 | 1 | 0 of 1,995 |
| Now, a thumb over one corner | 100 | 100 | 0 | 0 of 500 |

- **Corners:** a blurry photo is sharpened step by step until the corner squares are found. Three are enough if the whole box is in the picture.
- **Square code:** Lectern knows which quiz is being marked, so a blurry code is compared with all million sheet numbers that quiz can have. It counts only if one fits well and clearly beats the rest. On 156 very blurry codes, the right number always won, by 0.29 or more. Codes from a different quiz never led by more than 0.06, and the limit is 0.18.

**These are simulations.** Real photos of real sheets still need testing.

## Checking sums

Plain code now also reads sums written as formulas, such as `$0.999 \times 0.01 = 0.0999$`. Across 68 Wikipedia articles on maths and science with 2,822 formulas containing numbers and an equals sign, it flagged one formula. That one is a wrong step shown on purpose, in an explanation of a common mistake. The older check on plain-text sums raised 28 flags there, nearly all on Wikipedia's page codes, which lessons don't contain. Neither flagged anything in the 13 correct benchmark lessons. In the versions with planted mistakes, it alone finds 3 of the 19 changed numbers instead of 1. Most of the others aren't sums, so the AI checker has to find them.

One bug was found later by reading a finished lesson: when a unit in LaTeX followed a decimal, as in `1.50 \text{ bits}`, the check read only the 1 and "corrected" 1.50 to 1.5.50. It is fixed and tested.

The scores in [EVALUATION.md](EVALUATION.md) are from before this was added.

## Never teaching a mistake by accident

The first full lesson made from the search bar stated two wrong ideas as plain sentences and corrected them only afterwards. A student who skims would learn the mistake. Now every wrong idea sits in a box labelled "Common mistake" in the lesson's language. If the AI forgets the label, code adds it.

Each idea is also linked to its box by code. Before, a lesson's own ideas had no linked passage, so a repair after the quiz had nothing to rewrite until the teacher picked one.

## Choosing the wrong ideas to correct

These ideas decide what the quiz tests and what gets repaired. For one real supply-and-demand lesson, all three were about university degrees and worker shortages, taken from education studies that happen to use the same words. The instructions now ask for mistakes a student would make while doing exactly what the objective says, and a check drops repeats and off-topic ideas.

- **The failing lesson, six tries each:** before, all six tries were about degrees and jobs instead of the objective. Now all six are about shifts, movements along the curve and equilibrium.
- **Eight other topics:** no difference. Another model graded 20 of 24 ideas as good with both versions.

## Quizzes

- **Speed:** making a quiz took 235 seconds when the strong models were overloaded. The best model now gets one minute, then a lightweight one takes over: 38 seconds in the next run. The rules and the independent answer check apply whichever model writes.
- **Second quizzes** must test each idea as often as the first. A lightweight model failed at that count, so code now decides which ideas go in each question. It then succeeded in all nine tries, on three lessons.

## Waiting less

Times from real runs on 30 December 2026, on free models that were often overloaded. They vary a lot from one lesson to the next.

- **Research:** 138 seconds in the first run, then 33 to 79. Wikipedia limits how fast shared cloud addresses may ask, and Lectern kept retrying. It now leaves a service alone for a while after three refusals, and fetches books, videos and pictures together.
- **Overloaded models:** one that refuses twice is skipped for two minutes while another can answer.
- **"Used up for 23 hours":** a model that said this answered 13 minutes later, so Lectern asks again every half hour.
- **Silent requests:** some never answer. Of 189 answers from the lightweight model, 99% came within 39 seconds and none took over 56, so it now gives up after 60 seconds instead of 120. Stronger models get 150 seconds instead of 300, and aren't asked twice.
- **The two reviews** run at the same time.

## Run it yourself

```bash
cd backend
.venv/bin/python -m evals.search test
.venv/bin/python -m tests.stress_scan 150 5000
```

The first downloads public questions from SQuAD 1.1 and XQuAD (CC BY-SA 4.0). They are phrased close to the text they ask about, so real searches are likely to do a little worse.
