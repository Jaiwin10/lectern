"""Lessons in the writer's own structure, for PDF tests."""

import time

from app.pipeline import content_hash

BIOLOGY = '''# Photosynthesis
**Learning objective:** Explain how plants make glucose from water, carbon dioxide and light.
**Time:** 45 minutes · **Format:** self-paced or instructor-led
**Before you start:** You should know that living things are made of cells.

## Why this matters (3 min)
A young willow planted in a pot can gain more than 70 kilograms in five years, while the soil in the pot loses less than 100 grams [S1]. Jan van Helmont measured this in the 1600s and concluded that the tree was made of water. He was half right.

The missing half is in the air. This lesson follows the atoms from the air and the soil into a sugar you can taste.

> **Instructor note:** Ask the class where the tree's mass came from before you show the numbers. Write the guesses on the board and return to them at the end.

## What goes in and what comes out (8 min)
Photosynthesis turns two simple materials into a sugar. Water enters through the roots. Carbon dioxide enters through small pores in the leaf called **stomata** [S1].

The overall change is:

6CO₂ + 6H₂O → C₆H₁₂O₆ + 6O₂

| Material | Where it comes from | What happens to it |
|---|---|---|
| Water | Soil, through the roots | Split using light energy |
| Carbon dioxide | Air, through the stomata | Built into glucose |
| Light | The sun | Supplies the energy |
| Oxygen | Released from the water | Leaves through the stomata |

### A common mistake
Many people think the oxygen comes from the carbon dioxide. It doesn't. When scientists supplied water made with a heavier form of oxygen, the heavier atoms turned up in the oxygen gas [S2]. The oxygen comes from the water.

## Catching the light (12 min)
Leaves look green because **chlorophyll** absorbs mostly red and blue light and reflects much of the green [S2]. Chlorophyll sits inside *chloroplasts*, in stacks of flat membranes.

Two stages follow each other:

1. **The light reactions.** Light energy splits water. This releases oxygen and stores energy in two carrier molecules, ATP and NADPH.
2. **The Calvin cycle.** The plant spends that stored energy to join carbon dioxide into sugar. This stage doesn't need light directly, but it stops soon after the light does.

The first stage happens in the membranes. The second happens in the fluid around them, the stroma [B1].

- More light speeds up the first stage, up to a limit.
- More carbon dioxide speeds up the second stage, up to a limit.
- Very high temperatures slow both, because the enzymes lose their shape.

## In practice (5 min)
A grower heats a greenhouse to 25 °C on a dull winter day, but the lettuces grow no faster. Light is the limiting factor: warming the plant can't help while the first stage is short of energy. The grower adds lamps for four hours each evening, and growth picks up.

## Activity: follow the atoms (10 min)
You need 6 black, 12 white and 18 red counters.

1. Build six molecules of carbon dioxide and six of water.
2. Split the water first. Move the oxygen from it to one side.
3. Use what is left, with the carbon dioxide, to build one glucose molecule.
4. Count the red counters you set aside. How many molecules of oxygen gas do they make?

You are right if you have 12 red counters set aside from the water, which makes six molecules of O₂.

## Knowledge check (5 min)
1. Where does most of a plant's dry mass come from?
   a) Soil
   b) Water and carbon dioxide
   c) Sunlight
   d) Fertiliser
2. Which material supplies the oxygen that a plant releases?
   a) Carbon dioxide
   b) Glucose
   c) Water
   d) Chlorophyll
3. A plant is moved into the dark. Which stage stops first, and why?
4. Explain why a warm greenhouse may not help on a dull day.

### Answer key
1. **b.** Carbon and oxygen from carbon dioxide, and hydrogen from water, make up nearly all of it.
2. **c.** Light energy splits water and releases its oxygen.
3. The light reactions, because they need light directly. The Calvin cycle stops soon after, when ATP and NADPH run out.
4. Light is the limiting factor, so extra warmth can't speed up the light reactions.

## Recap (2 min)
- Plants build glucose from water and carbon dioxide.
- Light energy splits water, and that is where the oxygen comes from.
- The stored energy then builds sugar in the Calvin cycle.

## Watch next (optional, not counted in the 45 minutes)
- [Photosynthesis, explained](https://www.youtube.com/watch?v=abc123) by Science Desk: a clear animation of both stages [V1]
'''

CODE = '''# HTTP requests & responses: what <form> really sends
**Learning objective:** Explain GET and POST and tell 2xx, 4xx and 5xx apart.

## The request (20 min)
A browser sends a *request*; the server sends a **response** [S1]. `GET /users?id=7` only reads.

```http
POST /login HTTP/1.1
Host: example.com
Content-Type: application/x-www-form-urlencoded

user=ana&password=a-very-long-password-that-goes-on-and-on-and-on-and-on-until-it-needs-to-wrap-somewhere&remember=true
```

```python
def handler(request):
    if request.method == "POST":
        return {"status": 201}   # created
    return {"status": 200}
```

## Knowledge check (25 min)
1. What does `404` mean?
- a) Found
- b) Not found
2. "Is POST private?" Answer in one sentence.

**Answer key**

1. b
2. No. Its body can be read unless HTTPS is used.
'''


def report(content, issues=(), claims=()):
    return {"summary": "", "score": 90, "issues": list(issues), "claims": list(claims), "checks": [], "source_review": [], "gaps": [], "coverage": [], "rubric": [], "strengths": [], "content_hash": content_hash(content), "ran_at": 1798540000.0, "model": "m"}


def lesson(content=BIOLOGY, title="Photosynthesis", objective="Explain how plants make glucose from water, carbon dioxide and light.", **kw):
    claims = [{"claim": f"c{i}", "verdict": v, "sources": [], "note": ""} for i, v in enumerate(["supported"] * 9 + ["well_established"] * 2 + ["misleading"])]
    return {
        "id": "x", "title": title, "objective": objective, "audience": "Grade 9", "content": content,
        "research": {
            "web": [
                {"id": "S1", "kind": "web", "title": "Photosynthesis", "url": "https://en.wikipedia.org/wiki/Photosynthesis", "domain": "en.wikipedia.org", "tier": "good", "tier_label": "Established reference", "content": "x"},
                {"id": "S2", "kind": "web", "title": "Oxygen evolution", "url": "https://en.wikipedia.org/wiki/Oxygen_evolution", "domain": "en.wikipedia.org", "tier": "good", "tier_label": "Established reference", "content": "x"},
                {"id": "S3", "kind": "web", "title": "Never cited", "url": "https://example.com", "domain": "example.com", "tier": "fair", "tier_label": "Tutorial", "content": "x"},
            ],
            "books": [{"id": "B1", "kind": "book", "title": "Biology 2e", "authors": ["Mary Ann Clark", "Matthew Douglas"], "year": "2018", "publisher": "OpenStax", "url": "https://openstax.org/details/books/biology-2e"}],
            "videos": [{"id": "V1", "kind": "video", "title": "Photosynthesis, explained", "channel": "Science Desk", "url": "https://www.youtube.com/watch?v=abc123"}],
            "queries": [], "notes": [], "providers": {}, "collected_at": time.time(),
        },
        "qc_facts": report(content, claims=claims), "qc_teaching": report(content), "qc_class": None, **kw,
    }
