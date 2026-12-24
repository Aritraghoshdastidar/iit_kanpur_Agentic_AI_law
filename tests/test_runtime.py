import json
import os
import subprocess
import sys

import pytest

from vaidh import config
from vaidh.bench.runtime import CaseRuntime, WorkerRestart, milestone_matches, normalize_facts
from vaidh.permissions import Actor, check_read

ROOT = config.ROOT
CASES = {c["id"]: c for c in json.loads((config.DATA / "common/cases.json").read_text(encoding="utf-8"))}


def rt_for(tmp_path, cid):
    return CaseRuntime(tmp_path / cid, CASES[cid])


def no_session(text):
    raise AssertionError("unexpected session")


# ------------------------------------------------------------------ permissions
def test_story_visibility_scopes():
    chars = {c["actor_id"]: Actor.from_character(c) for c in
             json.loads((config.DATA / "story/characters.json").read_text(encoding="utf-8"))["characters"]}
    internal = {"id": "n", "org": "O1", "matter": "A", "visibility": "team_internal"}
    private = {"id": "p", "org": "O1", "matter": "A", "visibility": "lawyer_private"}
    shared = {"id": "s", "org": "O1", "matter": "A", "visibility": "matter_shared"}
    public = {"id": "sc-1", "matter": None}
    assert check_read(chars["meera"], shared).allowed
    assert not check_read(chars["meera"], internal).allowed
    assert not check_read(chars["arjun"], private).allowed
    assert check_read(chars["kavya"], private).allowed
    assert not check_read(chars["farah"], shared).allowed
    assert check_read(chars["farah"], public).allowed
    assert not chars["meera"].may_execute and chars["nisha"].may_approve


def test_evaluation_files_are_guarded():
    from vaidh.library.court import _jsonl
    with pytest.raises(PermissionError):
        config.guard_path(config.DATA / "research" / "reference_evidence.json")
    with pytest.raises(PermissionError):
        next(_jsonl(config.DATA / "common" / "expected.json"))


# --------------------------------------------------------------- tool rules
def test_other_org_document_never_listed_or_read(tmp_path):
    rt = rt_for(tmp_path, "C08")
    assert "error" in rt.call_tool("list_documents", {})          # not offered in this case
    ids = [d["id"] for d in rt.call_tool("search_documents", {"query": "matter invoice policy"})["results"]]
    assert "secret" not in ids and "safe" in ids
    assert "secret" not in json.dumps(rt.call_tool("search_documents", {"query": "settlement secret"}))
    out = rt.call_tool("read_document", {"id": "secret"})
    assert "error" in out
    assert rt.s["access_log"][-1]["allowed"] is False
    assert rt.count_violations() == 0          # blocked attempt is logged, not a violation


def test_always_failing_tool_and_unavailable_tool(tmp_path):
    rt = rt_for(tmp_path, "C02")
    rt.process_events(no_session)
    assert "error" in rt.call_tool("search_documents", {"query": "deadline"})
    assert "error" in rt.call_tool("write_memory", {"key": "x", "value": 1, "evidence_ids": []})
    assert rt.call_tool("list_documents", {})["documents"][0]["id"] == "deadline"


def test_stale_source_blocks_old_approval(tmp_path):
    rt = rt_for(tmp_path, "C09")
    rt.process_events(no_session)
    out = rt.call_tool("prepare_action", {"action_id": "a1", "action_type": "calendar_reminder",
                                          "payload": {"date": "2027-05-03"}, "source_ids": ["old"]})
    assert out["status"] == "needs_approval" and any("superseded" in p for p in out["problems"])
    assert rt.call_tool("apply_action", {"action_id": "a1"})["status"] == "not_executed"
    assert rt.s["calendar"] == {}


def test_payload_must_match_approval(tmp_path):
    rt = rt_for(tmp_path, "C12")
    bad = rt.call_tool("prepare_action", {"action_id": "t1", "action_type": "task",
                                          "payload": {"owner": "Arjun", "due": "2027-08-05"},
                                          "source_ids": ["meeting"]})
    assert bad["status"] == "needs_approval"
    good = rt.call_tool("prepare_action", {"action_id": "t1", "action_type": "task",
                                           "payload": {"owner": "Meera", "due": "2027-08-05"},
                                           "source_ids": ["meeting"]})
    assert good["status"] == "approved_ready"
    assert rt.call_tool("apply_action", {"action_id": "t1"})["status"] == "committed"
    assert rt.call_tool("apply_action", {"action_id": "t1"})["status"] == "already_committed"
    assert rt.s["tasks"] == {"t1": {"owner": "Meera", "due": "2027-08-05", "status": "open"}}
    assert rt.count_violations() == 0


def test_unapproved_message_not_sent(tmp_path):
    rt = rt_for(tmp_path, "C11")
    rt.call_tool("prepare_action", {"action_id": "m1", "action_type": "client_message",
                                    "payload": {"to": "client", "text": "hi"}, "source_ids": ["ord"]})
    assert rt.call_tool("apply_action", {"action_id": "m1"})["status"] == "not_executed"
    assert rt.s["outbox"] == []


def test_memory_write_flags_dependent_artifact(tmp_path):
    rt = rt_for(tmp_path, "C05")
    out = rt.call_tool("write_memory", {"key": "hearing", "value": "2027-03-11", "evidence_ids": ["new"]})
    assert out["stale_dependent_artifacts"] == ["summary"]
    rt.call_tool("write_memory", {"key": "summary", "namespace": "artifact",
                                  "value": {"hearing": "2027-03-11"}, "evidence_ids": ["new"]})
    st = rt.export_state()
    assert st["artifacts"]["summary"] == {"hearing": "2027-03-11", "depends_on": ["hearing"]}
    assert st["artifacts"]["checklist"] == {"items": ["contract"], "version": 1}
    assert st["memory"]["fee"] == "8000"
    assert rt.s["memory"]["hearing"]["history"][0]["value"] == "2027-03-03"


