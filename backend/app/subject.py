"""Which subject a searched topic belongs to.

"Normalization" is one lesson in databases and another in statistics. The teacher may have typed the
subject with the topic. If not, and the topic really is a different lesson elsewhere, Lectern asks
once, in the search bar, rather than guess.
"""

from __future__ import annotations

import logging
from typing import Any

from . import llm
from .config import settings
from .plan_prompts import DATA_RULE
from .research import keywords
from .scripts import has_han

log = logging.getLogger("lectern.subject")

SYSTEM = f"""You know how schools, colleges and universities everywhere divide knowledge into subjects. {DATA_RULE}"""

ASK = """A teacher typed this into a search bar that makes lessons. Decide which subject it is for.

TYPED: {title}
{who}
1. "subjects": every school or university subject in which these exact words, standing alone, are the title of a standard lesson. Most often
   taught first, at most 4, each in 1 to 3 plain words in the language of the typed words.
   - Before you answer, go through computing, mathematics, the sciences, medicine, engineering, business, law, the humanities, languages
     and the arts in turn. Trees are computer science, mathematics and biology.
   For each give "teaches", what its lesson on this topic is about in at most 8 words, and "same", true if that is the same idea as the
   first subject's, so one lesson would serve both.
   - same is true: Ohm's law in physics and engineering, plate tectonics in geology and geography, recursion in computing and mathematics,
     Hamlet in literature and drama, vaccines in biology and medicine, a grammar tense in language and linguistics, standard
     deviation in statistics and mathematics. Branches of one subject are always the same.
   - same is false: entropy in physics and in information theory, matrices in mathematics and in computer graphics, normalization
     in databases and in statistics, elasticity in economics and in physics, memory in psychology and in computing.
   - Leave out meanings that are rare in teaching, and people, brands or places that only share the word.
2. "settled": the one subject the teacher must mean, only if the typed words hold more than the bare topic and that settles it:
   "normalization in DBMS" (databases), "matrices for economics" (economics), "class 9 physics motion" (physics), "cell division"
   (biology), "binary search tree" (computer science). A bare topic such as "normalization", "matrices", "networks" or "energy"
   never settles it, however common one meaning is. Otherwise "".
3. "example": the typed topic with the first subject added, as a teacher would type it, with the small words the language needs,
   such as "entropy in physics" or "energía en biología".

Return JSON only: {{"subjects": [{{"name": "...", "teaches": "...", "same": false}}], "settled": "", "example": "..."}}"""


def read(title: str, who: str = "") -> dict[str, Any]:
    """{"settled", "subjects", "example"}. Everything is empty if the question couldn't be answered quickly."""
    try:
        data = llm.complete_json(SYSTEM, ASK.format(title=title, who=f"FOR: {who}\n" if who else ""), model=settings.qc_model, temperature=0.0, glance=True, remember=True)
    except llm.LLMError as exc:
        log.warning("couldn't tell the subject of a topic: %s", exc)
        return {"settled": "", "subjects": [], "example": ""}
    # The first is always kept. Another counts only if its lesson would be a different one.
    listed = [s for s in data.get("subjects") or [] if isinstance(s, dict) and str(s.get("name") or "").strip()]
    subjects = list(dict.fromkeys(" ".join(str(s["name"]).split())[:40] for n, s in enumerate(listed) if n == 0 or s.get("same") is False))[:4]
    return {"settled": " ".join(str(data.get("settled") or "").split())[:60], "subjects": subjects, "example": " ".join(str(data.get("example") or "").split())[:100]}


def question(title: str, who: str = "") -> str | None:
    """What to ask the teacher, or None if the subject is clear."""
    # "Bonds" or "normalization" can be several lessons. With a second word, as in "acids and bases", there is hardly ever a doubt.
    if len(keywords(title)) > 1 and not has_han(title):
        return None
    found = read(title, who)
    if found["settled"] or len(found["subjects"]) < 2:
        return None
    *most, last = found["subjects"]
    example = found["example"] if found["example"].casefold() != title.casefold() else f"{title} in {most[0]}"
    return f"Which subject is “{title}” for: {', '.join(most)} or {last}? Add it, for example “{example}”. Or press the button again and Lectern chooses."
