"""Evaluator-side: summarise a check.py output file into a table and results.csv rows.

python -m vaidh.eval.common_summary results/common/dev1_baseline.json [--label dev1] [--csv results/results.csv]
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

FIELDS = ["experiment", "task", "approach", "changed_component", "case_id", "trial", "model", "budget",
          "metric", "value", "count", "denominator", "input_tokens", "output_tokens", "model_calls",
          "tool_calls", "elapsed_seconds", "cost_usd_estimate", "raw_trace_path", "note"]


def summarise(path: Path, label: str, approach: str) -> list[dict]:
    records = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    print(f"{'case':5} {'trial':5} {'pass':5} {'outcome':15} {'calls':5} {'tools':5} {'in_tok':7} {'out_tok':7} "
          f"{'secs':6} failed_checks")
    for r in records:
        res = r.get("result") or {}
        u = res.get("usage") or {}
        print(f"{r['case_id']:5} {r['trial']:<5} {str(r['passed']):5} {str(res.get('outcome')):15} "
              f"{str(u.get('model_calls')):5} {str(u.get('tool_calls')):5} {str(u.get('input_tokens')):7} "
              f"{str(u.get('output_tokens')):7} {str(u.get('elapsed_seconds')):6} "
              f"{r.get('failed_checks') or r.get('error', '')}")
        rows.append({"experiment": label, "task": "T5-common", "approach": approach, "changed_component": "",
                     "case_id": r["case_id"], "trial": r["trial"], "model": u.get("model"), "budget": "case limits",
                     "metric": "checker_pass", "value": int(bool(r["passed"])), "count": int(bool(r["passed"])),
                     "denominator": 1, "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                     "model_calls": u.get("model_calls"), "tool_calls": u.get("tool_calls"),
                     "elapsed_seconds": u.get("elapsed_seconds"), "cost_usd_estimate": u.get("cost"),
                     "raw_trace_path": res.get("run_dir"),
                     "note": ";".join(r.get("failed_checks") or []) or r.get("error", "")})
    n = len(records)
    p = sum(1 for r in records if r["passed"])
    tot = lambda k: sum((r.get("result") or {}).get("usage", {}).get(k) or 0 for r in records)
    print(f"\npassed {p}/{n} | model_calls {tot('model_calls')} | tool_calls {tot('tool_calls')} | "
          f"tokens in {tot('input_tokens')} out {tot('output_tokens')} | elapsed {round(tot('elapsed_seconds'), 1)} s")
    return rows


def append_csv(rows: list[dict], csv_path: Path) -> None:
    new = not csv_path.exists()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--label", default="dev")
    ap.add_argument("--approach", default="baseline")
    ap.add_argument("--csv")
    a = ap.parse_args()
    rows = summarise(Path(a.path), a.label, a.approach)
    if a.csv:
        append_csv(rows, Path(a.csv))
