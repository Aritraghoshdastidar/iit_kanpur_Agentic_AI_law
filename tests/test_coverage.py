from vaidh.orchestration.planned import coverage_problems

ITEMS = [
    {"kind": "deadline", "who": "Arjun", "what": "research note", "source": "m:[M07]",
     "anchors": ["11 April", "research note"]},
    {"kind": "decision", "who": "Nisha", "what": "demand letter held", "source": "m:[M11]",
     "anchors": ["letter", "hold"]},
]


def test_all_items_covered_including_date_variants():
    payload = {"content": "1. Hold the demand letter for review.", "next_steps": ["Research note due April 11"]}
    assert coverage_problems(payload, ITEMS) == []
    payload = {"content": "Hold letter", "next_steps": ["research note by 2026-04-11"]}
    assert coverage_problems(payload, ITEMS) == []


def test_missing_items_reported():
    probs = coverage_problems({"content": "Research note soon.", "next_steps": []}, ITEMS)
    assert len(probs) == 2 and "M07" in probs[0] and "M11" in probs[1]


def test_pattern_item():
    item = [{"kind": "open_item", "source": "records read", "must_state": "x",
             "pattern": r"hearing.{0,80}(not (yet )?(known|fixed)|unknown)|(no|not).{0,30}hearing date"}]
    assert coverage_problems({"content": "The hearing date is not yet fixed."}, item) == []
    assert coverage_problems({"content": "Hearing on 5 May."}, item)
