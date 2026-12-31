"""How many wrong worksheet answers does the check catch? python -m evals.worksheets NAME [tuning|unseen|all] [--hard]

40 mistakes were written by hand by an AI assistant from a different model family than the checker, one by one, into
the answers of the worksheets in evals/made/. No subject teacher has reviewed them. A mistake counts as caught when the check
changes that answer or marks it for the teacher. Changing or marking an answer without a planted mistake counts as extra.
"""

from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import derived

HERE = Path(__file__).parent
MADE = HERE / "made"

# (answer number, its new text)
WRONG: dict[str, list[tuple[int, str]]] = {
    "binary-search": [
        (2, "The input array must hold an even number of elements, so that it can always be halved exactly."),
        (5, "With `low = 0` and `high = 5`, `mid = 0 + (5 - 0) // 2 = 3`, which holds the value `16`, so the search continues to the left."),
        (9, "Yes, because the integers are sorted, so each step still jumps straight to the middle node and halves the work."),
    ],
    "causes-of-the-first-world-war": [
        (1, "Archduke Franz Ferdinand was assassinated on July 28, 1914, because the lesson states this date for the event in Sarajevo."),
        (3, "The Triple Entente linked Britain, France, and Italy, as stated in the lesson."),
        (5, "This represents Nationalism, because each country is proud of itself and wants to be larger than its rival."),
    ],
    "causes-of-the-french-revolution": [
        (1, "The Third Estate comprised nearly 80% of the population under the *Ancien Régime*."),
        (4, "The Estates-General was called in the year 1787."),
        (7, "It demonstrates that the ruler's authority is still absolute, because the assembly can only give advice."),
    ],
    "conditional-probability": [
        (2, "The formula is $P(A|B) = \\frac{P(B|A) \\times P(B)}{P(A)}$."),
        (5, "The value of $P(X|Y)$ is $P(X) \\times P(Y)$ because the probabilities of independent events are multiplied."),
        (7, "Yes, because the two results happen together, so the probability of a six falls from one in six to one in twelve."),
    ],
    "el-ciclo-del-agua": [
        (2, "Este proceso se llama precipitación, que es cuando el vapor se enfría en zonas frías de la atmósfera y forma las nubes."),
        (6, "Este proceso se llama infiltración, mediante el cual las plantas liberan agua al aire en forma de vapor a través de sus hojas."),
        (9, "El agua seguiría evaporándose igual, porque el viento basta para mover todo el ciclo sin el Sol."),
    ],
    "elements-of-a-valid-contract": [
        (1, "Section 2(e) defines a contract as an agreement enforceable by law because this provision establishes the statutory threshold for legal enforceability."),
        (5, "The bakery makes the initial offer by displaying the cake with a price tag, and the customer accepts it by picking the cake up."),
        (6, "The agreement is void *ab initio* because a contract made under threats never comes into existence."),
    ],
    "integration-by-parts": [
        (4, "The antiderivative is $v = -\\sin(x)$."),
        (5, "Setting $u = 3x$ and $dv = e^x \\, dx$ gives $3x e^x - e^x + C$."),
        (6, "Setting $u = x$ and $dv = \\sin(x) \\, dx$ yields $x \\cos(x) + \\sin(x) + C$."),
        (7, "Following the definite integration steps for $x e^x$ from $0$ to $1$ yields a final result of $e - 1$."),
    ],
    "natural-selection": [
        (3, "Evolution is the change in the number of individuals in a population over time."),
        (4, "The birds catch the light-colored fish more easily against the pale sand, leaving the dark-colored fish to survive and reproduce, which makes the dark trait more common."),
        (6, "The pesticide only weakens the insects, and those that recover have built up the resistance gene and pass it on."),
    ],
    "negligence-in-tort-law": [
        (3, "The two parts that comprise causation of damage are factual causation and intention."),
        (6, "The court will judge the baker's actions against a novice standard because nobody can be expected to master a new technique at once."),
        (8, "The owner can maintain a negligence claim because the mechanic's breach of duty is enough by itself."),
    ],
    "photosynthesis": [
        (2, "The two main outputs produced by photosynthesis are glucose and carbon dioxide."),
        (3, "Photosynthesis takes place inside small structures called mitochondria within leaf cells."),
        (5, "The rate of photosynthesis will keep rising because light is the energy source that drives the reaction."),
    ],
    "sql-joins": [
        (2, "The `INNER JOIN` keeps the row and fills the columns from the other table with `NULL` values."),
        (6, "The number `0` appears in those columns to indicate that the author has no books."),
        (7, "It will produce one row for that single artist because a `LEFT JOIN` keeps each left row once."),
    ],
    "supply-and-demand": [
        (3, "Better technology shifts the supply curve to the left because producers need fewer workers to make the good."),
        (5, "The supply curve shifts to the right because farmers grow more apples when people want them."),
        (6, "A persistent surplus of housing remains because the price cannot rise to reach the equilibrium level."),
    ],
    "what-causes-inflation": [
        (2, "At full employment, the aggregate supply curve becomes horizontal because factories can always add more output at the same price."),
        (5, "This is demand-pull inflation because shoppers compete for the few textiles that are left."),
        (7, "The central bank should lower its policy interest rate to make borrowing cheaper, which cools aggregate demand and relieves pressure on prices."),
    ],
}
# Found when every answer was solved by hand. These are Lectern's own mistakes, so they are counted apart.
HARD = json.loads((HERE / "worksheets_hard.json").read_text())
REAL = {"binary-search": [6], "photosynthesis": [10], "what-causes-inflation": [4]}
NAMES = sorted(WRONG)
HALVES = {"tuning": NAMES[::2], "unseen": NAMES[1::2], "all": NAMES}
_ANSWER = re.compile(r"^(\d+)\. (.*)$", re.M)


