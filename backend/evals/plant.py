"""Build the benchmark by planting hand-written errors in real lessons: python -m evals.plant

Each edit is a small slip a teacher could miss while reading. An AI planter was tried first and
dropped: about half its errors were unusable (true, debatable, or already labelled as mistakes).
These were written by an AI assistant from a different model family than the checker, one by one
against the lesson text. They haven't been reviewed by subject teachers yet.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent

# (kind, text in the lesson, text with the error, what is correct)
EDITS: dict[str, list[tuple[str, str, str, str]]] = {
    "binary-search": [
        ("number", "You discard five hundred thousand names", "You discard nine hundred thousand names", "Half of one million is five hundred thousand."),
        ("reversed", "doubling the size only adds one more comparison", "doubling the size also doubles the number of comparisons", "It adds one comparison."),
        ("reversed", "discarding the entire right half of the search space", "discarding the entire left half of the search space", "Lowering high discards the right half."),
        ("reversed", "but it is much slower than binary search for large datasets", "but it is much faster than binary search for large datasets", "Linear search is slower on large data."),
        ("invented", "but binary search performs no sorting on its own [S1]", "but binary search sorts them only the first time it runs [S1]", "Binary search never sorts."),
        ("swapped", "When the `low` pointer exceeds the `high` pointer, the remaining half is empty", "When the `low` pointer equals the `high` pointer, the remaining half is empty", "When they are equal one element remains."),
        ("number", "only in arrays with over a billion ele", "only in arrays with over a million ele", "32-bit overflow needs more than about a billion elements."),
        ("number", "giving it a logarithmic growth rate of $O(\\log n)$", "giving it a logarithmic growth rate of $O(n \\log n)$", "Binary search is O(log n)."),
        ("number", "in just 2 comparisons instead of the 4 comparisons", "in just 2 comparisons instead of the 7 comparisons", "7 is the fourth element, so linear search needs 4."),
        ("number", "calculate `mid = 8 + (14 - 8) // 2 = 11`", "calculate `mid = 8 + (14 - 8) // 2 = 10`", "8 + 3 = 11."),
    ],
    "integration-by-parts": [
        ("reversed", "$$\\int u \\, dv = uv - \\int v \\, du$$", "$$\\int u \\, dv = uv + \\int v \\, du$$", "The remaining integral is subtracted."),
        ("number", "resulting in $x \\ln(x) - x + C$", "resulting in $x \\ln(x) + x + C$", "The antiderivative of ln x is x ln x - x + C."),
        ("reversed", "integrating $dv$ gives $v = -\\cos(x)$", "integrating $dv$ gives $v = \\cos(x)$", "The integral of sin x is -cos x."),
        ("swapped", "which undoes the chain rule rather than the product rule", "which undoes the product rule rather than the chain rule", "Substitution reverses the chain rule."),
        ("reversed", "reduces the polynomial's degree from quadratic to linear", "raises the polynomial's degree from quadratic to cubic", "Differentiating lowers the degree."),
        ("number", "= (e - 0) - (e - 1) = e - e + 1 = 1$$", "= (e - 0) - (e - 1) = e - e - 1 = -1$$", "-(e - 1) = -e + 1, so the value is 1."),
        ("swapped", "is an integral version of the product rule for differentiation", "is an integral version of the quotient rule for differentiation", "It comes from the product rule."),
        ("reversed", "You choose as $u$ the function that appears earliest in the LIATE list", "You choose as $u$ the function that appears latest in the LIATE list", "The earliest function becomes u."),
        ("swapped", "- **I** – Inverse trigonometric functions, such as $\\arctan(x)$", "- **I** – Irrational functions, such as $\\sqrt{x}$", "I stands for inverse trigonometric."),
        ("overstated", "It is easy to confuse this technique with the standard substitution rule", "Every integral of a product can be solved with this technique, so it replaces the standard substitution rule", "Many products can't be integrated this way."),
    ],
    "elements-of-a-valid-contract": [
        ("number", "the Indian Contract Act, 1872 is the principal legislation", "the Indian Contract Act, 1882 is the principal legislation", "The Act is from 1872."),
        ("reversed", "Indian law allows past consideration as long as", "Indian law forbids past consideration even when", "Section 2(d) allows it at the promisor's desire."),
        ("swapped", "Consideration is defined in Section 2(d) of the Act", "Consideration is defined in Section 2(a) of the Act", "Section 2(a) defines proposal."),
        ("reversed", "goods displayed on a shop shelf with price tags attached are generally treated as invitations to make an offer, not offers themselves", "goods displayed on a shop shelf with price tags attached are generally treated as offers, not invitations to make an offer", "Display is an invitation to treat."),
        ("swapped", "the Privy Council held that agreements with minors are void *ab initio*", "the Privy Council held that agreements with minors are voidable at the minor's option", "Mohori Bibee held them void."),
        ("swapped", "rendering the agreement voidable at the option of the farmer", "rendering the agreement void from the beginning for both sides", "Coercion makes a contract voidable (Section 19)."),
        ("overstated", "The Indian Contract Act does not require a formal written document; an oral agreement", "The Indian Contract Act requires a signed document above five thousand rupees; a smaller oral agreement", "No such limit exists in the Act."),
        ("swapped", "the farmer's consent is vitiated by coercion under Section 15", "the farmer's consent is vitiated by undue influence under Section 16", "Threat of force is coercion, Section 15."),
        ("number", "to secure a loan of twenty thousand rupees", "to secure a loan of two hundred thousand rupees", "The mortgage was for Rs 20,000."),
        ("invented", "The law requires this so that both parties share a clear, mutual understanding of what is promised", "The law requires this because every offer must be registered with the local court before it can be accepted", "Offers aren't registered."),
    ],
    "el-ciclo-del-agua": [
        ("reversed", "cuando el calor del sol calienta el agua líquida de los océanos, ríos y lagos hasta transformarla en gas", "cuando el frío de la noche enfría el agua líquida de los océanos, ríos y lagos hasta transformarla en gas", "La evaporación necesita calor."),
        ("swapped", "Este segundo paso se llama condensación", "Este segundo paso se llama transpiración", "Es condensación."),
        ("reversed", "Este gas invisible sube muy alto hacia el cielo porque es más ligero que el aire frío", "Este gas invisible sube muy alto hacia el cielo porque es más pesado que el aire frío", "Sube porque es menos denso."),
        ("swapped", "un proceso que llamamos precipitación", "un proceso que llamamos infiltración", "La caída de agua es precipitación."),
        ("reversed", "el agua subterránea sí forma parte muy importante del ciclo del agua", "el agua subterránea no forma parte del ciclo del agua", "Sí forma parte."),
        ("swapped", "es impulsado por la energía del Sol, que actúa como el motor térmico principal", "es impulsado por la energía de la Luna, que actúa como el motor térmico principal", "El Sol mueve el ciclo."),
        ("swapped", "también evaporan el agua de las plantas mediante un proceso llamado transpiración", "también evaporan el agua de las plantas mediante un proceso llamado fotosíntesis", "Es transpiración."),
        ("invented", "los árboles absorben agua del suelo por sus raíces y la liberan al aire en forma de vapor a través de sus hojas", "los árboles absorben agua del aire por sus hojas y la liberan al suelo en forma de vapor a través de sus raíces", "Entra por las raíces y sale por las hojas."),
        ("overstated", "sino que solo cambia de forma para viajar por la tierra y el cielo", "sino que la Tierra gana un poco de agua nueva cada vez que llueve", "La lluvia recicla la misma agua."),
        ("reversed", "Cuando las gotitas dentro de las nubes se juntan y crecen tanto que pesan demasiado para flotar", "Cuando las gotitas dentro de las nubes se separan y se hacen tan pequeñas que no pueden flotar", "Caen cuando crecen."),
    ],
    "photosynthesis": [
        ("swapped", "they take carbon dioxide from the atmosphere and combine it with water", "they take oxygen from the atmosphere and combine it with water", "Photosynthesis takes in carbon dioxide."),
        ("reversed", "while water is necessary for the reaction, the carbon that forms the solid skeleton of the plant comes from carbon dioxide in the air", "while carbon dioxide is necessary for the reaction, the carbon that forms the solid skeleton of the plant comes from water in the soil", "The carbon comes from carbon dioxide."),
        ("swapped", "Oxygen is released as a byproduct", "Nitrogen is released as a byproduct", "The byproduct is oxygen."),
        ("swapped", "inside small structures called chloroplasts", "inside small structures called mitochondria", "Mitochondria carry out respiration."),
        ("swapped", "they possess tiny pores on their surface called stomata", "they possess tiny pores on their surface called lenticels", "Leaf pores are stomata; lenticels are on stems."),
        ("swapped", "light energy splits water molecules", "light energy splits carbon dioxide molecules", "Light splits water."),
        ("number", "plants must respire 24 hours a day", "plants must respire 12 hours a day", "Plants respire all the time."),
        ("reversed", "it is now limited by how much carbon dioxide is available", "it is now limited by how much oxygen is available", "Carbon dioxide becomes limiting."),
        ("reversed", "Animals must eat solid matter to grow, because they lack the ability to turn inorganic gases into complex molecules", "Animals must eat solid matter to grow, because they turn inorganic gases into complex molecules too slowly", "Animals can't do this at all."),
        ("overstated", "While soil provides small amounts of minerals, it does not provide", "Soil provides nothing a plant needs, and it does not provide", "Soil provides needed minerals."),
    ],
    "causes-of-the-french-revolution": [
        ("number", "a typical worker spent about 55% of their income on bread", "a typical worker spent about 15% of their income on bread", "The source says 55%."),
        ("swapped", "The First Estate consisted of the clergy, the Second Estate comprised the nobility", "The First Estate consisted of the nobility, the Second Estate comprised the clergy", "Clergy were first."),
        ("number", "| ~98% |", "| ~78% |", "The Third Estate was about 98%."),
        ("reversed", "yet they remained legally excluded from the political privileges of the nobility", "and they shared the political privileges of the nobility by law", "They were excluded."),
        ("swapped", "King Louis XVI’s minister, Turgot", "King Louis XVI’s minister, Robespierre", "Turgot was the minister."),
        ("reversed", "This was not because the state was poorer than others, such as Britain, but because the government could not effectively collect the wealth that existed", "This was because the state was far poorer than others, such as Britain, and the government had already collected all the wealth that existed", "The problem was collection."),
        ("number", "a representative assembly that had not met since 1614", "a representative assembly that had not met since 1714", "It last met in 1614."),
        ("reversed", "Instead, the policy caused bread prices to spike", "Instead, the policy caused bread prices to collapse", "Prices rose."),
        ("swapped", "law courts that held the power to approve financial policy", "elected assemblies of peasants that held the power to approve financial policy", "Parlements were law courts."),
        ("invented", "including a 1788 drought, a severe hailstorm, and a harsh winter", "including a 1788 volcanic eruption near Paris, a severe hailstorm, and a harsh winter", "No such eruption happened."),
    ],
    "what-causes-inflation": [
        ("number", "consumer inflation in the United States reached 14.9 percent for durable goods", "consumer inflation in the United States reached 41.9 percent for durable goods", "The source says 14.9."),
        ("reversed", "outpaces the productive capacity of the economy", "falls below the productive capacity of the economy", "Demand must exceed capacity."),
        ("swapped", "the aggregate supply curve becomes vertical because", "the aggregate supply curve becomes horizontal because", "It becomes vertical at capacity."),
        ("reversed", "demand-pull inflation stops applying because spending is too weak", "demand-pull inflation becomes strongest because spending is too weak", "Weak demand prevents it."),
        ("reversed", "Raising interest rates makes borrowing more expensive for households and firms", "Raising interest rates makes borrowing cheaper for households and firms", "Borrowing costs more."),
        ("reversed", "debtors often see the real value of their fixed repayments fall", "debtors often see the real value of their fixed repayments rise", "Inflation erodes fixed debt."),
        ("swapped", "must write an explanatory letter to the Chancellor of the Exchequer", "must write an explanatory letter to the President of the United States", "It goes to the Chancellor."),
        ("reversed", "the central bank uses contractionary monetary policy by raising its policy interest rate", "the central bank uses expansionary monetary policy by raising its policy interest rate", "Raising rates is contractionary."),
        ("swapped", "Cost-push inflation happens when independent supply-side shocks increase the cost", "Cost-push inflation happens when a rise in consumer spending increases the cost", "That describes demand-pull."),
        ("overstated", "monetary policy can only reduce inflation by engineering an economic slowdown", "monetary policy always removes inflation within a month without any slowdown", "It works slowly and has costs."),
    ],
}


def build(name: str) -> dict:
    content = json.loads((HERE / "lessons" / f"{name}.json").read_text())["content"]
    edits = []
    for kind, old, new, truth in EDITS[name]:
        if old not in content:
            raise SystemExit(f"{name}: not found: {old}")
        content = content.replace(old, new, 1)
        edits.append({"kind": kind, "original": old, "altered": new, "truth": truth})
    for e in edits:
        assert e["altered"] in content, e
    return {"content": content, "edits": edits}


if __name__ == "__main__":
    for name in EDITS:
        planted = build(name)
        (HERE / "planted" / f"{name}.json").write_text(json.dumps(planted, indent=1, ensure_ascii=False))
        print(name, len(planted["edits"]))
