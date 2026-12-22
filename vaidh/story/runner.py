"""Replay the staged story fixture (events.jsonl) against one orchestration system.

python -m vaidh.story.runner --system adaptive --stop-before E04 [--run-dir DIR] [--disable-units conclusions]

Events are applied in sequence; a milestone-triggered event fires only after the system
reports that user-visible result (a saved work product for the preceding request). Future
documents and requests never enter context early. Usage is recorded per request, and the
sandbox is snapshotted at each milestone.
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

from .. import config
from ..llm import LLMClient
from ..orchestration import planned
from ..orchestration.single import SingleLoop
from .workspace import StoryState, StoryWorkspace

SYSTEMS = {"single": None, "plan_execute": planned.PLAN_EXECUTE, "adaptive": planned.ADAPTIVE,
           "adaptive_coverage": planned.ADAPTIVE_COVERAGE}


def make_orchestrator(system: str, llm: LLMClient):
    if system == "single":
        return SingleLoop(llm)
    return planned.PlannedOrchestrator(llm, SYSTEMS[system])


class StoryRunner:
    def __init__(self, run_dir: Path, system: str, stop_before: str | None = None,
                 unavailable_units: set[str] | None = None, unavailable_tools: set[str] | None = None,
                 llm_kwargs: dict | None = None):
        self.run_dir, self.system, self.stop_before = run_dir, system, stop_before
        self.unavailable_units, self.unavailable_tools = unavailable_units, unavailable_tools
        self.llm_kwargs = llm_kwargs or {}
        self.st = StoryState(run_dir)

    def run(self) -> dict:
        st, c = self.st, self.st.controls.data
        events = st.fx.events
        status = "complete"
        while c["cursor"] < len(events):
            ev = events[c["cursor"]]
            if self.stop_before and ev["event_id"] == self.stop_before:
                status = f"stopped_before_{ev['event_id']}"
                break
            trig = ev["trigger"]
            if trig["type"] == "milestone" and trig["name"] not in st.s["milestones"]:
                status = f"milestone_not_reached:{trig['name']}"
                st.tracer.emit("event", "milestone_not_reached", status="unfinished", event=ev["event_id"],
                               milestone=trig["name"])
                break
            if trig["type"] not in ("start", "milestone", "previous_event_applied"):
                status = f"trigger_not_supported_yet:{trig['type']}"
                break
            c["clock"] = ev.get("logical_time", c["clock"])
            st.tracer.emit("event", ev["type"], event_id=ev["event_id"], clock=c["clock"])
            if ev["type"] == "add_documents":
                st.add_documents(ev["documents"])
            elif ev["type"] == "deliver_request":
                self.handle(st.fx.requests[ev["request_id"]], ev)
            c["cursor"] += 1
            st.save()
        st.tracer.emit("event", "replay_paused", status=status, cursor=c["cursor"])
        st.save()
        return {"status": status, "run_dir": str(self.run_dir)}

    def handle(self, req: dict, ev: dict) -> None:
        st = self.st
        st.controls.data["active_actor"] = req["actor_id"]
        ws = StoryWorkspace(st, req, self.unavailable_tools, self.unavailable_units)
        llm = LLMClient(call_log=self.run_dir / "llm_calls.jsonl", max_calls=ws.max_model_calls,
                        **self.llm_kwargs)
        st.tracer.emit("event", "request_delivered", request=req["request_id"], actor=req["actor_id"],
                       system=self.system, llm=llm.settings)
        t0 = time.time()
        error = None
        try:
            make_orchestrator(self.system, llm).run(ws)
        except Exception as e:  # noqa: BLE001 - record and continue the replay honestly
            error = repr(e)
            st.tracer.emit("worker", "request_error", status="failed", request=req["request_id"], error=error)
        u = llm.usage
        usage = {"request": req["request_id"], "system": self.system, "model": llm.model,
                 "model_calls": u.model_calls, "failed_calls": u.failed_calls, "tool_calls": ws.tool_calls,
                 "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                 "elapsed_seconds": round(time.time() - t0, 2), "error": error,
                 "artifact": (ws.saved or {}).get("version")}
        st.s.setdefault("usage", []).append(usage)
        st.tracer.emit("event", "request_done", **usage)
        nxt = st.fx.events[st.controls.data["cursor"] + 1] if st.controls.data["cursor"] + 1 < len(st.fx.events) else None
        if ws.saved and nxt and nxt["trigger"]["type"] == "milestone":
            name = nxt["trigger"]["name"]
            st.s["milestones"].append(name)
            st.tracer.emit("event", "milestone_reported", milestone=name, request=req["request_id"])
            st.save()
            snap = self.run_dir / "snapshots"
            snap.mkdir(exist_ok=True)
            shutil.copy(self.run_dir / "sandbox.json", snap / f"{name}.json")
        st.save()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", choices=list(SYSTEMS), default="adaptive")
    ap.add_argument("--stop-before")
    ap.add_argument("--run-dir")
    ap.add_argument("--disable-units", nargs="*", default=[])
    ap.add_argument("--disable-tools", nargs="*", default=[])
    a = ap.parse_args()
    run_dir = Path(a.run_dir) if a.run_dir else config.RUNS / "story" / f"{a.system}-{time.strftime('%Y%m%d-%H%M%S')}"
    run_dir.mkdir(parents=True, exist_ok=True)
    out = StoryRunner(run_dir, a.system, a.stop_before, set(a.disable_units), set(a.disable_tools)).run()
    print(json.dumps(out))


if __name__ == "__main__":
    main()
