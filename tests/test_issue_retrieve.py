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


def test_authority_trace_follows_citations_and_reads_reasoning(tmp_path):
    from vaidh.research.strategies import AuthorityTrace
    q = load_questions()["R01"]
    ws = InvestigationWorkspace(InvestigationState(tmp_path, q), q)
    dec = {"issues": [{"issue": "effect of a no-dues certificate", "queries": ["no dues certificate bar claim",
                                                                             "final bill accepted later claim"]},
                      {"issue": "coercion or economic duress", "queries": ["economic duress full and final"]}]}
    payload = {"conclusion": "c", "issues": ["a", "b"], "findings": [], "competing_interpretations": [],
               "claim_assessments": [], "missing_evidence": [], "outstanding_enquiries": [], "stop_reason": "s"}
    save = {"tool_calls": [{"name": "save_investigation", "arguments": payload}]}
    llm = LLMClient(provider="scripted", script=[json.dumps(dec), save, save])
    llm.max_calls = 20
    AuthorityTrace(llm).run(ws)
    recs = [json.loads(l) for l in (tmp_path / "trace.jsonl").open(encoding="utf-8")]
    followed = next(r for r in recs if r["name"] == "authorities_followed")["items"]
    assert followed and all(f["from"] == "sc-efbf193a24e75f12" for f in followed)   # lead's own citations
    pool = next(r for r in recs if r["name"] == "candidate_pool")["pool"]
    assert {f["document_id"] for f in followed} <= set(pool)
    reads = [r for r in recs if r["name"] == "read_judgment"]
    op = q["offered_passage"]
    assert any(r["input"].get("start") == max(0, op["start"] - 900) for r in reads)
    assert ws.tool_calls <= ws.max_tool_calls
    assert llm.usage.model_calls <= 3


def test_authority_extract_keeps_only_verified_quotes(tmp_path):
    from vaidh.research.strategies import AuthorityExtract
    q = load_questions()["R01"]
    ws = InvestigationWorkspace(InvestigationState(tmp_path, q), q)
    lead = "sc-efbf193a24e75f12"
    real = ws.court.text(lead)[3000:3200]
    dec = {"issues": [{"issue": "effect of a no-dues certificate", "queries": ["no dues certificate bar claim"]}]}
    ext = {"passages": [{"document_id": lead, "quote": real, "role": "fact", "bears": "qualifies"},
                        {"document_id": lead, "quote": "this sentence is invented and not in the judgment text",
                         "role": "reasoning", "bears": "supports"}]}
    payload = {"conclusion": "c", "issues": ["a"], "findings": [], "competing_interpretations": [],
               "claim_assessments": [], "missing_evidence": [], "outstanding_enquiries": [], "stop_reason": "s"}
    save = {"tool_calls": [{"name": "save_investigation", "arguments": payload}]}
    llm = LLMClient(provider="scripted", script=[json.dumps(dec), json.dumps(ext), save, save])
    llm.max_calls = 20
    AuthorityExtract(llm).run(ws)
    recs = [json.loads(l) for l in (tmp_path / "trace.jsonl").open(encoding="utf-8")]
    ev = next(r for r in recs if r["name"] == "issue_evidence")
    assert ev["kept"] == 1 and ev["dropped"] == 1
