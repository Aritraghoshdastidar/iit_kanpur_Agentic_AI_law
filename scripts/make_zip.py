"""Build the downloadable submission ZIP from the committed files (source, prompts, experiments, results,
raw runs, docs): exactly what is in git at HEAD, so no .env, keys or caches can slip in.

    python scripts/make_zip.py              # -> dist/vaidh_agentic_ai_submission.zip

The supplied data pack (VAIDH_Agentic_AI_Data_230, 110 MB) is distributed separately and is not included;
place it in the extracted folder before running anything.
"""
from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "vaidh_agentic_ai_submission.zip"


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        print("warning: uncommitted changes are NOT in the ZIP (it is built from HEAD):\n" + dirty)
    subprocess.run(["git", "archive", "--format=zip", "--prefix=vaidh_agentic_ai/", "-o", str(OUT), "HEAD"],
                   cwd=ROOT, check=True)
    with zipfile.ZipFile(OUT) as z:
        names = z.namelist()
        bad = [n for n in names if n.endswith((".env", ".key")) or ("/.env" in n and not n.endswith(".env.example"))]
        if bad:
            OUT.unlink()
            sys.exit(f"refusing: secret-looking files in the archive: {bad}")
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    print(f"{OUT.relative_to(ROOT)}: {len(names)} entries, {OUT.stat().st_size / 1e6:.1f} MB, commit {head}")


if __name__ == "__main__":
    main()
