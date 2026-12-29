# What was tuned, and how it was measured

Lectern uses free models from Google that can't be retrained: in December 2026, none of the 75 models a free key could see allowed tuning. What can be tuned is everything around them: which evidence they read, what plain code checks, and how photos are read. The fact checker has [its own page](EVALUATION.md).

Settings were chosen on one half of the data and measured on the other half, except where a table says so.

## Finding evidence

**Cutting a long page to an excerpt.** Articles average about 30,000 characters. The model that judges sources reads 1,400 of them, and the writer 3,500. If the answer isn't in the excerpt, the lesson can't use it. 936 questions on 24 unseen SQuAD articles:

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

**Words and meaning together.** The two searches used to be merged by position, so a chance word match counted as much as a real answer. Now their scores are added. How often the right page came first, for 100 questions per pair in English, Spanish and Hindi:

| | Before | Now |
|---|---|---|
| Question and file in the same language | 95% | **99%** |
| Question and file in different languages | 84% | **98%** |

These are from the tuning half, because the free allowance ran out. Every weight from 0.1 to 0.5 gave nearly the same result, so it isn't finely fitted. On 80 unseen English questions the new version got 97.5%.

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

The scores in [EVALUATION.md](EVALUATION.md) are from before this was added.

## Waiting less

The two reviews never see each other's work, so they now run at the same time. The gain hasn't been timed on real lessons yet.

## Run it yourself

```bash
cd backend
.venv/bin/python -m evals.search test
.venv/bin/python -m tests.stress_scan 150 5000
```

The first downloads public questions from SQuAD 1.1 and XQuAD (CC BY-SA 4.0). They are phrased close to the text they ask about, so real searches are likely to do a little worse.
