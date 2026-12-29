from evals.run import score


def test_scoring_counts_only_passages_that_contain_the_error():
    content = "Plants need light. Plants release nitrogen. Water boils at 90 C. Leaves are green."
    edits = [{"kind": "swapped", "altered": "Plants release nitrogen."}, {"kind": "number", "altered": "Water boils at 90 C."}]
    r = score(content, edits, ["Plants release nitrogen. Water", "Leaves are green.", "not in the text"])
    assert [e["caught"] for e in r["edits"]] == [True, True] and r["other_flags"] == 1
    assert [e["caught"] for e in score(content, edits, ["Plants need light."])["edits"]] == [False, False]
