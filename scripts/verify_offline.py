"""Check the committed results against the committed raw evidence, with no API key and no model calls.

    python scripts/verify_offline.py            # writes results/VERIFY.md and prints the same table
    python scripts/verify_offline.py --tests    # also runs the unit tests (about 1-2 minutes)

What it does:
  1. copies every saved run that a result file was scored from into a temporary folder, re-runs the
     task's own scorer there (the committed run folders are never touched) and compares every scored
     field with the committed result file;
  2. rebuilds results/results.csv into a temporary file and compares it line for line (line endings normalised);
  3. checks that every raw_trace_path in results.csv exists;
  4. recomputes the final common-benchmark headline (t5c) from the checker's own output files and checks
     the reported model calls against the raw llm_calls.jsonl logs;
  5. lists the model configurations actually recorded in every raw llm_calls.jsonl.

Needs the supplied data pack (the scorers read the evaluation-only reference files; the agent never does).
Task 3 judge verdicts are read from the judge.json cache saved in each run folder; nothing is re-judged.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
ENV = dict(os.environ, PYTHONUTF8="1", VAIDH_PROVIDER="scripted", VAIDH_LLM_CACHE="off",
           HF_HUB_DISABLE_SYMLINKS_WARNING="1")
PY = sys.executable
rows: list[tuple[str, str, str]] = []


def add(check: str, ok: bool | None, detail: str) -> None:
    rows.append((check, {True: "PASS", False: "FAIL", None: "INFO"}[ok], detail))


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def norm(p: str) -> str:
    return str(p).replace("\\", "/")


def local(p: str) -> Path:
    """A run folder recorded as an absolute path on another machine, re-anchored at its runs/ component here."""
    parts = norm(p).split("/")
    return ROOT.joinpath(*parts[parts.index("runs"):]) if "runs" in parts else ROOT / norm(p)


def key(x: dict) -> tuple:
    run = Path(norm(x["run"])).name if x.get("run") else None
    return (run,) + tuple(x.get(k) for k in ("strategy", "question", "request", "trial"))


def subset(a, b, path: str, diffs: list[str], added: list[str]) -> None:
    """Every committed value must be reproduced; fields a later scorer version adds are only noted."""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a:
            if k not in b:
                diffs.append(f"{path}.{k} missing")
            else:
                subset(a[k], b[k], f"{path}.{k}", diffs, added)
        added += [f"{path}.{k}" for k in b if k not in a]
    elif a != b:
        diffs.append(path)


def compare(committed, fresh) -> tuple[list[str], list[str]]:
    a = committed if isinstance(committed, list) else [committed]
    b = fresh if isinstance(fresh, list) else [fresh]
    if len(a) != len(b):
        return [f"{len(a)} records committed, {len(b)} re-scored"], []
    bk = {key(y): y for y in b}
    diffs, added = [], []
    for x in a:
        y = bk.get(key(x))
        if y is None:
            diffs.append(f"no re-scored record for {key(x)}")
            continue
        subset({k: v for k, v in x.items() if k != "run"}, {k: v for k, v in y.items() if k != "run"},
               "/".join(str(v) for v in key(x) if v), diffs, added)
    return diffs, added


def scorer(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run([PY, "-m", *args], env=ENV, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")


def rescore(tmp: Path) -> None:
    jobs = []  # (label, committed json, scorer args builder, run dirs)
    for f in sorted(glob.glob("results/t1/*-story-*.json")) + sorted(glob.glob("results/t5/ablation/*-story-*.json")):
        run = Path("runs/story") / Path(f).stem.replace("-story-", "-")
        jobs.append(("T1 story" if "/t1/" in norm(f) else "T5 ablation", f, ["vaidh.eval.t1", "story"], [run], []))
    for f in sorted(glob.glob("results/t2/t2*.json")):
        runs = [Path(norm(r["run"])) for r in load(Path(f))]
        extra = ["--dates-normalized"] if "v2-dates" in f else []
        jobs.append(("T2 memory", f, ["vaidh.eval.t2"], runs, extra))
    for f in sorted(glob.glob("results/t3/t3*.json")):
        runs = [Path(norm(r["run"])) for r in load(Path(f))]
        jobs.append(("T3 investigation", f, ["vaidh.eval.t3"], runs, ["--no-judge"]))
    for f in sorted(glob.glob("results/t4/t4*.json")):
        runs = [Path("runs/t4") / r["run"] for r in load(Path(f))]
        jobs.append(("T4 workflow", f, ["vaidh.eval.t4"], runs, []))

    per_task = collections.defaultdict(lambda: [0, 0, [], set(), set()])
    for label, f, args, runs, extra in jobs:
        copies = []
        for r in runs:
            dst = tmp / r
            if not dst.exists():
                shutil.copytree(r, dst)
            copies.append(str(dst))
        out = tmp / ("score_" + Path(f).name)
        if args[0] == "vaidh.eval.t4":
            p = scorer([*args, *copies])
            out.write_text(p.stdout, encoding="utf-8")
        elif args[0] == "vaidh.eval.t2" and "--trial" not in extra:
            trial = (load(Path(f))[0].get("trial") or 1)
            p = scorer([*args, *copies, "--trial", str(trial), "--json-out", str(out), *extra])
        else:
            p = scorer([*args, *copies, "--json-out", str(out), *extra])
        t = per_task[label]
        t[0] += 1
        if p.returncode != 0 or not out.exists() or not out.read_text(encoding="utf-8").strip():
            t[2].append(f"{Path(f).name}: scorer error {p.stderr.strip()[-200:]}")
            continue
        diff, added = compare(load(Path(f)), load(out))
        if diff:
            t[2].append(f"{Path(f).name}: " + "; ".join(diff[:4]))
        else:
            t[1] += 1
        if added:
            t[3].add(Path(f).stem)
            t[4].update(x.rsplit(".", 1)[-1] for x in added)
    for label, (n, ok, bad, older, fields) in per_task.items():
        note = (f"; {', '.join(sorted(older))} were scored by an earlier scorer version, the current one only adds "
                f"{', '.join(sorted(fields))}") if older else ""
        add(f"{label}: re-score saved runs", ok == n,
            f"{ok}/{n} result files reproduced" + note + (" | " + " | ".join(bad) if bad else ""))


def rebuild_csv(tmp: Path) -> None:
    out = tmp / "results.csv"
    p = scorer(["vaidh.eval.results_csv", "--out", str(out)])
    if p.returncode != 0:
        add("results.csv rebuild", False, p.stderr.strip()[-300:])
        return
    fresh = out.read_bytes().replace(b"\r\n", b"\n")
    committed = (ROOT / "results/results.csv").read_bytes().replace(b"\r\n", b"\n")
    n = fresh.count(b"\n") - 1
    detail = "identical to the committed file (line endings normalised)"
    if fresh != committed:
        a_, b_ = committed.decode("utf-8").splitlines(), fresh.decode("utf-8").splitlines()
        bad = [i + 1 for i, (x, y) in enumerate(zip(a_, b_)) if x != y]
        detail = f"DIFFERS: {len(bad)} lines, first at line {bad[0] if bad else min(len(a_), len(b_)) + 1}"
    add("results.csv rebuild", fresh == committed, f"{n} rows, {detail}")


def trace_paths() -> None:
    import csv
    with open("results/results.csv", encoding="utf-8", newline="") as fh:
        paths = {r["raw_trace_path"] for r in csv.DictReader(fh) if r["raw_trace_path"]}
    missing = sorted(p for p in paths if not (ROOT / norm(p)).exists())
    add("raw_trace_path exists", not missing, f"{len(paths) - len(missing)}/{len(paths)} distinct paths found"
        + (": missing " + ", ".join(missing[:5]) if missing else ""))


def headline() -> None:
    for system, f, expect in [("baseline", "results/t5/common/t5c-baseline.json", 6),
                              ("proposed", "results/t5/common/t5c-proposed.json", 12)]:
        recs = load(Path(f))
        passed = sum(1 for r in recs if r["passed"])
        u = [(r.get("result") or {}).get("usage") or {} for r in recs]
        calls = sum(x.get("model_calls") or 0 for x in u)
        tin = sum(x.get("input_tokens") or 0 for x in u)
        logged, checked = 0, 0
        for r in recs:
            res = r.get("result") or {}
            rd, us = res.get("run_dir"), res.get("usage") or {}
            log = local(rd) / "llm_calls.jsonl" if rd else None
            if log and log.exists():
                checked += 1
                n = sum(1 for line in log.open(encoding="utf-8") if line.strip())
                logged += n == (us.get("model_calls") or 0) - (us.get("failed_model_calls") or 0)
        add(f"T5 common t5c {system}", passed == expect and logged == checked == len(recs),
            f"{passed}/{len(recs)} passed (expected {expect}/12), {calls} model calls, {tin / 1000:.1f}K input tokens; "
            f"reported calls minus failed attempts = calls in raw llm_calls.jsonl for {logged}/{checked} runs")


def models() -> None:
    seen = collections.Counter()
    for log in glob.glob("runs/**/llm_calls.jsonl", recursive=True) + glob.glob("runs/**/*_llm_calls.jsonl", recursive=True):
        for line in open(log, encoding="utf-8"):
            try:
                s = json.loads(line).get("settings") or {}
            except json.JSONDecodeError:
                continue
            seen[(s.get("provider"), s.get("model"), s.get("temperature"))] += 1
    detail = "; ".join(f"{p}/{m} temp {t}: {n} calls" for (p, m, t), n in seen.most_common())
    add("models in raw logs", None, detail)


def tests() -> None:
    p = subprocess.run([PY, "-m", "pytest", "tests", "-q"], env=ENV, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8")
    last = (p.stdout.strip().splitlines() or ["no output"])[-1]
    last = re.sub(r"\s+in [0-9.]+s( \([0-9:]+\))?\s*$", "", last.strip("= "))   # no timing: the report stays reproducible
    add("unit tests", p.returncode == 0, last)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests", action="store_true", help="also run the unit tests")
    ap.add_argument("--report", default="results/VERIFY.md")
    a = ap.parse_args()
    data = Path(os.environ.get("VAIDH_DATA", ROOT / "VAIDH_Agentic_AI_Data_230"))
    if not (data / "common" / "check.py").exists():
        sys.exit(f"Data pack not found at {data}. Place VAIDH_Agentic_AI_Data_230 beside this README or set VAIDH_DATA.")
    with tempfile.TemporaryDirectory(prefix="vaidh-verify-") as t:
        tmp = Path(t)
        rescore(tmp)
        rebuild_csv(tmp)
    trace_paths()
    headline()
    models()
    if a.tests:
        tests()
    width = max(len(c) for c, _, _ in rows)
    for c, s, d in rows:
        print(f"{s:4}  {c:{width}}  {d}")
    fails = sum(1 for _, s, _ in rows if s == "FAIL")
    lines = ["# Offline verification", "",
             "Generated by `python scripts/verify_offline.py" + (" --tests" if a.tests else "") + "`: no API key, "
             "no model calls. Each saved run is copied to a temporary folder and re-scored there, so the committed "
             "evidence is never modified.", "",
             "| check | result | detail |", "|---|---|---|"]
    lines += [f"| {c} | {s} | {d.replace('|', '/')} |" for c, s, d in rows]
    lines += ["", f"**{len(rows) - fails - sum(1 for _, s, _ in rows if s == 'INFO')} passed, {fails} failed.**", ""]
    (ROOT / a.report).write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{fails} failed -> {a.report}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
