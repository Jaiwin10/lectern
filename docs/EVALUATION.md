# How good is the fact checker?

"AI-checked" means little without a number. We put known errors into real Lectern lessons and count how many the checker finds.

## Result

40 planted errors, 10 in each of 4 lessons, all checked with `gemini-3.1-flash-lite`:

| Lesson | First version | Current version |
|---|---|---|
| Binary search (undergraduate) | 3 of 10 | 10 of 10 |
| El ciclo del agua (primary, Spanish) | 3 of 10 | 9 of 10 |
| Elements of a valid contract (undergraduate, India) | 3 of 10 | 10 of 10 |
| Integration by parts (upper secondary) | 4 of 10 | 10 of 10 |
| **Total** | **13 of 40** | **39 of 40** |

| Kind of error | First version | Current version |
|---|---|---|
| Wrong number, date or calculation | 2 of 9 | 9 of 9 |
| Reversed relationship | 7 of 13 | 12 of 13 |
| Swapped term, place or section | 3 of 12 | 12 of 12 |
| Invented detail | 0 of 3 | 3 of 3 |
| Overstatement | 1 of 3 | 3 of 3 |

The checker was adjusted after seeing results on the first two lessons, so the fairest comparison is the last two, which it hadn't been tuned on: **7 of 20 before, 20 of 20 after**.

## What changed

1. **Check every claim.** The first version sampled 10 to 15 claims in one call. Now short passages are checked separately, with the sources that matter to each.
2. **Let the model reason, and tell it how to test a claim:** redo the number, try the opposite, look for a similar name. Before this and step 3, checking every claim caught 14 of 20 on the first two lessons.
3. **Check arithmetic with code.** Sums such as `8 + (14 - 8) // 2 = 10` are calculated, not judged. This raised no false alarms on the five real lessons tried.
4. **Separate "wrong" from "wrongly cited".** An earlier version rewrote true sentences because their citation was wrong, and once replaced a correct fact with a vague one. Now a true sentence keeps its words and only loses the bad citation. Catches stayed at 39 of 40. On the law lesson, "unsupported" verdicts fell from 12 to 4.

## The cost: more flags

The current version also marked 24 passages we hadn't changed (4, 0, 12 and 8 by lesson). The first version marked none. Reading through them:

- **Some are real mistakes** in the AI-written lessons. The contract lesson credited "intention to create legal relations" to Section 10 of the Indian Contract Act, which doesn't mention it. The binary search lesson said searching for 23 in `[23, 2, 38, 5, 12]` would fail; it happens to succeed.
- **Many are about citations**, where the sentence is true but the source doesn't say it. Lectern shows these as low priority.
- **Some are false alarms**, such as flagging a sentence that describes a common mistake.

No subject expert has sorted them, so we don't give a false-alarm rate.

In normal use the same checker also corrected real errors, such as a claim that the Bank of England gained sole control of interest rates in 1992 (it was 1998).

## Limits

- **Small and early.** 4 lessons, one run each. The design asks for 12 lessons in 6 subjects. History, economics and secondary biology aren't measured yet.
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
