"""End-to-end smoke test with the scripted (deterministic, offline) model: no API key, no network.

    python scripts/smoke_offline.py                  # about 10 s
    python scripts/smoke_offline.py --with-research  # adds a Task 3 run; the first time it loads the
                                                     # BAAI/bge-m3 query encoder (about 2.3 GB download)

It exercises the real pipelines (real worker processes, restarts, approvals, memory store, the supplied
checker) with a scripted model in place of Gemini, so it proves the code runs on your machine. It does not
reproduce the graded scores: those come from the live model and are checked by scripts/verify_offline.py.
Everything is written to a temporary folder (or --out); the committed runs/ and results/ are not touched.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("VAIDH_DATA", ROOT / "VAIDH_Agentic_AI_Data_230"))


def run(name: str, cmd: list[str], env: dict, cwd: Path, expect) -> bool:
    t = time.time()
    p = subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    ok = p.returncode == 0 and expect(p.stdout)
    last = (p.stdout.strip().splitlines() or [p.stderr.strip()[-300:]])[-1]
    print(f"{'PASS' if ok else 'FAIL'}  {name:34} {time.time() - t:5.1f} s  {last[:150]}")
    if not ok and p.stderr:
        print("      " + p.stderr.strip()[-600:].replace("\n", "\n      "))
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="keep the smoke runs here instead of a temporary folder")
    ap.add_argument("--with-research", action="store_true")
    a = ap.parse_args()
    if not (DATA / "common" / "check.py").exists():
        sys.exit(f"Data pack not found at {DATA}. Place VAIDH_Agentic_AI_Data_230 in the repository root or set VAIDH_DATA.")
    tmpobj = None if a.out else tempfile.TemporaryDirectory(prefix="vaidh-smoke-")
    out = Path(a.out or tmpobj.name).resolve()
    out.mkdir(parents=True, exist_ok=True)
    base = dict(os.environ, PYTHONUTF8="1", VAIDH_PROVIDER="scripted", VAIDH_LLM_CACHE="off",
                VAIDH_RUNS=str(out / "runs"), HF_HUB_DISABLE_SYMLINKS_WARNING="1",
                PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    py = sys.executable
    js = lambda s: json.loads(s.strip().splitlines()[-1])
    results = [
        run("T4 workflow (adaptive, restarts)",
            [py, "-m", "vaidh.workflow.runner", "--strategy", "adaptive", "--run-dir", str(out / "t4-adaptive")],
            dict(base, VAIDH_SCRIPT="tests.scripted_workflow:policy"), ROOT,
            lambda s: js(s)["status"] == "stopped_before_E14"),
        run("T2 memory (versioned, 12 processes)",
            [py, "-m", "vaidh.memory.runner", "--strategy", "versioned", "--run-dir", str(out / "t2-versioned")],
            dict(base, VAIDH_SCRIPT="tests.scripted_memory:policy"), ROOT, lambda s: js(s)["status"] == "done"),
        run("Common benchmark C10 via check.py",
            [py, "check.py", "--only", "C10", "--output", str(out / "c10.json"), "--agent", py,
             str(ROOT / "baseline.py")],
            dict(base, VAIDH_SCRIPT="tests.scripted_policies:reminder_once"), DATA / "common",
            lambda s: "C10 1 PASS" in s),
    ]
    if a.with_research:
        results.append(run("T3 investigation (R01)",
                           [py, "-m", "vaidh.research.runner", "--strategy", "retrieve_read_metadata", "--question",
                            "R01", "--run-dir", str(out / "t3-R01")],
                           dict(base, VAIDH_SCRIPT="tests.scripted_research:policy"), ROOT,
                           lambda s: js(s).get("saved") is True))
    print(f"\n{sum(results)}/{len(results)} passed" + (f"; runs kept in {out}" if a.out else ""))
    if tmpobj:
        tmpobj.cleanup()
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
