"""Does Lectern ask which subject a topic is for only when it should? python -m evals.subjects [tuning|unseen]"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import llm, subject

if __name__ == "__main__":
    llm.PURE = "--pure" in sys.argv
    cases = json.loads((Path(__file__).parent / "subjects.json").read_text())[sys.argv[1]]
    right = 0
    todo = [(kind, t) for kind in ("ask", "clear") for t in cases[kind]]

    def one(case: tuple[str, str]) -> tuple[str, str, dict, float]:
        time.sleep(4)  # free accounts get about 15 requests a minute
        for _ in range(4):
            started = time.time()
            found = subject.read(case[1])
            if found["subjects"] or found["settled"]:
                break
            time.sleep(15)
        return (*case, found, time.time() - started)

    with ThreadPoolExecutor(2) as pool:
        for kind, topic, found, took in pool.map(one, todo):
            asked = not found["settled"] and len(found["subjects"]) > 1 and len(subject.keywords(topic)) == 1
            good = asked == (kind == "ask") and bool(found["subjects"] or found["settled"])  # a failed call proves nothing
            right += good
            print(f"{'ok ' if good else 'BAD'} {kind:5} {topic:34} {took:4.1f}s settled={found['settled']!r} {found['subjects']} | {found['example']}")
    print(f"{right} of {len(todo)} right")