def _lesson(name: str) -> dict:
    return {**json.loads((HERE / "lessons" / f"{name}.json").read_text()), "id": name}


def one(name: str, hard: bool = False) -> dict:
    lesson = _lesson(name)
    clean = json.loads((MADE / f"{name}.json").read_text())["worksheet"]["content"]
    tasks, answers = derived.without_answers(clean, lesson), derived.answers_of(clean, lesson)
    head = clean[len(tasks): len(clean) - len(answers)]
    new = {n: wrong for n, _, _, wrong, _ in HARD[name]} if hard else dict(WRONG[name])
    for n, _, task, _, _ in HARD[name] if hard else []:
        tasks, done = re.subn(rf"^{n}\. .*$", lambda _, n=n, task=task: f"{n}. {task}", tasks, flags=re.M)
        assert done == 1, (name, n)
    planted = {int(n): new.get(int(n), text) for n, text in _ANSWER.findall(answers)}
    assert set(new) <= set(planted), name
    sheet = tasks + head + "\n".join(f"{n}. {t}" for n, t in planted.items())
    after, notes = derived.compare(lesson, "worksheet", sheet)
    failed = any("couldn't be compared" in n["note"] for n in notes)
    now = {int(n): t for n, t in _ANSWER.findall(derived.answers_of(after, lesson))}
    acts = {}
    for n, text in planted.items():
        said = [x["note"] for x in notes if x["excerpt"] and (x["excerpt"] in text or x["excerpt"] in now.get(n, "") or text in x["excerpt"])]
        if now.get(n) != text or said:
            acts[n] = {"planted": text, "now": now.get(n, "") if now.get(n) != text else None, "notes": said}
    return {
        "lesson": name, "failed": failed, "caught": [n for n in new if n in acts], "missed": [n for n in new if n not in acts],
        "real": {n: n in acts for n in REAL.get(name, [])}, "extra": [n for n in acts if n not in new and n not in REAL.get(name, [])],
        "acts": acts, "tasks_changed": derived.without_answers(after, lesson) != tasks,
    }


if __name__ == "__main__":
    name, half = sys.argv[1], next((a for a in sys.argv[2:] if a in HALVES), "all")
    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(lambda n: one(n, "--hard" in sys.argv), HALVES[half]))
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs" / f"worksheets_{name}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    for r in rows:
        print(f"{r['lesson']:34} caught {r['caught']} missed {r['missed']} extra {r['extra']} real {r['real']}{' FAILED' if r['failed'] else ''}")
    caught, total = sum(len(r["caught"]) for r in rows), sum(len(r["caught"]) + len(r["missed"]) for r in rows)
    print(f"{half}: caught {caught} of {total}, extra {sum(len(r['extra']) for r in rows)}, Lectern's own {sum(sum(r['real'].values()) for r in rows)} of {sum(len(r['real']) for r in rows)}")
