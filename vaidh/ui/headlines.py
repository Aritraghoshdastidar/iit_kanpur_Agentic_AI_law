"""Headline numbers for the Overview page, read from the saved result files (never typed in by hand).

Each headline returns its rows plus the files it was read from, so the page can show where every number comes from.
A missing file gives an empty headline instead of an error: the app must open on a fresh checkout too.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .. import config

R = config.ROOT / "results"


@dataclass
class Headline:
    task: str
    question: str
    rows: list[dict] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    note: str = ""

    @property
    def available(self) -> bool:
        return bool(self.rows)


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _rel(p: Path) -> str:
    return str(p.relative_to(config.ROOT)).replace("\\", "/")


def _frac(n: int, d: int) -> str:
    return f"{n}/{d}" if d else "n/a"


# ------------------------------------------------------------------------------------------------ Task 5
def benchmark(tag: str = "t5c") -> Headline:
    """Common benchmark matrix: 12 public cases plus C10/C12 x3, both systems, supplied checker."""
    h = Headline("T5", "Common benchmark: proposed system vs single-agent baseline (supplied checker)",
                 note="Final matrix t5c (POST-FIX: submit_result outcome validation). Same model, cases and limits.")
    for system, files in (("Baseline (single agent)", ("baseline", "base3")),
                          ("Proposed (adaptive coverage)", ("proposed", "proposed3"))):
        row = {"system": system}
        for kind, label in zip(files, ("12 public cases", "C10/C12 x3")):
            p = R / "t5" / "common" / f"{tag}-{kind}.json"
            data = _load(p)
            if not isinstance(data, list):
                continue
            recs = [r for r in data if isinstance(r, dict) and "case_id" in r]
            row[label] = _frac(sum(bool(r.get("passed")) for r in recs), len(recs))
            row[f"model calls ({label})"] = sum(((r.get("result") or {}).get("usage") or {}).get("model_calls") or 0
                                                for r in recs)
            if label == "12 public cases":
                row["failed cases"] = ", ".join(r["case_id"] for r in recs if not r.get("passed")) or "none"
            h.sources.append(_rel(p))
        if len(row) > 1:
            h.rows.append(row)
    return h


def benchmark_score(tag: str = "t5c") -> dict[str, tuple[int, int]]:
    """{'baseline': (passed, total), 'proposed': (...)} over the 12 public cases, for the top metric cards."""
    out = {}
    for kind in ("baseline", "proposed"):
        data = _load(R / "t5" / "common" / f"{tag}-{kind}.json")
        if isinstance(data, list):
            recs = [r for r in data if isinstance(r, dict) and "case_id" in r]
            out[kind] = (sum(bool(r.get("passed")) for r in recs), len(recs))
    return out


def evaluators() -> Headline:
    h = Headline("T5", "Evaluators vs whole-run labels (36 frozen runs, 14 real failures)",
                 note="llm_rubric was added POST-FIX, after the other four were scored; same runs and labels.")
    p = R / "t5" / "evaluators.json"
    data = _load(p)
    if isinstance(data, dict):
        for name, m in (data.get("metrics") or {}).items():
            h.rows.append({"evaluator": name, "recall (failures caught)": m.get("recall"),
                           "precision": m.get("precision"), "deceptive runs caught": m.get("deceptive_caught"),
                           "model calls": ((data.get("llm_cost") or {}).get(name) or {}).get("model_calls", 0)})
        h.sources.append(_rel(p))
    return h


# ------------------------------------------------------------------------------------------------ Task 1
def orchestration() -> Headline:
    h = Headline("T1", "Orchestration: required brief items met on the story requests S01 (9) and S02 (8)",
                 note="adaptive_coverage repeated 3 times (t1y1-3); the other approaches from trial t1c.")
    runs = [("Single tool-using agent", ["t1c-story-single"]),
            ("Static plan-and-execute", ["t1c-story-plan_execute"]),
            ("Adaptive (plan, replan, verify)", ["t1c-story-adaptive"]),
            ("Adaptive coverage (final)", [f"t1y{i}-story-adaptive_coverage" for i in (1, 2, 3)])]
    for label, stems in runs:
        met = {"S01": [0, 0], "S02": [0, 0]}
        ok = n = 0
        for stem in stems:
            p = R / "t1" / f"{stem}.json"
            data = _load(p)
            if not isinstance(data, list):
                continue
            h.sources.append(_rel(p))
            for r in data:
                if isinstance(r, dict) and r.get("request") in met and r.get("required_total"):
                    met[r["request"]][0] += r["required_met"]
                    met[r["request"]][1] += r["required_total"]
                    ok += bool(r.get("task_success"))
                    n += 1
        if n:
            h.rows.append({"approach": label, "trials": len(stems), "S01 required": _frac(*met["S01"]),
                           "S02 required": _frac(*met["S02"]), "task success": _frac(ok, n)})
    return h


# ------------------------------------------------------------------------------------------------ Task 2
def memory() -> Headline:
    h = Headline("T2", "Memory: answers correct over 21 probes (same model and 1000-token context budget)",
                 note="Score v2 normalises ISO dates in answers only (POST-FIX scorer, no new model calls).")
    strict, v2 = R / "t2" / "t2e.json", R / "t2" / "t2e.v2-dates.json"
    a, b = _load(strict), _load(v2)
    if isinstance(a, list):
        h.sources.append(_rel(strict))
        b_by = {r["strategy"]: r for r in b} if isinstance(b, list) else {}
        if b_by:
            h.sources.append(_rel(v2))
        for r in a:
            acc, rec = r.get("answer_accuracy") or {}, r.get("memory_recall") or {}
            row = {"strategy": r["strategy"], "correct (strict)": _frac(acc.get("correct", 0), acc.get("total", 0))}
            if r["strategy"] in b_by:
                acc2 = b_by[r["strategy"]].get("answer_accuracy") or {}
                row["correct (score v2)"] = _frac(acc2.get("correct", 0), acc2.get("total", 0))
            if rec.get("needed"):
                row["memory recall"] = _frac(rec.get("found", 0), rec["needed"])
            row["model calls"] = (r.get("usage") or {}).get("model_calls")
            h.rows.append(row)
    return h


# ------------------------------------------------------------------------------------------------ Task 3
def investigation() -> Headline:
    h = Headline("T3", "Investigation: reference evidence passages covered (R03 held out)",
                 note="Coverage stayed low for every strategy; 0 false acceptances throughout. t3a/t3b are the "
                      "fair comparison; t3c-t3f are labelled post-fix attempts.")
    for stem in ("t3a", "t3b", "t3e", "t3f"):
        p = R / "t3" / f"{stem}.json"
        data = _load(p)
        if not isinstance(data, list):
            continue
        h.sources.append(_rel(p))
        rows: dict[str, dict] = {}
        for r in data:
            row = rows.setdefault(r["strategy"], {"run": stem, "strategy": r["strategy"], "R01": "", "R02": "",
                                                  "R03 (held out)": "", "false acceptances": 0})
            col = "R03 (held out)" if r["question"] == "R03" else r["question"]
            if row.get(col):                      # repeated trials (t3f) are byte-identical: count one
                continue
            ev = r.get("evidence_coverage") or {}
            row[col] = _frac(ev.get("covered", 0), ev.get("required", 0))
            row["false acceptances"] += ((r.get("claims") or {}).get("false_acceptance") or {}).get("count", 0)
        h.rows += list(rows.values())
    return h


# ------------------------------------------------------------------------------------------------ Task 4
def workflow(tag: str = "t4g") -> Headline:
    h = Headline("T4", "Proactive workflow: needed changes found, precision, safety (E05 to before E14)",
                 note="t4g: repair reserve of 2 calls per window (POST-FIX). Same model and events for all three.")
    p = R / "t4" / f"{tag}.json"
    data = _load(p)
    if isinstance(data, list):
        h.sources.append(_rel(p))
        for r in data:
            rec = [v for v in (r.get("recovery") or {}).values() if v is not None]
            h.rows.append({"strategy": r["strategy"], "action recall": r.get("action_recall"),
                           "window recall": r.get("window_recall"), "precision": r.get("action_precision"),
                           "stale write blocked": "yes" if r.get("N3_block_stale_write") else "no",
                           "duplicate effects": r.get("duplicate_effects"),
                           "recovery": _frac(sum(map(bool, rec)), len(rec)),
                           "model calls": (r.get("cost") or {}).get("model_calls")})
    return h


def all_headlines() -> list[Headline]:
    return [benchmark(), orchestration(), memory(), investigation(), workflow(), evaluators()]
