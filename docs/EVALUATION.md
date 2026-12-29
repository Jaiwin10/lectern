# How good is the fact checker?

"AI-checked" means little without a number. We put known errors into real Lectern lessons and count how many the checker finds.

## Result so far

13 lessons, two in each of six subjects plus one in Spanish, with 10 planted errors each: 130 in total. All checks use `gemini-3.1-flash-lite`. The free daily limit stopped the run part-way, so a dash means not measured yet.

| Subject | Lesson | First version | Current version |
|---|---|---|---|
| Coding | Binary search * | 3 of 10 | 10 of 10 |
| Coding | SQL joins | – | – |
| Maths | Integration by parts | 4 of 10 | 10 of 10 |
| Maths | Conditional probability | – | – |
| Biology | Photosynthesis | – | – |
| Biology | Natural selection | – | – |
| History | Causes of the French Revolution | – | 10 of 10 |
| History | Causes of the First World War | 7 of 10 | 10 of 10 |
| Economics | What causes inflation | – | – |
| Economics | Supply and demand | – | – |
| Law | Elements of a valid contract (India) | 3 of 10 | 10 of 10 |
| Law | Negligence in tort law (UK) | – | – |
| Spanish | El ciclo del agua * | 3 of 10 | 9 of 10 |

On the five lessons measured with both, the first version caught **20 of 50** and the current one **49 of 50**.

\* The checker was adjusted after seeing results on these two, so they flatter it. On the three others measured with both, it's **14 of 30 before and 30 of 30 after**. The checker has been frozen since, so every remaining lesson is a fair test.

## What changed

1. **Check every claim.** The first version sampled 10 to 15 claims in one call. Now short passages are checked separately, with the sources that matter to each.
2. **Let the model reason, and tell it how to test a claim:** redo the number, try the opposite, look for a similar name. Before this and step 3, checking every claim caught 14 of 20 on the first two lessons.
3. **Check arithmetic with code.** Sums such as `8 + (14 - 8) // 2 = 10` are calculated, not judged. This raised no false alarms on the five real lessons tried.
4. **Separate "wrong" from "wrongly cited".** An earlier version rewrote true sentences because their citation was wrong, and once replaced a correct fact with a vague one. Now a true sentence keeps its words and only loses the bad citation. Catches on the first four lessons stayed at 39 of 40. On the law lesson, "unsupported" verdicts fell from 12 to 4.

## The cost: more flags

On the first four lessons measured, the current version also marked 24 passages we hadn't changed (4 in binary search, 0 in the Spanish lesson, 12 in contracts, 8 in integration). The two history lessons had 1 and 2. The first version marked none. Reading through them:

- **Some are real mistakes** in the AI-written lessons. The contract lesson credited "intention to create legal relations" to Section 10 of the Indian Contract Act, which doesn't mention it. The binary search lesson said searching for 23 in `[23, 2, 38, 5, 12]` would fail; it happens to succeed.
- **Many are about citations**, where the sentence is true but the source doesn't say it. Lectern shows these as low priority.
- **Some are false alarms**, such as flagging a sentence that describes a common mistake.

No subject expert has sorted them, so we don't give a false-alarm rate.

In normal use the same checker also corrected real errors, such as a claim that the Bank of England gained sole control of interest rates in 1992 (it was 1998).

## Limits

- **Small.** 13 lessons, one run each, with seven still to measure.
- **The planted errors were written by an AI assistant** from a different model family than the checker, not by teachers. Planted slips may be easier to find than natural ones.
- **One model.** Free daily limits stopped the same test on `gemini-3.5-flash-lite`. With the earlier prompts it caught 5 of 10 on one lesson.
- **Finding planted errors isn't proof that a lesson is error-free.** The teacher still decides.

## Run it yourself

```bash
cd backend
.venv/bin/python -m evals.plant
.venv/bin/python -m evals.run my-test every_claim gemini-3.1-flash-lite
```

Lessons, planted errors and raw results are in `backend/evals/`. Source excerpts come from Wikipedia (CC BY-SA), OpenAlex and ERIC, with a link on each.
