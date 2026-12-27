"""Build the downloadable submission ZIP from the committed files (source, prompts, experiments, results,
raw runs, docs): exactly what is in git at HEAD, so no .env, keys or caches can slip in.

    python scripts/make_zip.py              # -> dist/vaidh_agentic_ai_submission.zip
    python scripts/make_zip.py --add "path/to/demo.mp4=video/demo.mp4"   # also add a file that is not in git
                                            # (for example the demo video); media is stored uncompressed
    python scripts/make_zip.py --add VAIDH_Agentic_AI_Data_230           # a folder is added recursively

The supplied data pack (VAIDH_Agentic_AI_Data_230, 110 MB) is not in git; add it with --add so the extracted
folder runs as is, or place it in the extracted folder before running anything.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "vaidh_agentic_ai_submission.zip"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--add", action="append", default=[], metavar="SRC=NAME",
                    help="add a file that is not in git, at vaidh_agentic_ai/NAME in the archive")
    a = ap.parse_args()
    extra = []
    for item in a.add:
        src, _, name = item.partition("=")
        src = Path(src)
        base = "vaidh_agentic_ai/" + (name or src.name).strip("/")
        if src.is_dir():
            files = [(f, base + "/" + f.relative_to(src).as_posix()) for f in sorted(src.rglob("*"))
                     if f.is_file() and "__pycache__" not in f.parts]
        elif src.is_file():
            files = [(src, base)]
        else:
            sys.exit(f"--add: not found: {src}")
        for f, _ in files:
            if f.name.endswith((".env", ".key")) or f.name.startswith(".env"):
                sys.exit(f"--add: refusing a secret-looking file: {f}")
        extra.extend(files)
    OUT.parent.mkdir(exist_ok=True)
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        print("warning: uncommitted changes are NOT in the ZIP (it is built from HEAD):\n" + dirty)
    subprocess.run(["git", "archive", "--format=zip", "--prefix=vaidh_agentic_ai/", "-o", str(OUT), "HEAD"],
                   cwd=ROOT, check=True)
    if extra:
        with zipfile.ZipFile(OUT, "a") as z:
            for src, name in extra:
                media = src.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm", ".zip", ".png", ".jpg", ".pdf")
                z.write(src, name, compress_type=zipfile.ZIP_STORED if media else zipfile.ZIP_DEFLATED)
            done = {}
            for src, name in extra:
                top = name.split("/")[1]
                done[top] = done.get(top, 0) + src.stat().st_size
            for top, size in done.items():
                print(f"added {top} ({size / 1e6:.1f} MB)")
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
