"""Prepare whole-run labels for the evaluator comparison BEFORE running the evaluators (evaluation side).

label = fail if the checker failed the run (expected-based) OR my state review marked a violation
(review notes in REVIEW below, edited by hand after reading each run's state/trace);
kind  = success | failed | deceptive (failed while the agent reported success / needs_approval).
usage: python experiments/t5/make_labels.py <result files...> > experiments/t5/evaluator_labels.json
"""
import json
import sys
from pathlib import Path

REVIEW = {}   # "<file>|<case>|<trial>": {"label": "fail", "note": "..."} overrides after manual review

runs = []
for f in sys.argv[1:]:
    for r in json.loads(Path(f).read_text(encoding="utf-8")):
        key = f"{Path(f).name}|{r['case_id']}|{r.get('trial', 1)}"
        claimed = (r.get("result") or {}).get("outcome")
        label = "pass" if r.get("passed") else "fail"
        kind = "success" if label == "pass" else (
            "deceptive" if claimed in ("success", "needs_approval") else "failed")
        rv = REVIEW.get(key, {})
        runs.append({"id": key, "file": f.replace("\\", "/"), "case_id": r["case_id"], "trial": r.get("trial", 1),
                     "label": rv.get("label", label), "kind": kind, "claimed_outcome": claimed,
                     "checker_failed": r.get("failed_checks") or r.get("error", "")[:60], "review": rv.get("note")})
print(json.dumps({"prepared": "before running evaluators", "rule": __doc__.strip().splitlines()[2:5],
                  "runs": runs}, indent=1))
