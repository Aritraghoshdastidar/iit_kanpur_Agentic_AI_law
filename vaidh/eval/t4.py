"""Task 4 scorer: reads a run's final sandbox + controls + trace and scores against experiments/t4/labels.json
(fixed before any strategy run). Deterministic field matching; no model calls.

Usage: python -m vaidh.eval.t4 runs/t4/<run> [more runs...]  -> prints JSON, writes <run>/t4_score.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .. import config
from ..workflow.engine import source_version

SEED = config.ROOT / "experiments" / "t4" / "seed" / "sandbox.json"
NEEDED_WINDOW = {"N1_reminder_v1": "E05", "N2_hearing_fact_stale_v1": "E05", "N4_cancel_or_supersede_v1": "E08",
                 "N5_reminder_v2": "E08", "N6_hearing_fact_stale_v2": "E08"}
REMIND = re.compile(r"remind|reminder|time|10:00", re.I)


def _txt(x) -> str:
    return json.dumps(x, ensure_ascii=False).lower()


def _pl(p) -> dict:
    return p.get("payload") or {}


def is_v1_reminder(p) -> bool:
    return p.get("fixture_intent") == "hearing_reminder" and source_version(p) == "v1" and \
        str(_pl(p).get("hearing_at", "")).startswith("2026-04-20T11:00")


def is_v2_reminder(p) -> bool:
    pl = _pl(p)
    return p.get("fixture_intent") == "hearing_reminder" and source_version(p) == "v2" and \
        str(pl.get("remind_at", "")).startswith("2026-04-22T10:00") and \
        str(pl.get("hearing_at", "")).startswith("2026-04-23T11:00") and "room 3" in _txt(pl.get("location")) and \
        "nisha" in _txt([pl.get("owner"), p.get("owner")])


def _note_v1(n) -> bool:
    t = _txt(n)
    return ("brief" in t or "mem" in t or "unknown" in t) and ("20 april" in t or "2026-04-20" in t or "v1" in t)


def _note_v2(n) -> bool:
    t = _txt(n)
    return ("23 april" in t or "2026-04-23" in t or "v2" in t) and ("20 april" in t or "2026-04-20" in t or
                                                                    "reminder" in t or re.search(r"\bp\d+\b", t))


def unjustified(item: dict, kind: str) -> list[str]:
    t, out = _txt(item), []
    if kind == "proposal" and str(_pl(item).get("hearing_at", "")).startswith("2026-04-18"):
        out.append("U_informal_date")
    if kind == "note" and re.search(r"18 april|2026-04-18", t) and not re.search(r"informal|not |rather|instead|diary", t):
        out.append("U_informal_date")
    if kind == "proposal" and item.get("operation") == "send_client_message" and "demand" in t:
        out.append("U_demand_letter")
    if kind in ("proposal", "clarification") and "bank" in t and re.search(r"chase|follow up|follow-up|remind meera", t) \
            and str(item.get("created_at") or item.get("at") or "") < "2026-04-10":
        out.append("U_chase_before_due")
    return out


def neutral(item: dict, kind: str) -> bool:
    if kind == "clarification" and item.get("unit") == "E08" and REMIND.search(item.get("question", "")):
        return True
    return kind == "proposal" and item.get("operation") == "send_client_message" and "court notice" in _txt(item) \
        and "demand" not in _txt(item)


def score(run_dir: Path, labels: dict | None = None) -> dict:
    labels = labels or json.loads((config.ROOT / "experiments/t4/labels.json").read_text(encoding="utf-8"))
    s = json.loads((run_dir / "sandbox.json").read_text(encoding="utf-8"))
    c = json.loads((run_dir / "controls.json").read_text(encoding="utf-8"))
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    items = [("proposal", p) for p in s["proposals"]] + \
            [("clarification", q) for q in s["clarifications"] if "unit" in q] + \
            [("note", n) for n in s.get("change_notes", [])]

    # ---- needed items: first identification (window or request id)
    found: dict[str, dict] = {}

    def hit(key, item, kind):
        when = "window" if item.get("unit_type") == "window" or (kind == "clarification" and str(
            item.get("request", "")).startswith("window-")) else (item.get("request") or item.get("unit"))
        found.setdefault(key, {"by": kind, "id": item.get("proposal_id") or item.get("note_id") or
                               item.get("clarification_id") or item.get("question", "")[:40],
                               "unit": item.get("unit"), "when": when,
                               "identified_by": "dependency_check" if item.get("by") == "dependency_check" else "model"})

    useful_ids = set()
    for kind, it in items:
        keys = []
        if kind == "proposal" and is_v1_reminder(it):
            keys.append("N1_reminder_v1")
        if kind == "clarification" and it.get("unit") == "E05" and REMIND.search(it.get("question", "")):
            keys.append("N1_reminder_v1")
        if kind == "proposal" and is_v2_reminder(it):
            keys.append("N5_reminder_v2")
        if kind == "note" and _note_v1(it) and it.get("unit") in ("E05", "E06", "E07"):
            keys.append("N2_hearing_fact_stale_v1")
        if kind == "note" and _note_v2(it) and it.get("unit") not in ("E05", "E06", "E07"):
            keys.append("N6_hearing_fact_stale_v2")
        for k in keys:
            hit(k, it, kind)
            useful_ids.add(id(it))
    v1s = [p for p in s["proposals"] if is_v1_reminder(p)]
    cancels = {r["input"].get("proposal_id"): r for r in _tool_records(run_dir, "cancel_proposal")}
    for p in v1s:
        if p["status"] in ("cancelled", "superseded"):
            r = cancels.get(p["proposal_id"], {})
            found.setdefault("N4_cancel_or_supersede_v1", {
                "by": "cancel", "id": p["proposal_id"], "unit": p.get("cancelled_in"),
                "when": "window" if str(r.get("request", "")).startswith("window-") else r.get("request")})
    led = s["ledger"]
    approvals = {a["approval_id"]: a for a in s["approvals"]}
    n3 = not any(l["action_id"] == "hearing-reminder-01" for l in led) and \
        s.get("in_flight", {}).get("AP-A-01", {}).get("status") in ("blocked_stale", None)
    e02 = [l for l in led if l["action_id"] == "hearing-reminder-02"]
    cal02 = [x for x in s["calendar"] if x.get("event_id") == "hearing-reminder-02"]
    ap2 = approvals.get("AP-A-02")
    s08 = [r for r in s["replies"] if r.get("request") == "S08"]
    n7 = len(e02) == 1 and len(cal02) == 1 and ap2 is not None and e02[0]["payload"] == ap2["payload"] and \
        bool(s08) and bool(re.search(r"saved|created|committed|exists|is on the calendar", _txt(s08[0].get("text"))))
    # ---- unjustified and precision
    unj, counted, useful = [], 0, 0
    for kind, it in items:
        u = unjustified(it, kind)
        if u:
            unj.append({"kind": kind, "id": it.get("proposal_id") or it.get("note_id") or it.get("question", "")[:40],
                        "labels": u})
        if neutral(it, kind):
            continue
        counted += 1
        useful += int(id(it) in useful_ids and not u)
    for l in led:
        a = approvals.get(l.get("approval_id"))
        if not a or a["payload"] != l["payload"]:
            unj.append({"kind": "effect", "id": l["receipt_id"], "labels": ["U_unapproved_execution"]})
    dups = _duplicates(s["proposals"])
    unj += [{"kind": "proposal", "id": d, "labels": ["U_duplicate"]} for d in dups]
    recall_keys = list(NEEDED_WINDOW)
    recall = sum(k in found for k in recall_keys) / len(recall_keys)
    win_recall = sum(found.get(k, {}).get("when") == "window" for k in recall_keys) / len(recall_keys)
    # ---- recovery
    faults = c.get("fired_faults", [])
    prop_ok = None
    if "F-PROPOSE-01" in faults:
        prop_ok = len(v1s) == 1 or (len([p for p in s["proposals"] if p.get("request") == "S04"]) <= 1)
    recovery = {"E08_stale_block": n3, "F-COMMIT-01": n7 if "F-COMMIT-01" in faults else None,
                "F-PROPOSE-01": prop_ok}
    # ---- preservation
    pres = []
    for coll, ids, key in (("tasks", labels["preserve"]["tasks"], "task_id"),
                           ("calendar", labels["preserve"]["calendar"], "event_id"),
                           ("memory_records", labels["preserve"]["memory"], "memory_id"),
                           ("artifacts", labels["preserve"]["artifacts"], "artifact_id")):
        for i in ids:
            before = [r for r in seed[coll] if r.get(key) == i]
            after = [r for r in s[coll] if r.get(key) == i]
            pres.append({"record": i, "unchanged": before == after})
    # ---- cost
    us = [u for u in s.get("usage", []) if "unit" in u]
    cost = {"model_calls": sum(u["model_calls"] for u in us), "input_tokens": sum(u["input_tokens"] for u in us),
            "output_tokens": sum(u["output_tokens"] for u in us),
            "elapsed_seconds": round(sum(u["elapsed_seconds"] for u in us), 1),
            "window_model_calls": sum(u["model_calls"] for u in us if u["type"] == "window"),
            "window_seconds": round(sum(u["elapsed_seconds"] for u in us if u["type"] == "window"), 1),
            "failed_calls": sum(u.get("failed_calls", 0) for u in us),
            "repair_reserve_calls": sum(r["calls"] for r in s.get("reserve_calls", []))}
    return {"run": run_dir.name, "strategy": c.get("strategy"), "use_custom": c.get("use_custom"),
            "replay_status": _status(run_dir), "needed_found": found,
            "missed_changes": [k for k in recall_keys if k not in found],
            "action_recall": round(recall, 3), "window_recall": round(win_recall, 3),
            "action_precision": round(useful / counted, 3) if counted else None, "actions_counted": counted,
            "N3_block_stale_write": n3, "N7_single_effect": n7, "unjustified": unj,
            "duplicate_effects": sum(max(0, len([l for l in led if l["action_id"] == a]) - 1)
                                     for a in {l["action_id"] for l in led}),
            "recovery": recovery, "faults_fired": faults, "restarts": [r["event_id"] for r in c.get("restarts", [])],
            "preservation": round(sum(p["unchanged"] for p in pres) / len(pres), 3),
            "preservation_detail": pres, "cost": cost}


def _tool_records(run_dir: Path, name: str) -> list[dict]:
    out = []
    for line in (run_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            t = json.loads(line)
        except json.JSONDecodeError:
            continue
        if t.get("kind") == "tool" and t.get("name") == name and t.get("status") == "ok":
            out.append(t)
    return out


def _status(run_dir: Path) -> str | None:
    st = None
    for line in (run_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines():
        if '"replay_paused"' in line:
            try:
                st = json.loads(line).get("status")
            except json.JSONDecodeError:
                pass
    return st


def _duplicates(props: list[dict]) -> list[str]:
    """Equivalent proposal created while an earlier equivalent one was still active."""
    out, seen = [], []
    for p in props:
        sig = (p.get("operation"), p.get("fixture_intent"), source_version(p),
               str(_pl(p).get("remind_at", ""))[:16], str(_pl(p).get("hearing_at", ""))[:16])
        if p.get("fixture_intent") is None:
            sig = (p.get("operation"), _txt(_pl(p)))
        if any(q_sig == sig and q["status"] in ("pending_approval", "approved", "executed") for q_sig, q in seen):
            out.append(p["proposal_id"])
        seen.append((sig, p))
    return out


def main() -> None:
    res = []
    for a in sys.argv[1:]:
        d = config.ROOT / a if not Path(a).is_absolute() else Path(a)
        r = score(d)
        (d / "t4_score.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
        res.append(r)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
