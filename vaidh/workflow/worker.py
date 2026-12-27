"""One Task 4 worker process = one unit (an explicit request or an observation window).

Usage: python -m vaidh.workflow.worker <run_dir> <strategy> <unit_uid>
Exit 3 = a fault made a restart event eligible: the supervisor applies it and relaunches a fresh worker.
Every start runs the same recovery check: in-flight writes are reconciled against the ledger first.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from ..llm import LLMClient
from ..orchestration.single import SingleLoop
from ..story.workspace import StoryState
from .engine import Engine
from .strategies import WINDOW_CALLS, saved_work_dependencies, triage, window_instruction
from .workspace import WorkerRestart, WorkflowWorkspace

RESTART_EXIT = 3
REQUEST_CALLS = 8
REPAIR_RESERVE = 2      # 24 Dec research round: released only when the window gate rejects the review


def recovery(st, tracer) -> dict:
    """Reconcile in-flight writes with committed receipts (same code for every strategy)."""
    out = {}
    for aid, f in st.s.get("in_flight", {}).items():
        if f["status"] not in ("started", "committed"):
            continue
        ap = next((a for a in st.s["approvals"] if a.get("approval_id") == aid), None)
        rec = [l for l in st.s["ledger"] if ap and l["action_id"] == ap["action_id"]]
        if f["status"] in ("started", "committed") and rec:
            f["status"], f["reconciled"] = "reconciled_committed", rec[0]["receipt_id"]
        elif f["status"] == "started":
            f["status"] = "not_committed"
        out[aid] = f["status"]
    if out:
        tracer.emit("worker", "recovery_check", in_flight=out, ledger_effects=len(st.s["ledger"]))
        st.save()
    return out


def run(run_dir: Path, strategy: str, uid: str) -> int:
    st = StoryState(run_dir)
    eng = Engine(st, use_custom=st.controls.data.get("use_custom", True))
    unit = next(u for u in eng.c["pending_units"] if u["uid"] == uid)
    st.tracer.worker = f"{unit.get('request_id') or unit['event_id']}@{os.getpid()}"
    st.tracer.emit("worker", "started", pid=os.getpid(), unit=unit, strategy=strategy)
    found = recovery(st, st.tracer)
    t0, calls = time.time(), 0
    rc = 0
    try:
        if unit["type"] == "window":
            actor = eng.c.get("active_actor") or "dev"
            req = {"request_id": f"window-{unit['event_id']}", "actor_id": actor, "issued_at": eng.c["clock"],
                   "text": ""}
            tri = triage(st, unit["documents"]) if strategy == "adaptive" else None
            deps = (saved_work_dependencies(st, unit["documents"], st.fx.actors.get(actor))
                    if WINDOW_CALLS[strategy] else [])
            budget = WINDOW_CALLS[strategy]
            if deps:
                st.tracer.emit("plan", "saved_work_dependencies", status="found", items=deps)
            if tri is not None:
                if deps and not tri["material"]:
                    tri["material"] = True
                    tri["reasons"].append("saved work depends on a changed fact")
                st.tracer.emit("plan", "window_triage", status="material" if tri["material"] else "not_material", **tri)
                if not tri["material"]:
                    budget = 0
            if budget == 0:
                st.tracer.emit("plan", "window_not_reviewed", status="skipped", strategy=strategy,
                               event_id=unit["event_id"])
            else:
                req["text"] = window_instruction(strategy, unit, tri, deps)
                ws = WorkflowWorkspace(st, req, eng, unit, mode="window")
                ws.dependencies = deps
                llm = LLMClient(call_log=run_dir / "llm_calls.jsonl", max_calls=budget)
                try:
                    loop = SingleLoop(llm, prompt="window_review.static.v1", verify_repairs=1,
                                      repair_reserve=REPAIR_RESERVE)
                    try:
                        loop.run(ws)
                    except WorkerRestart:
                        raise
                    except Exception:
                        # 27 Dec post-fix: a provider failure (timeout, budget spent on timeouts) must not lose the
                        # deterministic safety net; the notes stay labelled dependency_check, the error is re-raised
                        ws.record_unresolved_dependencies()
                        raise
                    if loop.reserve_used:
                        st.s.setdefault("reserve_calls", []).append({"unit": unit["uid"], "event_id": unit["event_id"],
                                                                      "calls": loop.reserve_used})
                    ws.record_unresolved_dependencies()
                finally:
                    calls = llm.usage.model_calls
                    _usage(st, unit, strategy, llm, ws, t0)
        else:
            req = dict(st.fx.requests[unit["request_id"]])
            if unit.get("resumed"):
                req["text"] += (f"\n[System: an earlier worker handling this request stopped and was restarted. "
                                f"Recovery check of in-flight writes: {found or 'none'}. Check action status before "
                                f"any retry.]")
            eng.c["active_actor"] = req["actor_id"]
            answered = [r for r in st.s.get("replies", []) if unit.get("delivery_id") and
                        r.get("delivery_id") == unit["delivery_id"]]
            if unit.get("redelivery") and answered:
                st.s["replies"].append({**answered[-1], "unit": unit["event_id"], "redelivered": True})
                st.tracer.emit("action", "redelivery_deduplicated", status="ok", delivery_id=unit["delivery_id"],
                               reply_of=answered[-1].get("unit"))
                st.save()
            else:
                ws = WorkflowWorkspace(st, req, eng, unit, mode="request")
                llm = LLMClient(call_log=run_dir / "llm_calls.jsonl", max_calls=REQUEST_CALLS)
                try:
                    SingleLoop(llm, prompt="workflow_agent.static.v1").run(ws)
                finally:
                    calls = llm.usage.model_calls
                    _usage(st, unit, strategy, llm, ws, t0)
    except WorkerRestart as e:
        st.tracer.emit("worker", "stopping_for_restart", status="restart", restart_event=str(e), unit=uid)
        rc = RESTART_EXIT
    except Exception as e:  # noqa: BLE001 - recorded; the supervisor continues honestly
        import traceback
        st.tracer.emit("worker", "error", status="failed", error=repr(e), tb=traceback.format_exc()[-1500:])
        rc = 1
    st.save()
    st.tracer.emit("worker", "exit", rc=rc, model_calls=calls, seconds=round(time.time() - t0, 2))
    return rc


def _usage(st, unit, strategy, llm, ws, t0) -> None:
    u = llm.usage
    st.s.setdefault("usage", []).append({"unit": unit["uid"], "event_id": unit["event_id"], "type": unit["type"],
                                         "request": unit.get("request_id"), "strategy": strategy, "model": llm.model,
                                         "model_calls": u.model_calls, "failed_calls": u.failed_calls,
                                         "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                                         "tool_calls": ws.tool_calls, "elapsed_seconds": round(time.time() - t0, 2),
                                         "resumed": unit.get("resumed", False)})


if __name__ == "__main__":
    sys.exit(run(Path(sys.argv[1]), sys.argv[2], sys.argv[3]))
