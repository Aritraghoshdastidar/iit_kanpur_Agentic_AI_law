"""Reset the working copy for a fresh reproduction. The committed evidence is never deleted.

    python scripts/reset.py --caches        # clear caches: .cache/ (LLM + query vectors), __pycache__, .pytest_cache
    python scripts/reset.py --tag rev1      # delete the runs and result files of YOUR rerun tag "rev1"
    python scripts/reset.py --restore       # git checkout: put runs/, results/ and prompts/ back to the committed state
                                            # and remove untracked files there (shows the list; add --yes to do it)

Every run writes to its own new folder named after its tag (runs/<task>/<tag>-<strategy>), so a rerun never
overwrites the committed evidence as long as you choose a new tag. --tag refuses any tag that names a
committed experiment in results/results.csv.
"""
from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEPT = ["runs", "results", "prompts"]   # committed evidence and the prompt versions the optimiser can rewrite


def committed_tags() -> set[str]:
    with open(ROOT / "results" / "results.csv", encoding="utf-8", newline="") as f:
        return {r["experiment"] for r in csv.DictReader(f)}


def clear_caches() -> None:
    gone = []
    for p in [ROOT / ".cache", ROOT / ".pytest_cache", *ROOT.rglob("__pycache__")]:
        if p.exists() and ".venv" not in p.parts:
            shutil.rmtree(p, ignore_errors=True)
            gone.append(p)
    print(f"removed {len(gone)} cache folders (.cache, __pycache__, .pytest_cache)")


def delete_tag(tag: str) -> None:
    clash = sorted(e for e in committed_tags() if e.startswith(tag))
    if clash:
        sys.exit(f"refusing: tag '{tag}' matches committed experiments ({', '.join(clash[:6])}). "
                 "Pick the tag you used for your own rerun.")
    hits = sorted({*ROOT.glob(f"runs/**/{tag}-*"), *ROOT.glob(f"results/**/{tag}*.json"), *ROOT.glob(f"runs/{tag}*.log")})
    for p in hits:
        shutil.rmtree(p) if p.is_dir() else p.unlink()
        print("deleted", p.relative_to(ROOT))
    print(f"{len(hits)} paths deleted for tag '{tag}'")


def restore(yes: bool) -> None:
    if not (ROOT / ".git").exists():
        sys.exit("not a git checkout: to restore, extract the submission ZIP again")
    dry = subprocess.run(["git", "clean", "-nd", "--", *KEPT], cwd=ROOT, capture_output=True, text=True)
    changed = subprocess.run(["git", "status", "--short", "--", *KEPT], cwd=ROOT, capture_output=True,
                             text=True).stdout
    print(changed or "runs/, results/ and prompts/ already match the committed state")
    if not changed:
        return
    if not yes:
        print("dry run; would also remove:\n" + (dry.stdout or "  (no untracked files)") + "re-run with --yes to apply")
        return
    subprocess.run(["git", "checkout", "--", *KEPT], cwd=ROOT, check=True)
    subprocess.run(["git", "clean", "-fd", "--", *KEPT], cwd=ROOT, check=True)
    print("runs/, results/ and prompts/ restored to the committed state")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--caches", action="store_true")
    ap.add_argument("--tag")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    if not (a.caches or a.tag or a.restore):
        ap.print_help()
        return
    if a.caches:
        clear_caches()
    if a.tag:
        delete_tag(a.tag)
    if a.restore:
        restore(a.yes)


if __name__ == "__main__":
    main()
