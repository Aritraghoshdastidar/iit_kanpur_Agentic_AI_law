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
