"""Saved story runs for the Assistant page: the official Task 1 runs and requests run from the app, opened with no
model calls. One run folder can hold several requests (S01 then S02), so everything here is per request."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .. import config

ROOT = config.ROOT
STORY = ROOT / "runs" / "story"
UI = ROOT / "runs" / "ui"
# The runs behind the Task 1 comparison table (results/SUMMARY.md), in the order the table lists them.
OFFICIAL_T1 = [("t1c-single", "Single tool-using agent (baseline)"),
               ("t1c-plan_execute", "Static plan-and-execute"),
               ("t1c-adaptive", "Adaptive (plan, replan, verify)"),
               ("t1y1-adaptive_coverage", "Adaptive coverage, final — trial 1"),
               ("t1y2-adaptive_coverage", "Adaptive coverage, final — trial 2"),
               ("t1y3-adaptive_coverage", "Adaptive coverage, final — trial 3")]


@dataclass
class StoryRun:
    path: Path
    label: str
    group: str


def _is_run(d: Path) -> bool:
    return d.is_dir() and (d / "sandbox.json").exists() and (d / "trace.jsonl").exists()


def list_runs() -> list[StoryRun]:
    """Official Task 1 runs first (fixed order), then requests run from the app (newest first)."""
    out = [StoryRun(STORY / name, f"Task 1 · {label} ({name.split('-')[0]})", "Task 1 comparison")
           for name, label in OFFICIAL_T1 if _is_run(STORY / name)]
    if UI.exists():
        ui = sorted((d for d in UI.iterdir() if _is_run(d)), key=lambda p: p.stat().st_mtime, reverse=True)
        out += [StoryRun(d, f"App request · {d.name}", "Run from this app") for d in ui]
    return out


def _sandbox(run_dir: Path) -> dict:
    try:
        return json.loads((run_dir / "sandbox.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def requests(run_dir: Path) -> list[str]:
    """Requests that ran in this folder, in order (from the usage records)."""
    seen: list[str] = []
    for u in _sandbox(run_dir).get("usage") or []:
        r = u.get("request")
        if r and r not in seen:
            seen.append(r)
    return seen


def usage(run_dir: Path, request: str) -> dict:
    rows = [u for u in _sandbox(run_dir).get("usage") or [] if u.get("request") == request]
    return rows[-1] if rows else {}


def artifact(run_dir: Path, request: str) -> dict | None:
    arts = _sandbox(run_dir).get("artifacts") or []
    mine = [a for a in arts if a.get("request") == request]
    return mine[-1] if mine else None


def slice_trace(trace: list[dict], request: str) -> list[dict]:
    """The trace events of one request: from its request_delivered up to the next request_delivered. A folder with
    no request markers (older app runs) is returned whole."""
    starts = [i for i, e in enumerate(trace) if e.get("name") == "request_delivered"]
    if not starts:
        return trace
    for n, i in enumerate(starts):
        if trace[i].get("request") == request:
            end = starts[n + 1] if n + 1 < len(starts) else len(trace)
            return trace[i:end]
    return []


def t1_score(run_dir: Path, request: str) -> dict | None:
    """The Task 1 checklist score of this request, if the run was scored (results/t1/<tag>-story-<system>.json).
    Scored with our own labels (experiments/t1/labels.json), never an evaluation-only file."""
    tag, _, system = run_dir.name.partition("-")
    if not system:
        return None
    p = ROOT / "results" / "t1" / f"{tag}-story-{system}.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    for r in data if isinstance(data, list) else []:
        if isinstance(r, dict) and r.get("request") == request:
            return {**r, "_source": str(p.relative_to(ROOT)).replace("\\", "/")}
    return None


def required_items(request: str) -> set[str]:
    try:
        labels = json.loads((ROOT / "experiments" / "t1" / "labels.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    items = (labels.get(request) or {}).get("items") or {}
    return {k for k, v in items.items() if isinstance(v, dict) and v.get("required")}
