"""Offline checks of the Streamlit app and its helpers: every page renders, saved runs replay, headlines are read
from the result files. No model calls (live modes are never triggered here)."""
from __future__ import annotations

import json

import pytest

from vaidh.ui import bench as B
from vaidh.ui import headlines as H

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(B.ROOT / "app.py")


def _app(page: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    at.sidebar.radio[0].set_value(page).run()
    return at


@pytest.mark.parametrize("page", ["Overview", "Assistant", "Workflow", "Common benchmark", "Run explorer",
                                  "Results"])
def test_every_page_renders(page):
    at = _app(page)
    assert not at.exception, at.exception


def test_overview_shows_headlines_from_files():
    at = _app("Overview")
    shown = [m.value for m in at.metric]
    score = H.benchmark_score()
    if "proposed" in score:
        assert f"{score['proposed'][0]}/{score['proposed'][1]}" in shown


def test_benchmark_opens_on_saved_runs_without_model_calls():
    at = _app("Common benchmark")
    assert at.segmented_control[0].value == "Saved runs"
    assert not [b for b in at.button if b.label in ("Run all", "Run case")]   # live controls not on this view


def test_all_cases_mode_needs_explicit_consent():
    at = _app("Common benchmark")
    at.segmented_control[0].set_value("All cases").run()
    run_all = next(b for b in at.button if b.label == "Run all")
    assert run_all.disabled


def test_cell_retry_rule():
    fail_503 = {"case_id": "C01", "passed": False, "failed_checks": ["outcome"],
                "result": {"usage": {"failed_model_calls": 2}}}
    fail_clean = {"case_id": "C01", "passed": False, "failed_checks": ["outcome"],
                  "result": {"usage": {"failed_model_calls": 0}}}
    timeout = {"case_id": "C01", "passed": False, "error": "Command ... timed out after 180 seconds"}
    ok = {"case_id": "C01", "passed": True, "result": {"usage": {"failed_model_calls": 3}}}
    assert B.provider_hit(fail_503) and B.provider_hit(timeout)
    assert not B.provider_hit(fail_clean) and not B.provider_hit(ok)
    assert B.Cell(fail_503, ok).label() == "PASS on retry" and B.Cell(fail_503, ok).passed
    assert B.Cell(fail_503, fail_clean).label() == "FAIL (retried)"
    assert "checker timeout" in B.reason(timeout)


def test_load_dir_pairs_first_attempt_and_retry(tmp_path):
    rec = lambda passed: [{"case_id": "C06", "passed": passed, "failed_checks": [] if passed else ["x"],  # noqa: E731
                           "result": {"usage": {"model_calls": 3, "failed_model_calls": 1}}}]
    (tmp_path / "proposed-C06.json").write_text(json.dumps(rec(False)), encoding="utf-8")
    (tmp_path / "proposed-C06.retry.json").write_text(json.dumps(rec(True)), encoding="utf-8")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    cells = B.load_dir(tmp_path, {s: s for s in B.SYSTEMS})
    assert list(cells) == [("proposed", "C06")]
    s = B.Saved("t", "t", "", cells)
    assert s.score("proposed") == (1, 1) and s.calls("proposed") == 6


def test_workflow_scripted_replay_from_ui():
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    at.sidebar.radio[0].set_value("Workflow").run()
    btn = next(b for b in at.button if b.label == "Run replay")
    btn.click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("stopped_before_E14" in c.value for c in at.code)


def test_workflow_page_ignores_folders_without_run_state():
    """Regression: a newest non-run folder (e.g. runs/t4/invalid) used to be the default selection."""
    import os
    import time
    junk = B.ROOT / "runs" / "t4" / "zz-not-a-run"
    junk.mkdir(parents=True, exist_ok=True)
    try:
        os.utime(junk, (time.time() + 60, time.time() + 60))
        at = _app("Workflow")
        assert not at.exception
    finally:
        junk.rmdir()
