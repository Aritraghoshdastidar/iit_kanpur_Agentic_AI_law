"""Offline checks of the Streamlit app and its helpers: every page renders, saved runs replay, headlines are read
from the result files. No model calls (live modes are never triggered here)."""
from __future__ import annotations

import json

import pytest

from vaidh.ui import bench as B
from vaidh.ui import demonstrate as DG
from vaidh.ui import headlines as H
from vaidh.ui import memory_runs as M

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(B.ROOT / "app.py")


def _app(page: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    at.sidebar.radio[0].set_value(page).run()
    return at


@pytest.mark.parametrize("page", ["Overview", "What to demonstrate", "Assistant", "Memory", "Workflow", "Common benchmark", "Run explorer",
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
    import shutil
    t4 = B.ROOT / "runs" / "t4"
    before = set(t4.glob("ui-*-scripted")) if t4.exists() else set()
    try:
        at = AppTest.from_file(APP, default_timeout=180)
        at.run()
        at.sidebar.radio[0].set_value("Workflow").run()
        btn = next(b for b in at.button if b.label == "Run replay")
        btn.click().run()
        assert not at.exception, [e.message for e in at.exception]
        assert any("stopped_before_E14" in c.value for c in at.code)
    finally:                                   # the replay writes a run folder: remove what this test created
        for d in set(t4.glob("ui-*-scripted")) - before:
            shutil.rmtree(d, ignore_errors=True)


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


def test_story_runs_split_per_request():
    from vaidh.ui import story_runs as S
    runs = {r.path.name: r for r in S.list_runs()}
    if "t1y1-adaptive_coverage" not in runs:
        pytest.skip("official Task 1 runs not present")
    d = runs["t1y1-adaptive_coverage"].path
    assert S.requests(d) == ["S01", "S02"]
    trace = [json.loads(x) for x in (d / "trace.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    s01, s02 = S.slice_trace(trace, "S01"), S.slice_trace(trace, "S02")
    assert s01[0]["request"] == "S01" and s02[0]["request"] == "S02" and len(s01) + len(s02) <= len(trace)
    assert S.artifact(d, "S01")["version"] == "v1" and S.artifact(d, "S02")["version"] == "v2"
    score = S.t1_score(d, "S01")
    assert score["required_total"] == 9 and score["_source"].startswith("results/t1/")
    assert "hearing_date_unknown" in S.required_items("S01")


def test_assistant_opens_saved_task1_request_without_model_calls():
    from vaidh.ui import story_runs as S
    runs = [r for r in S.list_runs() if r.path.name == "t1y1-adaptive_coverage"]
    if not runs:
        pytest.skip("official Task 1 runs not present")
    at = _app("Assistant")
    run_box = next(s for s in at.selectbox if s.label == "Saved run")
    run_box.set_value(str(runs[0].path)).run()
    next(s for s in at.selectbox if s.label == "Request").set_value("S01").run()
    next(b for b in at.button if b.label == "Open").click().run()
    assert not at.exception, at.exception
    assert any("9/9 required items" in x.value for x in at.success)


def test_memory_scoreboard_and_answers_come_from_saved_files():
    res = M.results("t2e")
    if not res:
        pytest.skip("no saved Task 2 results")
    board = {r["strategy"]: r for r in M.scoreboard(res)}
    raw = res["versioned"]["answer_accuracy"]
    assert board[M.LABELS["versioned"]]["correct"] == f"{raw['correct']}/{raw['total']}"
    rows, cols = M.question_rows(res, "PA")
    assert len(rows) == len(res["versioned"]["probes"]["PA"]["questions"])
    assert set(cols) == {M.SHORT[s] for s in res}
    assert set(rows[0]["answers"]) == set(res)
    assert all(r[c].startswith(("PASS", "MISS", "—")) for r in rows for c in cols)


def test_memory_views_show_versions_and_tombstone():
    res = M.results("t2e")
    if "versioned" not in res:
        pytest.skip("no saved versioned run")
    final = M.memory_at(res["versioned"])
    assert final.kind == "items" and final.tombstones
    assert {"superseded", "deleted"} <= {r["status"] for r in final.rows}
    pids = [r["process id"] for r in M.steps(res["versioned"])]
    assert len(pids) == len(set(pids)) == len(res["versioned"]["restarts"])     # one fresh process per step
    assert any(e["event"] == "item_rejected" for e in M.memory_events(res["versioned"], "X1R"))


def test_memory_page_switches_round_and_tabs_without_errors():
    at = _app("Memory")
    assert not at.exception, at.exception
    for tag in M.rounds():
        at.selectbox(key="mem_round").set_value(tag).run()
        assert not at.exception, (tag, at.exception)
    assert not [b for b in at.button if b.type == "primary"]                     # nothing live on this page


def test_demonstrate_guide_quotes_every_requirement_and_finds_its_evidence():
    tasks = DG.tasks()
    assert [t.key for t in tasks] == ["T1", "T2", "T3", "T4", "T5"]
    spec = (B.ROOT / "Agentic_AI_Assignment.pdf")
    for t in tasks:
        assert len(t.items) == 3 and len(t.brainstorm) == 2
        for it in t.items:
            assert it.requirement and it.how and it.live and it.sources
            assert it.tables and all(tb.rows for tb in it.tables), (t.key, [tb.title for tb in it.tables if not tb.rows])
    t5 = {r["system"]: r for r in DG.t5_matrix().rows}
    score = H.benchmark_score()
    if "proposed" in score:
        p, n = score["proposed"]
        assert any(r["12 cases"] == f"{p}/{n}" for r in t5.values())     # same numbers as the Overview headline
    assert spec.exists()


def test_benchmark_lists_the_repeats_and_prompt_experiments():
    keys = {s.key: s for s in B.saved_sources()}
    rep = keys.get("official:t5c-repeats")
    if rep:
        assert len(rep.cells) == 12 and {c.split(" @ ")[0] for _, c in rep.cells} == {"C10", "C12"}
    prompts = [s for k, s in keys.items() if k.startswith("prompt:")]
    for s in prompts:
        assert {c.split(" @ ")[0] for _, c in s.cells} == {"X1", "X2"} and len(s.cells) == 6


def test_demonstrate_page_has_one_tab_per_task_and_no_live_controls():
    at = _app("What to demonstrate")
    assert not at.exception, at.exception
    assert [t.label for t in at.tabs] == ["Task 1", "Task 2", "Task 3", "Task 4", "Task 5"]
    assert not at.button                                                         # read-only page
