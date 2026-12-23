import json

from vaidh.llm import LLMClient
from vaidh.research.strategies import IssueRetrieve
from vaidh.research.workspace import InvestigationState, InvestigationWorkspace, load_questions


def test_issue_retrieve_reads_per_issue_and_offered_context(tmp_path):
    q = load_questions()["R01"]
    ws = InvestigationWorkspace(InvestigationState(tmp_path, q), q)
    dec = {"issues": [{"issue": "effect of a no-dues certificate", "queries": ["no dues certificate bar claim"]},
                      {"issue": "coercion or economic duress", "queries": ["economic duress full and final"]}]}
    payload = {"conclusion": "c", "issues": ["a", "b"], "findings": [], "competing_interpretations": [],
               "claim_assessments": [], "missing_evidence": [], "outstanding_enquiries": [], "stop_reason": "s"}
    save = {"tool_calls": [{"name": "save_investigation", "arguments": payload}]}
    llm = LLMClient(provider="scripted", script=[json.dumps(dec), save, save])
    llm.max_calls = 20
    IssueRetrieve(llm).run(ws)
    recs = [json.loads(l) for l in (tmp_path / "trace.jsonl").open(encoding="utf-8")]
    issues = next(r for r in recs if r["name"] == "issues")
    assert len(issues["issues"]) == 2
    reads = [r for r in recs if r["name"] == "read_judgment"]
    op = q["offered_passage"]
    assert any(r["input"].get("start") == max(0, op["start"] - 900) for r in reads)   # offered passage in context
    assert 3 <= len(reads) <= 11
    assert llm.usage.model_calls <= 3
