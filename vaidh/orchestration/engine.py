"""Plan representation, validation and a dependency-aware parallel executor.

A plan is a DAG of steps. Step kinds:
  tool     call one tool with fixed (optionally templated) arguments
  foreach  fan a tool out over the items of a dependency's output list
  llm      one model call that analyses or drafts from dependency outputs (no tools)
  agent    a bounded sub-agent tool loop over a named subset of tools
  finish   the final model call that produces the workspace's finish payload

Templates: "{{s1.results.0.document_id}}" in tool args; "{field}" in foreach args.
Independent ready steps run concurrently in waves; every step records start/end times.
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

KINDS = ("tool", "foreach", "llm", "agent", "finish")
_TPL = re.compile(r"\{\{\s*([A-Za-z0-9_\-]+)((?:\.[A-Za-z0-9_\-]+)*)\s*\}\}")


@dataclass
class Step:
    id: str
    kind: str
    purpose: str = ""
    tool: str | None = None
    args: dict = field(default_factory=dict)
    over: str | None = None            # foreach: step id whose output list is iterated
    limit: int = 5                     # foreach: max items
    distinct: str | None = None        # foreach: dedupe items on this field
    instruction: str = ""
    tools: list[str] = field(default_factory=list)   # agent: allowed tools
    depends_on: list[str] = field(default_factory=list)
    status: str = "pending"            # pending | running | ok | error | skipped
    output: Any = None
    error: str | None = None
    started: float | None = None
    ended: float | None = None
    wave: int | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "Step":
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        known["depends_on"] = [str(x) for x in (known.get("depends_on") or [])]
        if known.get("over") and known["over"] not in known["depends_on"]:
            known["depends_on"].append(known["over"])
        known["id"] = str(known.get("id"))
        if not known.get("kind"):   # malformed planner output: infer, and let validation report it
            known["kind"] = "tool" if known.get("tool") and not known.get("over") else \
                "foreach" if known.get("over") else "finish" if "finish" in known["id"] else "llm"
            known["purpose"] = (known.get("purpose") or "") + " [kind inferred]"
        known["args"] = known.get("args") or {}
        return cls(**known)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Plan:
    steps: list[Step]
    understanding: str = ""
    resource_choices: list = field(default_factory=list)
    decisions: dict = field(default_factory=dict)
    revision: int = 0

    @classmethod
    def from_json(cls, d: dict, revision: int = 0) -> "Plan":
        return cls(steps=[Step.from_dict(s) for s in d.get("steps", []) if isinstance(s, dict)],
                   understanding=str(d.get("understanding", "")),
                   resource_choices=d.get("resource_choices") or [],
                   decisions=d.get("decisions") or {}, revision=revision)

    def by_id(self) -> dict[str, Step]:
        return {s.id: s for s in self.steps}


def validate(plan: Plan, tool_names: set[str], done_ids: set[str] = frozenset(),
             schemas: dict[str, dict] | None = None) -> list[str]:
    """Return checked plan defects (planning errors). With schemas, tool arguments are checked too."""
    errors: list[str] = []
    ids = [s.id for s in plan.steps]
    known = set(ids) | set(done_ids)
    if len(ids) != len(set(ids)):
        errors.append("duplicate step ids")
    for s in plan.steps:
        if s.kind not in KINDS:
            errors.append(f"{s.id}: unknown kind {s.kind}")
        if s.kind in ("tool", "foreach") and s.tool not in tool_names:
            errors.append(f"{s.id}: unavailable tool {s.tool}")
        elif s.kind in ("tool", "foreach") and schemas and s.tool in schemas:
            params = schemas[s.tool]["function"].get("parameters", {})
            allowed, required = set(params.get("properties", {})), set(params.get("required", []))
            unknown, missing = set(s.args) - allowed, required - set(s.args)
            if unknown or missing:
                errors.append(f"{s.id}: {s.tool} args unknown {sorted(unknown)} missing {sorted(missing)}; "
                              f"allowed {sorted(allowed)}")
        if s.kind == "agent":
            bad = [t for t in s.tools if t not in tool_names]
            if bad or not s.tools:
                errors.append(f"{s.id}: agent tools unavailable or empty {bad}")
        for d in s.depends_on:
            if d not in known:
                errors.append(f"{s.id}: depends on unknown step {d}")
        if s.kind == "foreach" and not s.over:
            errors.append(f"{s.id}: foreach without 'over'")
    finishes = [s for s in plan.steps if s.kind == "finish"]
    if len(finishes) != 1:
        errors.append(f"plan must have exactly one finish step (has {len(finishes)})")
    elif not finishes[0].depends_on and len(plan.steps) > 1:
        errors.append("finish step does not depend on any evidence-gathering step")
    # cycle check
    graph = {s.id: [d for d in s.depends_on if d in set(ids)] for s in plan.steps}
    state: dict[str, int] = {}

    def visit(n: str) -> bool:
        state[n] = 1
        for m in graph.get(n, []):
            if state.get(m) == 1 or (state.get(m) is None and visit(m)):
                return True
        state[n] = 2
        return False

    if any(state.get(n) is None and visit(n) for n in graph):
        errors.append("dependency cycle")
    return errors


# ------------------------------------------------------------------ templating
def _resolve_path(value: Any, path: list[str]) -> Any:
    for part in path:
        if isinstance(value, list) and part.isdigit():
            value = value[int(part)] if int(part) < len(value) else None
        elif isinstance(value, dict):
            value = value.get(part)
        else:
            return None
    return value


_LOOSE = re.compile(r"\{\{?\s*([A-Za-z0-9_\-]+)((?:\.[A-Za-z0-9_\-]+|\[\d+\])*)\s*\}?\}")


def _normalise_refs(s: str, outputs: dict[str, Any]) -> str:
    """Accept {s1.results[0].id} and {{s1.results.0.id}} for known step ids."""
    def fix(m):
        if m.group(1) not in outputs:
            return m.group(0)
        path = re.sub(r"\[(\d+)\]", r".\1", m.group(2))
        return "{{" + m.group(1) + path + "}}"
    return _LOOSE.sub(fix, s)


def render(obj: Any, outputs: dict[str, Any], item: dict | None = None) -> Any:
    if isinstance(obj, dict):
        return {k: render(v, outputs, item) for k, v in obj.items()}
    if isinstance(obj, list):
        return [render(v, outputs, item) for v in obj]
    if not isinstance(obj, str):
        return obj
    obj = _normalise_refs(obj, outputs)
    m = _TPL.fullmatch(obj.strip())
    if m:
        return _resolve_path(outputs.get(m.group(1)), [p for p in m.group(2).split(".") if p])
    s = _TPL.sub(lambda mm: str(_resolve_path(outputs.get(mm.group(1)),
                                              [p for p in mm.group(2).split(".") if p])), obj)
    if item is not None:
        for k, v in item.items():
            if isinstance(v, (str, int, float)):
                s = s.replace("{" + k + "}", str(v))
        if re.fullmatch(r"-?\d+", s) and re.fullmatch(r"\{[a-z_]+\}", obj.strip()):
            return int(s)
    return s


def first_list(output: Any) -> list:
    if isinstance(output, list):
        return output
    if isinstance(output, dict):
        for v in output.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
    return []


def compact(obj: Any, limit: int) -> str:
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + f" ...[truncated {len(text) - limit} chars]"


# -------------------------------------------------------------------- executor
class Executor:
    """Runs ready steps wave by wave. `run_step` performs one step; `after_wave` may stop
    execution early (returns a reason) so an adaptive controller can replan."""

    def __init__(self, run_step: Callable[[Step, dict], Any], tracer, parallel: bool = True,
                 max_workers: int = 4):
        self.run_step, self.tracer, self.parallel, self.max_workers = run_step, tracer, parallel, max_workers
        self.wave = 0

    def execute(self, plan: Plan, outputs: dict[str, Any],
                after_wave: Callable[[list[Step]], str | None] | None = None,
                skip_failed_deps: bool = True, stop_before_finish: bool = False) -> str:
        steps = plan.by_id()
        while True:
            pending = [s for s in plan.steps if s.status == "pending"]
            if not pending:
                return "complete"
            ready, blocked = [], []
            for s in pending:
                deps = [steps.get(d) for d in s.depends_on if d in steps]
                if any(d.status == "pending" or d.status == "running" for d in deps):
                    continue
                if any(d.status in ("error", "skipped") for d in deps) and skip_failed_deps and s.kind != "finish":
                    blocked.append(s)
                else:
                    ready.append(s)
            for s in blocked:
                s.status, s.error = "skipped", "a dependency failed"
                self.tracer.emit("task", s.id, status="skipped", reason=s.error, plan_revision=plan.revision)
            if not ready:
                if blocked:
                    continue
                return "deadlock"
            if stop_before_finish and any(s.kind == "finish" for s in ready):
                ready = [s for s in ready if s.kind != "finish"]
                if not ready:
                    return "ready_to_finish"
            self.wave += 1
            for s in ready:
                s.wave = self.wave
            if self.parallel and len(ready) > 1:
                with ThreadPoolExecutor(max_workers=min(self.max_workers, len(ready))) as pool:
                    list(pool.map(lambda st: self._one(st, outputs), ready))
            else:
                for s in ready:
                    self._one(s, outputs)
            if after_wave:
                reason = after_wave(ready)
                if reason:
                    return reason

    def _one(self, s: Step, outputs: dict) -> None:
        s.status, s.started = "running", time.time()
        self.tracer.emit("task", s.id, status="started", step_kind=s.kind, tool=s.tool, wave=s.wave,
                         depends_on=s.depends_on, purpose=s.purpose)
        try:
            s.output = self.run_step(s, outputs)
            s.status = "error" if isinstance(s.output, dict) and set(s.output) <= {"error", "notifications"} \
                and "error" in s.output else "ok"
            if s.status == "error":
                s.error = str(s.output["error"])
        except Exception as e:  # noqa: BLE001 - a failing step must not crash the run
            s.status, s.error, s.output = "error", repr(e), {"error": repr(e)}
        s.ended = time.time()
        outputs[s.id] = s.output
        self.tracer.emit("task", s.id, status=s.status, step_kind=s.kind, wave=s.wave,
                         started=round(s.started, 3), ended=round(s.ended, 3),
                         seconds=round(s.ended - s.started, 3), error=s.error,
                         output_preview=compact(s.output, 300))
