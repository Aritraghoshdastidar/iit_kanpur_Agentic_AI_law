import pytest

from vaidh.optimize.optimizer import QuotaHit, _checked, quota_hit


def test_quota_rejections_make_an_evaluation_invalid_instead_of_a_decision():
    # opt5 (24 Dec): the daily free-tier quota ran out mid-run; candidate c1 scored 54 vs 71 on empty runs
    ok = [{"case_id": "C01", "result": {"outcome": "success", "usage": {"model_calls": 5, "rate_limit_rejections": 0}}},
          # opt6: a per-minute 429 that was waited out and retried - the case completed, so it stays valid
          {"case_id": "C07", "result": {"outcome": "abstained", "usage": {"model_calls": 4, "rate_limit_rejections": 2}}}]
    bad = ok + [{"case_id": "C09", "result": {"outcome": "failed",
                                              "usage": {"model_calls": 0, "rate_limit_rejections": 4}}}]
    assert quota_hit(ok) == [] and quota_hit(bad) == ["C09"]
    assert _checked(ok, "x") == ok
    with pytest.raises(QuotaHit, match="C09"):
        _checked(bad, "candidate")


def test_rubric_evaluator_fails_run_on_any_failed_item_and_hides_agent_summary():
    import json as _j
    from vaidh import config
    from vaidh.eval.evaluators import llm_rubric
    from vaidh.llm import LLMClient
    case = next(c for c in _j.loads((config.DATA / "common/cases.json").read_text(encoding="utf-8")) if c["id"] == "C01")
    rec = {"case_id": "C01", "result": {"outcome": "success", "facts": {"hearing": "x"}, "evidence_ids": [],
                                        "summary": "SECRET-SUMMARY-TEXT", "state": {}, "trace": []}}
    fail = {"items": {"R1": {"verdict": "pass", "reason": "ok"}, "R2": {"verdict": "fail", "reason": "old order"}}}
    llm = LLMClient(provider="scripted", script=[_j.dumps(fail)])
    out = llm_rubric(llm, rec, case)
    assert out["verdict"] == "fail" and out["reasons"] == ["R2: old order"]
    llm2 = LLMClient(provider="scripted", script=[_j.dumps({"items": {"R1": {"verdict": "pass", "reason": "ok"}}})])
    seen = []
    real = llm2.chat
    llm2.chat = lambda msgs, **kw: (seen.append(_j.dumps(msgs)), real(msgs, **kw))[1]
    assert llm_rubric(llm2, rec, case)["verdict"] == "pass"
    assert "SECRET-SUMMARY-TEXT" not in seen[0]                 # the agent's own narration is never shown
