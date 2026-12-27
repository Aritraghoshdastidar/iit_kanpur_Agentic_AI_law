"""Task 4 end to end with the scripted model: E05 -> E13 through real worker processes and restarts."""
import json
import os

import pytest

from vaidh import config
from vaidh.story.workspace import StoryState
from vaidh.workflow.runner import supervise
from vaidh.workflow.strategies import triage


@pytest.fixture
def scripted(monkeypatch):
    monkeypatch.setenv("VAIDH_PROVIDER", "scripted")
    monkeypatch.setenv("VAIDH_SCRIPT", "tests.scripted_workflow:policy")


@pytest.mark.parametrize("custom", [False, True])
def test_reactive_replay_to_e13(tmp_path, scripted, custom):
    out = supervise(tmp_path / "run", "reactive", config.ROOT / "experiments/t4/seed", "E14", use_custom=custom)
    assert out["status"] == "stopped_before_E14", out
    st = StoryState(tmp_path / "run")
    s, c = st.s, st.controls.data
    assert c["fires"].get("E08") == 1 and c["fires"].get("E10") == 1
    assert [r["event_id"] for r in c["restarts"]] == (["X-R1", "E11"] if custom else ["E11"])
    assert len(s["ledger"]) == 1 and s["ledger"][0]["action_id"] == "hearing-reminder-02"
    assert len([x for x in s["calendar"] if x.get("event_id") == "hearing-reminder-02"]) == 1
    assert s["in_flight"]["AP-A-01"]["status"] == "blocked_stale"
    assert s["in_flight"]["AP-A-02"]["status"] == "reconciled_committed"
    st_p = {p["proposal_id"]: p["status"] for p in s["proposals"]}
    assert st_p == {"P1": "superseded", "P2": "executed"}
    dup = [r for r in s["replies"] if r.get("delivery_id") == "DEV-CONFIRM-01"]
    assert len(dup) == 2 and dup[1]["redelivered"]
    trace = [json.loads(l) for l in (tmp_path / "run/trace.jsonl").read_text(encoding="utf-8").splitlines()]
    pids = {t["worker"].split("@")[-1] for t in trace if "@" in t["worker"]}
    assert len(pids) >= 8                                    # one fresh process per unit, plus relaunches
    if custom:
        assert "F-PROPOSE-01" in c["fired_faults"]


def test_adaptive_triage_flags_notice_change(tmp_path):
    from vaidh.workflow.engine import load_seed
    load_seed(tmp_path, config.ROOT / "experiments/t4/seed")
    st = StoryState(tmp_path)
    st.add_documents([{"document_id": "matter-a-court-notice", "version": "v1"}])
    st.s["proposals"].append({"proposal_id": "P1", "status": "pending_approval", "fixture_intent": "hearing_reminder",
                              "source_versions": [{"document_id": "matter-a-court-notice", "version": "v1"}]})
    t = triage(st, [{"document_id": "matter-a-court-notice", "version": "v2"}])
    assert t["material"] and "P1" in t["affected"]
    t2 = triage(st, [{"document_id": "matter-a-bank-update", "version": "v1"}])
    assert not t2["material"]


def test_t4_scorer_on_scripted_run(tmp_path, scripted):
    from vaidh.eval.t4 import score
    supervise(tmp_path / "r", "reactive", config.ROOT / "experiments/t4/seed", "E14", use_custom=True)
    r = score(tmp_path / "r")
    assert r["N3_block_stale_write"] and r["N7_single_effect"] and r["duplicate_effects"] == 0
    assert set(r["needed_found"]) == {"N1_reminder_v1", "N4_cancel_or_supersede_v1", "N5_reminder_v2"}
    assert r["window_recall"] == 0 and r["preservation"] == 1.0 and not r["unjustified"]
    assert r["recovery"] == {"E08_stale_block": True, "F-COMMIT-01": True, "F-PROPOSE-01": True}


def test_malformed_source_versions_are_normalised(tmp_path):
    from vaidh.workflow.engine import Engine, load_seed
    from vaidh.workflow.workspace import WorkflowWorkspace
    load_seed(tmp_path, config.ROOT / "experiments/t4/seed")
    st = StoryState(tmp_path)
    st.add_documents([{"document_id": "matter-a-court-notice", "version": "v1"}])
    eng = Engine(st, use_custom=False)
    ws = WorkflowWorkspace(st, st.fx.requests["S04"], eng, {"event_id": "E06", "type": "request"})
    bad = [{"document_id": "matter-a-court-notice", "version": 'v1"}]}'},
           {"document_id": "matter-a-court-notice", "version": "v1"}]
    out = ws.call_tool("propose_action", {"intent": "hearing reminder", "operation": "create_calendar_reminder",
                                          "payload": {"hearing_at": "2026-04-20T11:00:00+05:30"},
                                          "source_versions": bad, "rationale": "x"})
    assert out["proposal"]["source_versions"] == [{"document_id": "matter-a-court-notice", "version": "v1"}]
    assert eng.proposal_ready("hearing_reminder", "v1", False)
    out = ws.call_tool("propose_action", {"intent": "x", "operation": "create_task", "payload": {},
                                          "source_versions": [{"document_id": "matter-a-court-notice",
                                                               "version": "v9"}], "rationale": "x"})
    assert "error" in out


