import json

from vaidh.llm import LLMClient
from vaidh.memory.lessons import harvest, render, select


def _trace(path, events):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps({"seq": i, **e}) for i, e in enumerate(events, 1)), encoding="utf-8")
    return str(path)


def test_harvest_select_and_reject_case_specific(tmp_path):
    ev = [{"name": "request_delivered", "request": "S01"},
          {"name": "verification", "problems": ["quote not found verbatim in x:v1", "missing_evidence is empty"]},
          {"name": "verification", "problems": []},
          {"name": "artifact_saved", "unverified_citations": []}]
    paths = [_trace(tmp_path / "r1" / "trace.jsonl", ev), _trace(tmp_path / "r2" / "trace.jsonl", ev)]
    exp = harvest(paths)
    assert exp["QUOTE_NOT_VERBATIM"]["occurrences"] == 2 and exp["QUOTE_NOT_VERBATIM"]["fixed"] == 2
    llm = LLMClient(provider="scripted", script=[json.dumps({"lessons": {
        "QUOTE_NOT_VERBATIM": "Copy every quote character for character from the source version you opened.",
        "MISSING_EVIDENCE_EMPTY": "List the missing payment proof due 11 April from Meera."}})])
    kept, rejected = select(exp, llm)
    assert [l["type"] for l in kept] == ["QUOTE_NOT_VERBATIM"]
    assert any(r.get("lesson_id") == "L-MISSING_EVIDENCE_EMPTY" for r in rejected)
    assert "character for character" in render(kept)
