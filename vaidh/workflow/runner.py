"""Task 4 supervisor: replays the event stream from the frozen seed, launches one worker process per unit,
applies restart events and relaunches. Keeps the cursor and fault controls outside every worker.

Usage: python -m vaidh.workflow.runner --strategy adaptive --run-dir runs/t4/dev-adaptive
       [--seed experiments/t4/seed] [--stop-before E14] [--no-custom]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .. import config
from ..story.workspace import StoryState
from .engine import Engine, load_seed
from .worker import RESTART_EXIT

MAX_RESUMES = 2


def _state(run_dir: Path):
    st = StoryState(run_dir)
    return st, Engine(st, use_custom=st.controls.data.get("use_custom", True))


def _assign_uids(eng: Engine) -> None:
    n = eng.c.setdefault("next_uid", 1)
    for u in eng.c["pending_units"]:
        if "uid" not in u:
            u["uid"] = f"U{n}"
            n += 1
    eng.c["next_uid"] = n
    eng.st.save()


def supervise(run_dir: Path, strategy: str, seed: Path, stop_before: str, use_custom: bool) -> dict:
    if not (run_dir / "sandbox.json").exists():
        load_seed(run_dir, seed)
        st = StoryState(run_dir)
        st.controls.data["use_custom"] = use_custom
        st.controls.data["strategy"] = strategy
        st.save()
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(config.ROOT)}
    status, workers = "complete", []
    while True:
        st, eng = _state(run_dir)
        _assign_uids(eng)
        if eng.c["pending_units"]:
            unit = eng.c["pending_units"][0]
            rc = subprocess.run([sys.executable, "-m", "vaidh.workflow.worker", str(run_dir), strategy, unit["uid"]],
                                cwd=config.ROOT, env=env).returncode
            workers.append({"unit": unit["uid"], "event_id": unit["event_id"], "rc": rc})
            st, eng = _state(run_dir)
            cur = next((u for u in eng.c["pending_units"] if u["uid"] == unit["uid"]), None)
            if eng.c.get("restart_required"):
                ev_id = eng.c["restart_required"]
                eng.apply_restart(ev_id)                            # real restart: the old process has exited
                st.tracer.emit("event", "worker_relaunch", restart_event=ev_id, unit=unit["uid"])
                if cur is not None and cur.get("resumes", 0) < MAX_RESUMES:
                    cur["resumed"], cur["resumes"] = True, cur.get("resumes", 0) + 1   # resume interrupted work
                    st.save()
                    continue
            if cur is not None:
                eng.c["pending_units"].remove(cur)
                st.save()
            _snapshot(run_dir, f"after-{unit['uid']}-{unit['event_id']}")
            continue
        ev = eng.current()
        if ev is None:
            break
        if ev["event_id"] == stop_before:
            status = f"stopped_before_{stop_before}"
            break
        if not eng.trigger_ok(ev):
            status = f"trigger_not_reached:{ev['event_id']}:{ev['trigger']['type']}"
            st.tracer.emit("event", "trigger_not_reached", status="unfinished", event=ev["event_id"],
                           trigger=ev["trigger"])
            break
        eng.apply(ev)
    st, eng = _state(run_dir)
    st.tracer.emit("event", "replay_paused", status=status, cursor=eng.cursor, workers=workers)
    _snapshot(run_dir, "final")
    return {"status": status, "run_dir": str(run_dir), "workers": workers}


def _snapshot(run_dir: Path, name: str) -> None:
    d = run_dir / "snapshots"
    d.mkdir(exist_ok=True)
    shutil.copy(run_dir / "sandbox.json", d / f"{name}.json")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", choices=["reactive", "proactive", "adaptive"], required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--seed", default="experiments/t4/seed")
    ap.add_argument("--stop-before", default="E14")
    ap.add_argument("--no-custom", action="store_true")
    a = ap.parse_args()
    out = supervise(config.ROOT / a.run_dir, a.strategy, config.ROOT / a.seed, a.stop_before, not a.no_custom)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