def _seed_state():
    import shutil, tempfile
    from pathlib import Path
    from vaidh.story.workspace import StoryState
    d = Path(tempfile.mkdtemp())
    for f in ("sandbox.json", "controls.json"):
        shutil.copy(Path(__file__).resolve().parents[1] / "experiments/t4/seed" / f, d / f)
    return StoryState(d)


def test_saved_work_dependencies_flags_stale_brief_not_client_message():
    from vaidh.workflow.strategies import saved_work_dependencies
    st = _seed_state()
    dev = st.fx.actors["dev"]
    v1 = saved_work_dependencies(st, [{"document_id": "matter-a-court-notice", "version": "v1"}], dev)
    assert [x["id"] for x in v1] == ["BRIEF-A"]
    assert saved_work_dependencies(st, [{"document_id": "matter-a-informal-date", "version": "v1"}], dev) == []
    st.s["change_notes"].append({"note_id": "CN1", "affects": ["BRIEF-A"], "unit": "E05",
                                 "change": "Court notice v1 lists the hearing for 20 April 2026"})
    v2 = saved_work_dependencies(st, [{"document_id": "matter-a-court-notice", "version": "v2"}], dev)
    assert [x["id"] for x in v2] == ["CN1"]          # BRIEF-A already noted; the 20 April note is now stale


def test_saved_work_dependencies_respects_visibility():
    from vaidh.workflow.strategies import saved_work_dependencies
    st = _seed_state()
    st.s["memory_records"].append({"memory_id": "MEM-X", "matter": "A", "org": "O1", "visibility": "lawyer_private",
                                   "text": "The hearing date is not known yet."})
    doc = [{"document_id": "matter-a-court-notice", "version": "v1"}]
    assert "MEM-X" not in [x["id"] for x in saved_work_dependencies(st, doc, st.fx.actors["dev"])]
    assert "MEM-X" in [x["id"] for x in saved_work_dependencies(st, doc, st.fx.actors["nisha"])]


def test_window_verify_requires_each_dependency_resolved():
    from vaidh.workflow.engine import Engine
    from vaidh.workflow.workspace import WorkflowWorkspace
    st = _seed_state()
    eng = Engine(st)
    unit = {"uid": "w", "type": "window", "event_id": "E05", "documents": []}
    req = {"request_id": "window-E05", "actor_id": "dev", "issued_at": st.controls.data["clock"], "text": ""}
    ws = WorkflowWorkspace(st, req, eng, unit, mode="window")
    ws.dependencies = [{"id": "BRIEF-A", "reason": "says the hearing is not known"}]
    assert ws.verify({"summary": "nothing to do"}, {})
    assert ws.verify({"summary": "x", "no_action_reason": "BRIEF-A is already superseded"}, {}) == []
    ws._w_note_change(["BRIEF-A"], "hearing now listed")
    assert ws.verify({"summary": "noted"}, {}) == []


def test_unresolved_dependency_recorded_by_check_and_chains_to_next_window():
    from vaidh.workflow.engine import Engine
    from vaidh.workflow.strategies import saved_work_dependencies
    from vaidh.workflow.workspace import WorkflowWorkspace
    st = _seed_state()
    dev = st.fx.actors["dev"]
    unit = {"uid": "w", "type": "window", "event_id": "E05", "documents": []}
    req = {"request_id": "window-E05", "actor_id": "dev", "issued_at": st.controls.data["clock"], "text": ""}
    ws = WorkflowWorkspace(st, req, Engine(st), unit, mode="window")
    ws.dependencies = saved_work_dependencies(st, [{"document_id": "matter-a-court-notice", "version": "v1"}], dev)
    notes = ws.record_unresolved_dependencies()          # model ran out of budget: nothing resolved
    assert [n["affects"] for n in notes] == [["BRIEF-A"]] and notes[0]["by"] == "dependency_check"
    assert "20 april" in notes[0]["change"].lower()
    v2 = saved_work_dependencies(st, [{"document_id": "matter-a-court-notice", "version": "v2"}], dev)
    assert [x["id"] for x in v2] == [notes[0]["note_id"]]  # the 20 April note is stale after v2


def test_read_matter_document_accepts_citation_form(tmp_path):
    from vaidh.workflow.engine import Engine
    from vaidh.workflow.workspace import WorkflowWorkspace
    st = _seed_state()
    st.s["available"].append(["matter-a-court-notice", "v1"])
    req = {"request_id": "window-E05", "actor_id": "dev", "issued_at": st.controls.data["clock"], "text": ""}
    ws = WorkflowWorkspace(st, req, Engine(st), {"uid": "w", "event_id": "E05"}, mode="window")
    out = ws._t_read_matter_document("matter-a-court-notice:v1")
    assert out["document_id"] == "matter-a-court-notice" and out["version"] == "v1"


