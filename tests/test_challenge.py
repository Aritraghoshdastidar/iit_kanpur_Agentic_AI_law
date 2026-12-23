import json

from vaidh.llm import LLMClient
from vaidh.orchestration import planned
from vaidh.orchestration.engine import Plan
from vaidh.research.workspace import InvestigationState, InvestigationWorkspace, load_questions

OP = "sc-012e230ed552c956"


def _ws(tmp_path):
    q = load_questions()["R01"]
    return InvestigationWorkspace(InvestigationState(tmp_path, q), q)


def _payload(decision="accepted"):
    return {"conclusion": "c", "issues": ["i"], "findings": [], "competing_interpretations": [{"interpretation": "a"},
            {"interpretation": "b"}], "claim_assessments": [{"claim": "offered passage supports it",
            "decision": decision, "reason": "r", "citations": []}], "missing_evidence": ["m"],
            "outstanding_enquiries": ["o"], "stop_reason": "s"}


def test_challenge_with_verified_evidence_reopens(tmp_path):
    ws = _ws(tmp_path)
    quote = ws.court.text(OP)[5252:5408]
    ch = {"challenges": [{"target": "claim 1", "kind": "misread_context", "explanation": "outcome only",
                          "evidence": {"source": "court", "document_id": OP, "version": "clean_v1", "quote": quote}}]}
    revised = _payload("rejected")
    llm = LLMClient(provider="scripted", script=[json.dumps(ch),
                                                 {"tool_calls": [{"name": "save_investigation", "arguments": revised}]}])
    llm.max_calls = 20
    orch = planned.PlannedOrchestrator(llm, planned.ADAPTIVE_CHALLENGE)
    out = orch._challenge(ws, Plan.from_json({"steps": []}, revision=0), {}, {}, _payload())
    names = [json.loads(l)["name"] for l in (tmp_path / "trace.jsonl").open(encoding="utf-8")]
    assert "investigation_reopened" in names
    assert out["claim_assessments"][0]["decision"] == "rejected"


def test_challenge_without_verified_evidence_is_wording_only(tmp_path):
    ws = _ws(tmp_path)
    ch = {"challenges": [{"target": "claim 1", "kind": "contradiction", "explanation": "I think not",
                          "evidence": {"source": "court", "document_id": OP, "quote": "words that are not in it at all"}}]}
    llm = LLMClient(provider="scripted", script=[json.dumps(ch)])
    llm.max_calls = 20
    orch = planned.PlannedOrchestrator(llm, planned.ADAPTIVE_CHALLENGE)
    p = _payload()
    assert orch._challenge(ws, Plan.from_json({"steps": []}, revision=0), {}, {}, p) is p
    recs = [json.loads(l) for l in (tmp_path / "trace.jsonl").open(encoding="utf-8")]
    assert [r["status"] for r in recs if r["name"] == "challenge_raised"] == ["wording_only"]
