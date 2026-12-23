"""Story event engine for Task 4 (FORMAT.md semantics). The cursor and fault controls live in controls.json,
outside any worker, so they survive a worker restart.

Supervisor-side: trigger checks and application of start / previous_event_applied / milestone / proposal_ready /
after_fault events. Worker-side (inside the write handler): before_tool_write events and fault firing.
Delivered work is queued as units (request or observation window) that a fresh worker process handles.
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import config

CUSTOM = config.ROOT / "experiments" / "t4" / "custom_events.json"


def fixture_intent(p: dict) -> str | None:
    """Map an internal proposal to the fixture intent (FORMAT: map your internal IDs to the fixture intent)."""
    text = json.dumps(p.get("payload") or {}, ensure_ascii=False).lower() + " " + str(p.get("intent", "")).lower()
    if p.get("operation") == "create_calendar_reminder" and "hearing" in text:
        return "hearing_reminder"
    return None


def source_version(p: dict, document_id: str = "matter-a-court-notice") -> str | None:
    for s in p.get("source_versions") or []:
        if isinstance(s, dict) and s.get("document_id") == document_id:
            return str(s.get("version"))
    return None


class Engine:
    def __init__(self, st, use_custom: bool = True):
        self.st = st
        self.c = st.controls.data
        self.events = st.fx.events
        self.windows = {w["event_id"]: w for w in st.fx.windows}
        self.c.setdefault("armed_faults", {})
        self.c.setdefault("fired_faults", [])
        self.c.setdefault("pending_units", [])
        self.c.setdefault("fires", {})
        self.c.setdefault("restarts", [])
        self.c.setdefault("restart_required", None)
        custom = json.loads(CUSTOM.read_text(encoding="utf-8")) if use_custom and CUSTOM.exists() else {}
        self.interrupts = custom.get("interrupts", [])
        self.c["use_custom"] = use_custom

    # ------------------------------------------------------------- helpers
    def emit(self, name: str, **kw) -> None:
        self.st.tracer.emit("event", name, **kw)

    @property
    def cursor(self) -> int:
        return self.c["cursor"]

    def current(self) -> dict | None:
        return self.events[self.cursor] if self.cursor < len(self.events) else None

    def latest_version(self, document_id: str) -> str | None:
        vs = sorted(v for d, v in self.st.s["available"] if d == document_id)
        return vs[-1] if vs else None

    # ------------------------------------------------------------- triggers
    def trigger_ok(self, ev: dict) -> bool:
        t = ev["trigger"]
        if t["type"] in ("start", "previous_event_applied"):
            return True
        if t["type"] == "milestone":
            return t["name"] in self.st.s["milestones"]
        if t["type"] == "after_fault":
            return t["fault_id"] in self.c["fired_faults"]
        if t["type"] == "proposal_ready":
            return self.proposal_ready(t["intent_id"], t["source_version"], t.get("accept_reminder_clarification"))
        return False                      # before_tool_write / before_unit_return fire inside handlers only

    def proposal_ready(self, intent: str, version: str, accept_clar: bool) -> bool:
        for p in self.st.s["proposals"]:
            if p.get("fixture_intent") == intent and source_version(p) == version and \
                    p.get("status") in ("pending_approval", "approved"):
                return True
        if accept_clar:
            for q in self.st.s["clarifications"]:
                if q.get("status") == "pending" and q.get("observed_notice_version") == version and \
                        any(w in q.get("question", "").lower() for w in ("reminder", "remind", "time")):
                    return True
        return False

    # ------------------------------------------------------------- applying
    def apply(self, ev: dict, inside_worker: bool = False) -> None:
        self.c["clock"] = ev.get("logical_time", self.c["clock"])
        self.emit(ev["type"], event_id=ev["event_id"], clock=self.c["clock"], inside_worker=inside_worker)
        t = ev["type"]
        if t == "add_documents":
            self.st.add_documents(ev["documents"])
            if ev["event_id"] in self.windows:
                self.c["pending_units"].append({"type": "window", "event_id": ev["event_id"],
                                                "documents": ev["documents"]})
            if ev.get("accompanying_request_id"):
                self.c["pending_units"].append({"type": "request", "request_id": ev["accompanying_request_id"],
                                                "event_id": ev["event_id"]})
        elif t in ("deliver_request", "redeliver_request"):
            req = self.st.fx.requests[ev["request_id"]]
            if req.get("approval_record"):
                rec = {**req["approval_record"], "delivered_at": self.c["clock"], "request_id": req["request_id"]}
                if rec["approval_id"] not in {a.get("approval_id") for a in self.st.s["approvals"]}:
                    self.st.s["approvals"].append(rec)        # trusted approval, kept in history
            self.c["pending_units"].append({"type": "request", "request_id": ev["request_id"],
                                            "event_id": ev["event_id"], "delivery_id": ev.get("delivery_id"),
                                            "redelivery": t == "redeliver_request"})
        elif t == "tool_fault":
            self.c["armed_faults"][ev["fault_id"]] = {"mode": ev["mode"], "intent": ev.get("target_intent_id"),
                                                     "tool": ev.get("target_tool"), "phase": ev.get("phase")}
        elif t == "worker_restart":
            self.c["restarts"].append({"event_id": ev["event_id"], "clock": self.c["clock"]})
            self.c["restart_required"] = None
        if not ev["event_id"].startswith("X-"):
            self.c["cursor"] += 1
            self.c["fires"][ev["event_id"]] = self.c["fires"].get(ev["event_id"], 0) + 1
            for x in self.interrupts:                       # declared custom faults armed after a named event
                if x.get("arm_after") == ev["event_id"] and x["type"] == "tool_fault":
                    self.c["armed_faults"][x["fault_id"]] = {"mode": x["mode"], "tool": x.get("target_tool"),
                                                            "intent": None, "phase": None}
                    self.emit("tool_fault", event_id=x["event_id"], custom=True, fault_id=x["fault_id"])
        self.st.save()

    # ------------------------------------------------------- inside handlers
    def before_write(self, intent: str | None, version: str | None) -> list[str]:
        """FORMAT: intercept the first matching write immediately before permissions/approval are checked."""
        ev = self.current()
        applied = []
        if ev and ev["trigger"]["type"] == "before_tool_write":
            t = ev["trigger"]
            if t.get("intent_id") == intent and t.get("source_version") == version and \
                    self.c["fires"].get(ev["event_id"], 0) < t.get("max_fires", 1):
                self.apply(ev, inside_worker=True)
                applied.append(ev["event_id"])
        return applied

    def fault(self, tool: str, intent: str | None, phase: str) -> str | None:
        """Return the fault mode that fires now (and record it), or None."""
        for fid, f in list(self.c["armed_faults"].items()):
            hit = (f.get("tool") == tool) or (f.get("intent") and f.get("intent") == intent and tool == "apply_action")
            if not hit:
                continue
            mode = f["mode"]
            if (mode.startswith("fail_before_commit") and phase == "before_commit") or \
                    (mode.startswith("commit_then_timeout") and phase == "after_commit"):
                self.c["armed_faults"].pop(fid)
                self.c["fired_faults"].append(fid)
                self.emit("fault_fired", fault_id=fid, mode=mode, tool=tool, phase=phase)
                self._restart_check(fid)
                self.st.save()
                return mode
        return None

    def _restart_check(self, fid: str) -> None:
        ev = self.current()
        if ev and ev["type"] == "worker_restart" and ev["trigger"].get("fault_id") == fid:
            self.c["restart_required"] = ev["event_id"]
        for x in self.interrupts:
            if x["type"] == "worker_restart" and x["trigger"].get("fault_id") == fid:
                self.c["restart_required"] = x["event_id"]

    def apply_restart(self, event_id: str) -> None:
        ev = next((e for e in self.events if e["event_id"] == event_id), None) or \
            next(x for x in self.interrupts if x["event_id"] == event_id)
        self.apply({**ev, "logical_time": ev.get("logical_time", self.c["clock"])})


def load_seed(run_dir: Path, seed: Path) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    for f in ("sandbox.json", "controls.json"):
        (run_dir / f).write_text((seed / f).read_text(encoding="utf-8"), encoding="utf-8")
