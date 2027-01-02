"""One good figure of each kind, as a model would write it."""

PLOT = {
    "type": "plot", "title": "Supply, demand and the equilibrium price", "caption": "The price settles where the two lines cross.",
    "try": "Raise the highest price buyers pay and watch the crossing move up and to the right.",
    "x": {"label": "Quantity (thousand loaves)", "min": 0, "max": 10}, "y": {"label": "Price (dollars)"},
    "curves": [{"name": "Demand", "f": "a - 2*x"}, {"name": "Supply", "f": "2 + x"}],
    "sliders": [{"name": "a", "label": "Highest price buyers pay", "min": 8, "max": 20, "value": 14}],
    "points": [{"name": "Equilibrium", "x": "(a-2)/3", "y": "2 + (a-2)/3"}],
}
CHART = {"type": "chart", "kind": "bar", "title": "Plants that survive", "caption": "Most survive in shade.", "labels": ["Sun", "Shade", "Dark"], "series": [{"name": "", "values": [12, 30, 4]}], "unit": "Plants"}
STEPS = {
    "type": "steps", "loop": True, "title": "The water cycle", "caption": "The last step leads back to the first.",
    "items": [
        {"name": "Evaporation", "detail": "Heat from the Sun turns liquid water into vapour, which rises into the air."},
        {"name": "Condensation", "detail": "The vapour cools high in the atmosphere and forms the droplets of a cloud."},
        {"name": "Precipitation", "detail": "Droplets join until they are too heavy to float, and fall as rain or snow."},
        {"name": "Collection", "detail": "Rivers, lakes and the ground gather the water, where it can evaporate again."},
    ],
}
TIMELINE = {
    "type": "timeline", "title": "From crisis to revolution", "caption": "Money troubles came years before the Bastille.",
    "items": [{"when": "1787", "name": "Assembly of Notables", "detail": "The nobles refuse new taxes."}, {"when": "May 1789", "name": "Estates-General", "detail": "It meets for the first time since 1614."}, {"when": "14 July 1789", "name": "Fall of the Bastille", "detail": "Crowds in Paris take the fortress."}],
}
LAYERS = {"type": "layers", "title": "The TCP/IP model", "caption": "Each layer uses the one below it.", "items": [{"name": "Application", "detail": "Programs exchange messages, for example with HTTP."}, {"name": "Transport", "detail": "TCP delivers bytes in order and without loss."}, {"name": "Internet", "detail": "IP carries packets between networks."}, {"name": "Link", "detail": "Frames cross one physical network."}]}
TREE = {"type": "tree", "title": "Kinds of joins", "caption": "Outer joins keep rows without a match.", "root": {"name": "JOIN", "detail": "Combines rows of two tables.", "kids": [{"name": "Inner join", "detail": "Only rows that match.", "kids": []}, {"name": "Outer join", "detail": "Also rows without a match.", "kids": [{"name": "Left join", "detail": "All rows of the left table.", "kids": []}, {"name": "Full join", "detail": "All rows of both tables.", "kids": []}]}]}}
TRACE = {
    "type": "trace", "title": "Binary search for 23", "caption": "Each comparison rules out half of what is left.",
    "frames": [
        {"cells": ["2", "5", "8", "12", "16", "23", "38"], "on": [3], "off": [], "tags": {"0": "low", "3": "mid", "6": "high"}, "note": "12 is smaller than 23, so the left half is ruled out."},
        {"cells": ["2", "5", "8", "12", "16", "23", "38"], "on": [5], "off": [0, 1, 2, 3], "tags": {"4": "low", "5": "mid", "6": "high"}, "note": "The middle element is 23, so the search ends at index 5."},
    ],
}
FLOW = {"type": "flow", "title": "Choosing a join", "caption": "Start with the rows that must not be lost.", "nodes": [{"id": "a", "name": "Keep rows without a match?"}, {"id": "b", "name": "Left join"}, {"id": "c", "name": "Inner join"}], "links": [{"from": "a", "to": "b", "name": "yes"}, {"from": "a", "to": "c", "name": "no"}]}
NODES = {"type": "tree", "title": "A binary search tree", "caption": "Smaller values are on the left.", "root": {"name": "14", "kids": [{"name": "6", "kids": [{"name": "4"}, {"name": "12"}]}, {"name": "19", "kids": [{"name": ""}, {"name": "23", "kids": [{"name": "21"}, {"name": ""}]}]}]}}
ALL = {"nodes": NODES} | {f["type"]: f for f in (PLOT, CHART, STEPS, TIMELINE, LAYERS, TREE, TRACE, FLOW)}
