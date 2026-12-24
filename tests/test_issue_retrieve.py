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


def test_find_in_judgment_ranks_passages_inside_one_judgment():
    from vaidh.library.court import CourtLibrary
    from vaidh.research.workspace import find_in_judgment
    c = CourtLibrary()
    from vaidh.story.workspace import library
    r = find_in_judgment(c, library()[1], "sc-efbf193a24e75f12", "no claim certificate given under coercion and duress", k=3)
    text = c.text("sc-efbf193a24e75f12")
    assert 1 <= len(r["places"]) <= 3
    assert all(0 <= p["start"] < p["end"] <= len(text) for p in r["places"])
    assert "coercion" in " ".join(text[p["start"]:p["end"]].lower() for p in r["places"])
    starts = sorted((p["start"], p["end"]) for p in r["places"])
    assert all(a[1] <= b[0] for a, b in zip(starts, starts[1:]))          # no overlapping places


def test_case_scan_searches_inside_each_case_within_budget(tmp_path):
    from vaidh.research.strategies import CaseScan
    q = load_questions()["R01"]
    ws = InvestigationWorkspace(InvestigationState(tmp_path, q), q)
    dec = {"issues": [{"issue": "effect of a no-dues certificate", "queries": ["no dues certificate bar claim"]},
                      {"issue": "coercion or economic duress", "queries": ["economic duress full and final"]}]}
    payload = {"conclusion": "c", "issues": ["a"], "findings": [], "competing_interpretations": [],
               "claim_assessments": [], "missing_evidence": [], "outstanding_enquiries": [], "stop_reason": "s"}
    save = {"tool_calls": [{"name": "save_investigation", "arguments": payload}]}
    llm = LLMClient(provider="scripted", script=[json.dumps(dec), '{"passages": []}', '{"passages": []}', save, save])
    llm.max_calls = 20
    CaseScan(llm).run(ws)
    recs = [json.loads(l) for l in (tmp_path / "trace.jsonl").open(encoding="utf-8")]
    finds = [r for r in recs if r["name"] == "find_in_judgment"]
    assert len(finds) >= 4 and all(r["status"] == "ok" for r in finds)
    assert ws.tool_calls <= ws.max_tool_calls
    op = q["offered_passage"]
    assert any(r["name"] == "read_judgment" and r["input"].get("start") == max(0, op["start"] - 900) for r in recs)


def test_quote_first_reranks_and_grounds_omitted_verified_quotes(tmp_path):
    from vaidh.research.strategies import QuoteFirst
    q = load_questions()["R01"]
    ws = InvestigationWorkspace(InvestigationState(tmp_path, q), q)
    lead = "sc-efbf193a24e75f12"
    real = ws.court.text(lead)[3000:3200]
    dec = {"issues": [{"issue": "effect of a no-dues certificate", "queries": ["no dues certificate bar claim"]}]}
    rerank = {"read": ["P1", "P3", "P99"]}                       # P99 does not exist: ignored
    ext = {"passages": [{"source": "court", "document_id": lead, "quote": real, "role": "reasoning",
                         "bears": "qualifies"},
                        {"source": "court", "document_id": lead, "quote": "an invented sentence that is not there",
                         "role": "reasoning", "bears": "supports"}]}
    payload = {"conclusion": "c", "issues": ["a"], "findings": [], "competing_interpretations": [],
               "claim_assessments": [], "missing_evidence": [], "outstanding_enquiries": [], "stop_reason": "s"}
    save = {"tool_calls": [{"name": "save_investigation", "arguments": payload}]}
    llm = LLMClient(provider="scripted", script=[json.dumps(dec), json.dumps(rerank), json.dumps(ext), save, save])
    llm.max_calls = 20
    QuoteFirst(llm).run(ws)
    recs = [json.loads(l) for l in (tmp_path / "trace.jsonl").open(encoding="utf-8")]
    rr = next(r for r in recs if r["name"] == "rerank")
    assert rr["chosen"] == ["P1", "P3"]
    ev = next(r for r in recs if r["name"] == "issue_evidence")
    assert ev["kept"] == 1 and ev["dropped"] == 1
    saved = ws.saved["payload"]
    assert any(real.strip()[:60] in c["quote"] for f in saved["findings"] for c in f["citations"])
    assert ws.tool_calls <= ws.max_tool_calls
