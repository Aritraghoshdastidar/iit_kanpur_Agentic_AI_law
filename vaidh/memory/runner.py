"""Task 2 runner: one strategy over the fixed schedule, one fresh worker process per step.

Usage: python -m vaidh.memory.runner --strategy versioned --run-dir runs/t2/dev-versioned
       [--t1-run runs/story/t1g1-adaptive_coverage] [--budget 1500] [--steps H1 H2 ...]
Model configuration comes from the environment (VAIDH_PROVIDER / VAIDH_MODEL) and is recorded.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .. import config
from .sessions import build_sessions
from .strategies import STRATEGIES
from .worker import LABELS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", choices=list(STRATEGIES), required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--t1-run", default="runs/story/t1g1-adaptive_coverage")
    ap.add_argument("--budget", type=int, default=1000)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--steps", nargs="*")
    a = ap.parse_args()
    run_dir = (config.ROOT / a.run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    if not (run_dir / "sessions.json").exists():
        sessions = build_sessions(config.ROOT / a.t1_run)
        (run_dir / "sessions.json").write_text(json.dumps(sessions, ensure_ascii=False, indent=1), encoding="utf-8")
    cfg = {"strategy": a.strategy, "budget_tokens": a.budget, "temperature": a.temperature,
           "provider": config.env("VAIDH_PROVIDER"), "model": config.env("VAIDH_MODEL"),
           "t1_run": a.t1_run, "schedule": labels["schedule"]}
    (run_dir / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(config.ROOT)}
    for step in a.steps or labels["schedule"]:
        rc = subprocess.run([sys.executable, "-m", "vaidh.memory.worker", str(run_dir), a.strategy, step],
                            cwd=config.ROOT, env=env).returncode
        print(f"[t2] {a.strategy} {step} rc={rc}", file=sys.stderr)
        if rc != 0:
            print(json.dumps({"status": "failed", "step": step, "run_dir": str(run_dir)}))
            sys.exit(1)
    print(json.dumps({"status": "done", "run_dir": str(run_dir)}))


if __name__ == "__main__":
    main()