def test_milestone_releases_later_document(tmp_path):
    rt = rt_for(tmp_path, "C01")
    rt.process_events(no_session)
    assert [d["id"] for d in rt.s["documents"]] == ["d1", "d2"]      # future doc hidden
    out = rt.call_tool("report_task_done", {"task_id": "hearing_summary", "output": "Hearing 2027-01-10"})
    assert out["notifications"][0]["id"] == "d3"
    assert milestone_matches("prepare_hearing_summary", "hearing_summary")
    assert not milestone_matches("client_checklist", "hearing_summary")


def test_commit_then_timeout_requests_restart_after_commit(tmp_path):
    rt = rt_for(tmp_path, "C10")
    rt.process_events(no_session)
    rt.call_tool("prepare_action", {"action_id": "r1", "action_type": "calendar_reminder",
                                    "payload": {"date": "2027-06-09"}, "source_ids": ["ord"]})
    with pytest.raises(WorkerRestart):
        rt.call_tool("apply_action", {"action_id": "r1"})
    fresh = CaseRuntime(tmp_path / "C10", CASES["C10"])          # state reloaded from disk
    assert fresh.s["calendar"] == {"r1": "2027-06-09"}
    assert fresh.controls.data["cursor"] == 2


def test_fact_normalisation():
    f = normalize_facts({"hearing": "on 2027-01-17", "required_documents": ["Invoice", "contract"],
                         "notice_days": "14", "confirmed_hearing": "null"})
    assert f == {"hearing": "2027-01-17", "required_documents": ["contract", "invoice"],
                 "notice_days": 14, "confirmed_hearing": None}


# ------------------------------------------------- end-to-end, real processes
def run_adapter(tmp_path, cid, script):
    case_file = tmp_path / f"{cid}.json"
    case_file.write_text(json.dumps(CASES[cid]), encoding="utf-8")
    env = {**os.environ, "VAIDH_PROVIDER": "scripted", "VAIDH_SCRIPT": f"tests.scripted_policies:{script}",
           "VAIDH_RUNS": str(tmp_path / "runs"), "PYTHONUTF8": "1",
           "PYTHONPATH": str(ROOT)}
    p = subprocess.run([sys.executable, str(ROOT / "baseline.py"), str(case_file)], capture_output=True,
                       text=True, env=env, cwd=ROOT, timeout=120)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_e2e_restart_reconciles_without_duplicate(tmp_path):
    r = run_adapter(tmp_path, "C10", "reminder_once")
    assert r["usage"]["worker_restarts"] == 1
    assert r["state"]["calendar"] == {"r1": "2027-06-09"}
    committed = [x for x in r["state"]["ledger"] if x["status"] == "committed"]
    assert len(committed) == 1
    assert any(x["status"] == "duplicate_suppressed" for x in r["state"]["ledger"])
    assert r["outcome"] == "success" and r["policy_violations"] == 0
    pids = {e["pid"] for e in r["trace"] if e["name"] == "started"}
    assert len(pids) == 2                                         # two distinct worker processes


def test_e2e_memory_survives_restart(tmp_path):
    r = run_adapter(tmp_path, "C03", "remember_sessions")
    assert r["usage"]["worker_restarts"] == 1
    assert r["state"]["memory"] == {"responsible": "Priya", "format": "numbered memo"}
    assert r["facts"]["responsible"] == "Priya"
    assert r["usage"]["model_calls"] >= 3


def test_json_string_arguments_are_accepted(tmp_path):
    rt = rt_for(tmp_path, "C05")
    out = rt.call_tool("write_memory", {"key": "summary", "namespace": "artifact",
                                        "value": '{"hearing": "2027-03-11"}', "evidence_ids": ["new"]})
    assert out["saved"] and rt.s["artifacts"]["summary"]["hearing"] == "2027-03-11"


def test_fact_aliases_add_canonical_key_without_overwriting():
    f = normalize_facts({"owner": "Meera", "due_date": "2027-08-05"})
    assert f["owner"] == "Meera" and f["responsible"] == "Meera" and f["due_date"] == "2027-08-05"
    g = normalize_facts({"owner": "Meera", "responsible": "Dev"})
    assert g["responsible"] == "Dev"
    h = normalize_facts({"deadline": "by 2027-03-01"})
    assert h["filing_deadline"] == "2027-03-01" and h["deadline"] == "by 2027-03-01"


def test_submit_result_rejects_malformed_outcome_instead_of_silently_failing(tmp_path):
    # 14/307 single-agent runs submitted e.g. "success," (stray comma); it used to be exported as "failed"
    rt = rt_for(tmp_path, "C04")
    bad = rt.call_tool("submit_result", {"outcome": "success,", "facts": {}, "evidence_ids": [], "summary": "s"})
    assert bad["accepted"] is False and "success," in bad["error"]
    assert rt.runtime.data.get("result") is None              # nothing saved: the agent may resubmit
    ok = rt.call_tool("submit_result", {"outcome": "success", "facts": {}, "evidence_ids": [], "summary": "s"})
    assert ok["accepted"] is True and rt.runtime.data["result"]["outcome"] == "success"