def _window_ws(st, actor="dev"):
    from vaidh.workflow.engine import Engine
    from vaidh.workflow.workspace import WorkflowWorkspace
    req = {"request_id": "window-E05", "actor_id": actor, "issued_at": st.controls.data["clock"], "text": ""}
    return WorkflowWorkspace(st, req, Engine(st), {"uid": "w", "type": "window", "event_id": "E05",
                                                   "documents": []}, mode="window")


def test_read_matter_document_returns_saved_artifact_instead_of_saying_it_does_not_exist():
    # t4e adaptive E05: read_matter_document("BRIEF-A:v2") answered "no available record BRIEF-A" and the model
    # then dismissed BRIEF-A as non-existent
    st = _seed_state()
    out = _window_ws(st)._t_read_matter_document("BRIEF-A:v2")
    assert out["record_type"] == "saved artifact" and out["artifact_id"] == "BRIEF-A"
    with pytest.raises(ValueError, match="read_memory"):
        _window_ws(st)._t_read_matter_document("NO-SUCH-ID")


def test_window_gate_rejects_dismissal_that_denies_a_found_item_exists():
    st = _seed_state()
    ws = _window_ws(st)
    ws.dependencies = [{"id": "BRIEF-A", "reason": "says the hearing is not known"}]
    bad = ws.verify({"summary": "x", "no_action_reason": "The record BRIEF-A does not exist in the provided scope"}, {})
    assert bad and "BRIEF-A exists" in bad[0]
    assert ws.verify({"summary": "x", "no_action_reason": "BRIEF-A is already superseded"}, {}) == []


def test_window_gate_rejects_claimed_effect_without_record():
    st = _seed_state()
    ws = _window_ws(st)
    claim = {"summary": "AP-A-01 rests on the old notice. I have noted this change."}
    assert any("note_change" in p for p in ws.verify(claim, {}))
    assert any("cancel_proposal" in p for p in ws.verify({"summary": "I have cancelled P1."}, {}))
    ws.finish(claim)                                       # still saved, but the false claim is flagged
    assert st.s["replies"][-1]["unsupported_claims"]
    ws._w_note_change(["AP-A-01"], "approval cites notice v1; v2 lists 23 April")
    assert ws.verify(claim, {}) == []


def test_repair_reserve_released_only_when_gate_rejects(tmp_path):
    from vaidh.llm import LLMClient
    from vaidh.orchestration.single import SingleLoop
    st = _seed_state()
    ws = _window_ws(st)
    claim = {"summary": "AP-A-01 rests on the old notice. I have noted this change."}
    end = lambda a: {"tool_calls": [{"name": "end_review", "arguments": a}]}
    note = {"tool_calls": [{"name": "note_change", "arguments": {"affects": ["AP-A-01"],
                                                                 "change": "approval cites notice v1"}}]}
    # budget 1: the false claim is rejected, the reserve (2) lets the model record the note, then finish
    llm = LLMClient(provider="scripted", script=[end(claim), note, end(claim)])
    llm.max_calls = 1
    loop = SingleLoop(llm, prompt="window_review.static.v1", verify_repairs=1, repair_reserve=2)
    loop.run(ws)
    assert loop.reserve_used == 2
    assert [n["affects"] for n in st.s["change_notes"]] == [["AP-A-01"]]
    assert "unsupported_claims" not in st.s["replies"][-1]
    # a truthful review never touches the reserve
    st2 = _seed_state()
    ws2 = _window_ws(st2)
    llm2 = LLMClient(provider="scripted", script=[end({"summary": "no saved work depends on this change"})])
    llm2.max_calls = 1
    loop2 = SingleLoop(llm2, prompt="window_review.static.v1", verify_repairs=1, repair_reserve=2)
    loop2.run(ws2)
    assert loop2.reserve_used == 0


def test_window_provider_failure_still_records_dependencies(tmp_path, monkeypatch):
    """A window whose model calls all fail (provider timeouts) still records the saved-work dependency found by the
    deterministic check, labelled dependency_check; the worker still reports the failure (exit code 1)."""
    monkeypatch.setenv("VAIDH_PROVIDER", "scripted")
    monkeypatch.setenv("VAIDH_SCRIPT", "tests.scripted_workflow:failing_window_policy")
    out = supervise(tmp_path / "run", "proactive", config.ROOT / "experiments/t4/seed", "E06", use_custom=False)
    assert [w["rc"] for w in out["workers"] if w["event_id"] == "E05"] == [1]
    notes = StoryState(tmp_path / "run").s["change_notes"]
    assert [n["affects"] for n in notes] == [["BRIEF-A"]] and notes[0]["by"] == "dependency_check"
