"""Common-benchmark runs for the Streamlit app: run cases through the supplied checker, save them as a batch, and
load any saved run again (official matrix, earlier UI batches, single UI runs) without model calls.

The checker and its expected.json stay on the evaluator side: this module only calls check.py as a subprocess and
reads the records it writes. Nothing here reaches the agent.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .. import config

ROOT = config.ROOT
UI = ROOT / "runs" / "ui"
BATCHES = UI / "batches"
STRESS = ROOT / "experiments" / "t5" / "stress"
SYSTEMS = {"proposed": "agent.py", "baseline": "baseline.py"}
LABELS = {"proposed": "Proposed (agent.py)", "baseline": "Baseline (baseline.py)"}
# Rough model calls per case, from the t5c matrix (proposed 42/12, baseline 65/12), for the cost estimate shown
# before a batch starts. Real use is printed per case.
CALLS_PER_CASE = {"proposed": 4, "baseline": 6}
RETRY_RULE = ("one retry for a failed run that also had a provider error (failed model call or checker timeout); "
              "the same rule for both systems, fixed before any retry result is seen; the first attempt is kept")


def cases() -> dict[str, dict]:
    pub = json.loads((config.DATA / "common" / "cases.json").read_text(encoding="utf-8"))
    stress = json.loads((STRESS / "cases.json").read_text(encoding="utf-8"))
    return {c["id"]: c for c in pub + stress}


def is_stress(case_id: str) -> bool:
    return not case_id.startswith("C")


# ---------------------------------------------------------------------------------------------- records
def passed(rec: dict | None) -> bool:
    return bool(rec) and rec.get("passed") in (True, "True")


def usage(rec: dict | None) -> dict:
    return ((rec or {}).get("result") or {}).get("usage") or {}


def provider_hit(rec: dict | None) -> bool:
    """True when a FAILED run was touched by the provider: no result (checker timeout) or a failed model call."""
    if rec is None or passed(rec):
        return False
    if "result" not in rec:
        return True
    return (usage(rec).get("failed_model_calls") or 0) > 0


def reason(rec: dict | None) -> str:
    if rec is None:
        return "not run"
    if passed(rec):
        return ""
    if "result" not in rec:
        err = str(rec.get("error") or "")
        return "checker timeout (provider slow or unavailable)" if "timed out" in err else (err[:120] or "no result")
    return ", ".join(rec.get("failed_checks") or []) or str((rec.get("result") or {}).get("failure_reason") or "")


# ---------------------------------------------------------------------------------------------- running
def run_case(system: str, case_id: str, out: Path, env: dict | None = None) -> dict:
    """One case through check.py with the chosen adapter, exactly as the CLI benchmark does; returns the record."""
    common = config.DATA / "common"
    if is_stress(case_id):
        cases_file, exp_file = str(STRESS / "cases.json"), str(STRESS / "expected.json")
    else:
        cases_file, exp_file = "cases.json", "expected.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    proc = subprocess.run([sys.executable, "check.py", "--cases", cases_file, "--expected", exp_file, "--only",
                           case_id, "--output", str(out), "--agent", sys.executable, str(ROOT / SYSTEMS[system])],
                          cwd=common, env={**os.environ, "PYTHONUTF8": "1", **(env or {})}, capture_output=True,
                          text=True)
    try:
        rec = json.loads(out.read_text(encoding="utf-8"))[0]
    except (OSError, json.JSONDecodeError, IndexError):
        rec = {"case_id": case_id, "passed": False, "error": (proc.stderr or proc.stdout)[-400:] or "no output"}
        out.write_text(json.dumps([rec], indent=1), encoding="utf-8")
    rec.setdefault("wall_seconds", round(time.time() - t0, 1))
    return rec


def new_batch(systems: list[str], case_ids: list[str], retry: bool) -> Path:
    d = BATCHES / time.strftime("%Y%m%d-%H%M%S")
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_text(json.dumps({
        "created": time.strftime("%Y-%m-%d %H:%M:%S"), "systems": systems, "cases": case_ids,
        "model": config.env("VAIDH_MODEL", "") or "default", "provider": config.env("VAIDH_PROVIDER", "gemini"),
        "retry_rule": RETRY_RULE if retry else "no retries", "python": sys.executable}, indent=1), encoding="utf-8")
    return d


def batch_path(batch: Path, system: str, case_id: str, retry: bool = False) -> Path:
    return batch / f"{system}-{case_id}{'.retry' if retry else ''}.json"


# ---------------------------------------------------------------------------------------------- results
@dataclass
class Cell:
    first: dict | None
    retry: dict | None = None

    @property
    def final(self) -> dict | None:
        return self.retry if passed(self.retry) else self.first

    @property
    def passed(self) -> bool:
        return passed(self.final)

    def label(self) -> str:
        if self.first is None:
            return "—"
        if passed(self.first):
            return "PASS"
        if self.retry is not None:
            return "PASS on retry" if passed(self.retry) else "FAIL (retried)"
        return "FAIL"

    def why(self) -> str:
        if self.first is None or passed(self.first):
            return ""
        first = reason(self.first)
        if self.retry is None:
            return first
        return f"{first}  →  retry: {reason(self.retry) or 'passed'}"


@dataclass
class Saved:
    """One loadable source of benchmark results."""
    key: str
    title: str
    detail: str
    cells: dict[tuple[str, str], Cell]          # (system, case_id) -> Cell

    @property
    def systems(self) -> list[str]:
        return [s for s in SYSTEMS if any(k[0] == s for k in self.cells)]

    @property
    def case_ids(self) -> list[str]:
        ids = {k[1] for k in self.cells}
        return sorted(ids, key=lambda c: (is_stress(c), c))

    def score(self, system: str, stress: bool | None = None) -> tuple[int, int]:
        cs = [c for (s, cid), c in self.cells.items() if s == system and c.first is not None
              and (stress is None or is_stress(cid) == stress)]
        return sum(c.passed for c in cs), len(cs)

    def calls(self, system: str) -> int:
        total = 0
        for (s, _), c in self.cells.items():
            if s == system:
                total += sum(usage(r).get("model_calls") or 0 for r in (c.first, c.retry) if r)
        return total


def _read(p: Path) -> dict | None:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data[0] if isinstance(data, list) and data and isinstance(data[0], dict) else None


def load_dir(d: Path, names: dict[str, str]) -> dict[tuple[str, str], Cell]:
    """Cells from a directory of <prefix>-<case>.json (+ .retry.json); names maps file prefix -> system."""
    cells: dict[tuple[str, str], Cell] = {}
    for p in sorted(d.glob("*-*.json")):
        stem = p.name[:-5]
        retry = stem.endswith(".retry")
        stem = stem[:-6] if retry else stem
        prefix, _, cid = stem.partition("-")
        if prefix not in names or not cid:
            continue
        rec = _read(p)
        if rec is None:
            continue
        cell = cells.setdefault((names[prefix], cid), Cell(None))
        if retry:
            cell.retry = rec
        else:
            cell.first = rec
    return {k: v for k, v in cells.items() if v.first is not None}


def official(tag: str = "t5c") -> Saved | None:
    cells = {}
    for system in SYSTEMS:
        p = ROOT / "results" / "t5" / "common" / f"{tag}-{system}.json"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for rec in data:
            if isinstance(rec, dict) and "case_id" in rec:
                cells[(system, rec["case_id"])] = Cell(rec)
    if not cells:
        return None
    return Saved(f"official:{tag}", f"Official T5 matrix ({tag})",
                 "The graded 12-case run for both systems (results/t5/common). No retries.", cells)


def repeats(tag: str = "t5c") -> Saved | None:
    """The separate three-trial C10/C12 repeats of the official matrix (both systems)."""
    cells = {}
    for system, kind in (("baseline", "base3"), ("proposed", "proposed3")):
        p = ROOT / "results" / "t5" / "common" / f"{tag}-{kind}.json"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        n: dict[str, int] = {}
        for rec in data:
            if isinstance(rec, dict) and "case_id" in rec:
                n[rec["case_id"]] = n.get(rec["case_id"], 0) + 1
                cells[(system, f"{rec['case_id']} @ trial {rec.get('trial') or n[rec['case_id']]}")] = Cell(rec)
    if not cells:
        return None
    return Saved(f"official:{tag}-repeats", f"Official T5 matrix ({tag}) · C10/C12 × 3 repeats",
                 "The separate three-trial repeats; with the 12-case run they make the 36 common-case runs.", cells)


# Task 5 prompt experiments on the frozen stress cases X1/X2 (3 trials each), final files only.
PROMPT_RUNS = [("t5u-single_agent.static.v1", "baseline", "static"),
               ("t5q-single_agent.manual.v1", "baseline", "manual"),
               ("t5u-single_agent.auto.v1", "baseline", "auto v1 (optimiser, gate v1)"),
               ("t5u-single_agent.auto.v2", "baseline", "auto v2 (optimiser, gate v2)"),
               ("t5p-finisher.static.v1.rescored", "proposed", "static finisher"),
               ("t5p-finisher.manual.v1.rescored", "proposed", "manual finisher"),
               ("t5p-finisher.auto.v1.rescored", "proposed", "auto finisher")]


def prompt_sources() -> list[Saved]:
    out = []
    for stem, system, label in PROMPT_RUNS:
        p = ROOT / "results" / "t5" / "prompts" / f"{stem}.json"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        cells, n = {}, {}
        for rec in data:
            if isinstance(rec, dict) and "case_id" in rec:
                n[rec["case_id"]] = n.get(rec["case_id"], 0) + 1
                cells[(system, f"{rec['case_id']} @ trial {rec.get('trial') or n[rec['case_id']]}")] = Cell(rec)
        if cells:
            out.append(Saved(f"prompt:{stem}", f"Task 5 prompt · {LABELS[system].split(' (')[0]} · {label}",
                             f"Frozen stress cases X1/X2, 3 trials each (results/t5/prompts/{stem}.json).", cells))
    return out


def saved_sources() -> list[Saved]:
    """Every saved benchmark source, newest UI batch first, the official matrix always listed."""
    out: list[Saved] = []
    if BATCHES.exists():
        for d in sorted((x for x in BATCHES.iterdir() if x.is_dir()), reverse=True):
            cells = load_dir(d, {s: s for s in SYSTEMS})
            if not cells:
                continue
            man = {}
            try:
                man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
            out.append(Saved(f"batch:{d.name}", f"UI batch {man.get('created', d.name)}",
                             f"{len(cells)} runs · retries: {man.get('retry_rule', 'unknown')}", cells))
    legacy = UI / "all"
    if legacy.exists():
        cells = load_dir(legacy, {"agent": "proposed", "baseline": "baseline"})
        if cells:
            out.append(Saved("legacy:all", "All-case run, 24 Dec (keys 1 and 2)",
                             "14 cases x 2 systems through the UI path; one retry after a Gemini 503 outage.", cells))
    off = official()
    if off:
        out.append(off)
    rep = repeats()
    if rep:
        out.append(rep)
    out += prompt_sources()
    singles = sorted(UI.glob("bench-*.json"), reverse=True) if UI.exists() else []
    if singles:
        cells = {}
        for p in singles:
            rec = _read(p)
            if rec and "case_id" in rec:
                cells.setdefault(("proposed" if _adapter_of(rec) != "baseline" else "baseline",
                                  f"{rec['case_id']} @ {p.stem.split('-')[-1]}"), Cell(rec))
        if cells:
            out.append(Saved("singles", "Single-case UI runs", f"{len(cells)} runs started from this page", cells))
    return out


def _adapter_of(rec: dict) -> str:
    run_dir = str((rec.get("result") or {}).get("run_dir") or "")
    return "baseline" if "baseline" in run_dir.replace("\\", "/").split("/") else "proposed"
