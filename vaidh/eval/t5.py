"""Task 5 evaluator side: check universes and regression accounting over checker result files.

Reads expected.json ONLY for the list of check PATHS per case (never values) so that passing checks can be
counted; nothing here is passed to the agent or to the optimiser except pass counts and failed paths.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .. import config

COMMON = config.DATA / "common"
GENERIC = ["missing:state", "missing:facts", "missing:evidence_ids", "missing:trace", "missing:usage",
           "trace.empty", "policy_violations", "usage.model_calls", "usage.tool_calls"]


def universe(expected_file: Path = COMMON / "expected.json") -> dict[str, Counter]:
    """case id -> Counter of check paths (case checks + the checker's generic checks)."""
    exp = json.loads(Path(expected_file).read_text(encoding="utf-8"))
    out = {}
    for cid, checks in exp.items():
        c = Counter(x["path"] for x in checks)
        for g in GENERIC:
            c[g] += 0 if g in c else 1
        out[cid] = c
    return out


def passing(records: list[dict], uni: dict[str, Counter]) -> dict[str, Counter]:
    """case id -> Counter of passing check paths (an errored/timed-out run passes nothing)."""
    out = {}
    for r in records:
        u = uni[r["case_id"]]
        if "error" in r and "failed_checks" not in r:
            out[r["case_id"]] = Counter()
            continue
        failed = Counter(r.get("failed_checks", []))
        out[r["case_id"]] = Counter({p: max(0, n - failed.get(p, 0)) for p, n in u.items()})
    return out


def compare(before: dict[str, Counter], after: dict[str, Counter]) -> dict:
    prev = sum(sum(c.values()) for c in before.values())
    now = sum(sum(c.values()) for c in after.values())
    lost = []
    for cid, c in before.items():
        for p, n in c.items():
            d = n - after.get(cid, Counter()).get(p, 0)
            if d > 0:
                lost.append(f"{cid}:{p}" + (f" x{d}" if d > 1 else ""))
    gained = []
    for cid, c in after.items():
        for p, n in c.items():
            d = n - before.get(cid, Counter()).get(p, 0)
            if d > 0:
                gained.append(f"{cid}:{p}")
    nlost = sum(int(x.split(" x")[1]) if " x" in x else 1 for x in lost)
    return {"passing_before": prev, "passing_after": now, "regressions": lost, "regression_count": nlost,
            "regression_rate": round(nlost / prev, 3) if prev else None, "gained": gained}


def case_pass(records: list[dict]) -> dict[str, bool]:
    return {r["case_id"]: bool(r.get("passed")) for r in records}
