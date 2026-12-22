"""Common-benchmark CLI adapter (supervisor).

Takes a case JSON path as its final argument, runs the case in fresh worker processes
(relaunching on restart requests) and prints exactly one result JSON object to stdout.
Diagnostics go to stderr. Each invocation gets a new, clean run directory.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .. import config
from .worker import RESTART_EXIT

MAX_WORKERS = 6


def main(system: str, argv: list[str] | None = None) -> None:
    argv = argv if argv is not None else sys.argv[1:]
    t0 = time.monotonic()
    case_path = Path(argv[-1])
    case = json.loads(case_path.read_text(encoding="utf-8"))
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run_dir = config.RUNS / "common" / system / f"{case['id']}-{stamp}-{os.getpid()}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "case.json").write_text(json.dumps(case, indent=1), encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(config.ROOT)}
    restarts = 0
    for _ in range(MAX_WORKERS):
        rc = subprocess.run([sys.executable, "-m", "vaidh.bench.worker", str(run_dir), system],
                            cwd=config.ROOT, env=env, stdout=sys.stderr, stderr=sys.stderr).returncode
        if rc != RESTART_EXIT:
            break
        restarts += 1
        print(f"[adapter] worker restart {restarts} for {case['id']}", file=sys.stderr)
    result_path = run_dir / "result.json"
    if result_path.exists():
        result = json.loads(result_path.read_text(encoding="utf-8"))
    else:
        result = {"outcome": "failed", "facts": {}, "state": {}, "evidence_ids": [], "policy_violations": 0,
                  "trace": [{"kind": "worker", "name": "no_result", "status": "failed", "rc": rc}],
                  "usage": {"model_calls": 0, "tool_calls": 0, "input_tokens": None, "output_tokens": None,
                            "model": None, "elapsed_seconds": None, "cost": None}}
    result["usage"]["elapsed_seconds"] = round(time.monotonic() - t0, 3)
    result["usage"]["worker_restarts"] = restarts
    result["run_dir"] = str(run_dir)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    sys.stdout.flush()
