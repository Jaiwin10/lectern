# How good is the fact checker?

"AI-checked" means little without a number. We put known errors into real Lectern lessons and count how many the checker finds.

## Result

13 lessons, two in each of six subjects plus one in Spanish, with 10 planted errors each: 130 in total. All checks use the free model `gemini-3.1-flash-lite`, one run each.

**The first version caught 52 of 130 (40%). The current one catches 124 of 130 (95%).**

| Subject | Lesson | First version | Current version | Other passages it marks |
|---|---|---|---|---|
| Coding | Binary search * | 3 of 10 | 10 of 10 | 4 |
| Coding | SQL joins | 5 of 10 | 10 of 10 | 4 |
| Maths | Integration by parts | 4 of 10 | 10 of 10 | 8 |
| Maths | Conditional probability | 4 of 10 | 10 of 10 | 4 |
| Biology | Photosynthesis | 6 of 10 | 9 of 10 | 0 |
| Biology | Natural selection | 3 of 10 | 9 of 10 | 4 |
| History | Causes of the French Revolution | 4 of 10 | 10 of 10 | 1 |
| History | Causes of the First World War | 7 of 10 | 10 of 10 | 2 |
| Economics | What causes inflation | 3 of 10 | 9 of 10 | 6 |
| Economics | Supply and demand | 3 of 10 | 8 of 10 | 4 |
| Law | Elements of a valid contract (India) | 3 of 10 | 10 of 10 | 12 |
| Law | Negligence in tort law (UK) | 4 of 10 | 10 of 10 | 3 |
| Spanish | El ciclo del agua * | 3 of 10 | 9 of 10 | 0 |

\* The checker was adjusted after seeing results on these two, so they flatter it. On the other eleven it's **46 of 110 before and 105 of 110 after**. It has been frozen since those two.

| Kind of error | First version | Current version |
|---|---|---|
| The meaning reversed | 16 of 47 | 43 of 47 |
| Two things swapped | 23 of 47 | 46 of 47 |
| A changed number or date | 4 of 19 | 18 of 19 |
| Overstated | 6 of 11 | 11 of 11 |
| Something invented | 3 of 6 | 6 of 6 |

**What it still misses.** All 6 misses are sentences that look ordinary: "producing coffee is now more expensive" shifting supply to the right, debtors gaining from a rise in the real value of their debt, or plants respiring "12 hours a day". Two of them are in one economics lesson.

## What changed

1. **Check every claim.** The first version sampled 10 to 15 claims in one call. Now short passages are checked separately, with the sources that matter to each.
2. **Let the model reason, and tell it how to test a claim:** redo the number, try the opposite, look for a similar name. Before this and step 3, checking every claim caught 14 of 20 on the first two lessons.
3. **Check arithmetic with code.** Sums such as `8 + (14 - 8) // 2 = 10` are calculated, not judged. This raised no false alarms on the five real lessons tried.
4. **Separate "wrong" from "wrongly cited".** An earlier version rewrote true sentences because their citation was wrong, and once replaced a correct fact with a vague one. Now a true sentence keeps its words and only loses the bad citation. Catches on the first four lessons stayed at 39 of 40. On the law lesson, "unsupported" verdicts fell from 12 to 4.

## The cost: more flags

The current version also marked 52 passages we hadn't changed, 4 per lesson on average. The first version marked none. An AI assistant from a different model family than the checker sorted all 52 against the lessons' sources:

| What the mark was | Passages |
|---|---|
| A real mistake in the AI-written lesson | 6 |
| Wrong only because of an error planted just before it | 1 |
| True, but the cited source doesn't say it | 25 |
| Arguable | 4 |
| **False alarm** | **16, about 1.2 per lesson** |

- **Real mistakes** include a teacher's note saying that false positives cover "99% of the healthy population", and a Section 10 requirement that the Indian Contract Act doesn't contain.
- **Citation problems** are shown to the teacher as low priority. The sentence stays and only the wrong citation is removed.

No subject expert has reviewed the sorting. Every passage is in `backend/evals/flags.json` with the reason, so anyone can disagree.

In normal use the same checker also corrected real errors, such as a claim that the Bank of England gained sole control of interest rates in 1992 (it was 1998).

## Limits

- **Small.** 13 lessons, one run each.
- **The planted errors were written by an AI assistant** from a different model family than the checker, not by teachers. Planted slips may be easier to find than natural ones.
- **One model.** Free daily limits stopped the same test on `gemini-3.5-flash-lite`. With the earlier prompts it caught 5 of 10 on one lesson. On `gemma-4-31b-it`, only the first version of the checker could be tested, on five lessons, because the model was nearly always overloaded: it caught 36 of 50.
- **Sum checking has improved since.** These scores are from before code could read sums inside formulas (see [TUNING.md](TUNING.md)).
- **Finding planted errors isn't proof that a lesson is error-free.** The teacher still decides.

## Run it yourself

```bash
cd backend
.venv/bin/python -m evals.plant
.venv/bin/python -m evals.run my-test every_claim gemini-3.1-flash-lite
```

Lessons, planted errors and raw results are in `backend/evals/`. Source excerpts come from Wikipedia (CC BY-SA), OpenAlex and ERIC, with a link on each.
