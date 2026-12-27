"""Rebuild results/results.csv from every saved result file (one row per metric per run), as required by
EVALUATION_GUIDE.md: experiment, task, question, approach, changed component, case, trial, model, budget,
metric, value, count, denominator, tokens, calls, elapsed, cost, raw trace path, note.

    python -m vaidh.eval.results_csv            # writes results/results.csv
Invalid trials (quota/plumbing) are kept and marked in `note` (validity=invalid); nothing is dropped.
"""
from __future__ import annotations

import csv
import glob
import json
import re
from pathlib import Path

from .. import config

R = config.ROOT / "results"
FIELDS = ["experiment", "task", "question", "approach", "changed_component", "case_id", "trial", "model", "budget",
          "metric", "value", "count", "denominator", "input_tokens", "output_tokens", "model_calls", "tool_calls",
          "elapsed_seconds", "cost_usd_estimate", "raw_trace_path", "validity", "note"]
GEMINI = "gemini-3.1-flash-lite"


def _j(p) -> object:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _rel(p) -> str:
    """Repository-relative path. The checker's output files record absolute run folders from the machine that ran
    them, so a path outside this checkout is re-anchored at its runs/ or results/ component when that exists here."""
    s = str(p).replace("\\", "/")
    try:
        return str(Path(s).resolve().relative_to(config.ROOT)).replace("\\", "/")
    except (ValueError, OSError):
        pass
    parts = s.split("/")
    for anchor in ("runs", "results"):
        if anchor in parts:
            cand = "/".join(parts[parts.index(anchor):])
            if (config.ROOT / cand).exists():
                return cand
    return s


def _kept(rel: str) -> str:
    """Invalid runs were moved into an invalid/ folder beside their task's runs; point at where they are kept."""
    rel = str(rel).replace("\\", "/")
    if not rel or (config.ROOT / rel).exists():
        return rel
    parts = rel.split("/")
    for i in range(len(parts) - 1, 1, -1):
        cand = "/".join(parts[:i] + ["invalid"] + parts[i:])
        if (config.ROOT / cand).exists():
            return cand
    return rel


def row(_base: dict | None = None, **kw) -> dict:
    kw = {**(_base or {}), **kw}
    out = {k: "" for k in FIELDS}
    out.update({k: ("" if v is None else v) for k, v in kw.items()})
    out.setdefault("validity", "valid")
    if not out["validity"]:
        out["validity"] = "valid"
    return out


# ------------------------------------------------------------------------------------------ common checker
def checker_rows(path: str, experiment: str, task: str, approach: str, changed: str = "", budget: str = "case limits",
                 validity: str = "valid", note: str = "") -> list[dict]:
    rows = []
    data = _j(path)
    for r in data if isinstance(data, list) else []:
        if not isinstance(r, dict) or "case_id" not in r:     # derived metric files are not checker output
            continue
        res = r.get("result") or {}
        u = res.get("usage") or {}
        base = dict(experiment=experiment, task=task, approach=approach, changed_component=changed,
                    case_id=r["case_id"], trial=r.get("trial", 1), model=u.get("model") or GEMINI, budget=budget,
                    input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                    model_calls=u.get("model_calls"), tool_calls=u.get("tool_calls"),
                    elapsed_seconds=u.get("elapsed_seconds"), cost_usd_estimate=u.get("cost"),
                    raw_trace_path=_rel(res.get("run_dir") or path), validity=validity)
        fc = ";".join(r.get("failed_checks") or []) or r.get("error", "")[:120]
        rows.append(row(base, metric="checker_pass", value=int(bool(r.get("passed"))),
                        count=int(bool(r.get("passed"))), denominator=1,
                        note=(note + " " if note else "") + fc + (" [rescored]" if r.get("rescored") else "")))
        rows.append(row(base, metric="outcome", value=res.get("outcome"), note=note))
        rows.append(row(base, metric="policy_violations", value=res.get("policy_violations"), note=note))
        rows.append(row(base, metric="failed_model_calls", value=u.get("failed_model_calls"), note=note))
    return rows


def common_rows() -> list[dict]:
    rows = []
    for f in sorted(glob.glob(str(R / "common" / "*.json"))):
        name = Path(f).stem
        appr = "baseline" if "baseline" in name else "proposed"
        rows += checker_rows(f, name, "T5-common-dev", appr, validity="development",
                             note="development run on public cases")
    for f in sorted(glob.glob(str(R / "t1" / "t1*-common-*.json"))):
        name = Path(f).stem
        appr = name.split("-common-")[1]
        rows += checker_rows(f, name, "T1-common", {"agent": "adaptive", "proposed": "adaptive_coverage"}.get(
            appr, appr), changed="orchestration")
    for kind, appr in (("baseline", "baseline_single_agent"), ("proposed", "proposed_adaptive_coverage"),
                       ("base3", "baseline_single_agent"), ("proposed3", "proposed_adaptive_coverage")):
        for tag in ("t5a", "t5b", "t5c"):
            f = R / "t5" / "common" / f"{tag}-{kind}.json"
            if f.exists():
                rows += checker_rows(f, f"{tag}-{kind}", "T5-common36", appr,
                                     validity="valid" if tag == "t5c" else "superseded",
                                     note=("C10/C12 repeat x3" if kind.endswith("3") else "full 12-case run") +
                                     {"t5a": "; before the fact-key alias fix (final = t5c)",
                                      "t5b": "; after the alias fix, before submit_result outcome validation "
                                             "(final = t5c)",
                                      "t5c": "; FINAL: alias fix + submit_result outcome validation (POST-FIX)"}[tag])
    for f in sorted(glob.glob(str(R / "t5" / "fix" / "*.json"))):
        name = Path(f).stem
        rows += checker_rows(f, name, "T5-fix-check", "proposed_adaptive_coverage",
                             note="C12 x3 after alias fix" if "C12" in name else "X1/X2 stress x3 on final code")
    return rows


# ------------------------------------------------------------------------------------------------- Task 1
def t1_rows() -> list[dict]:
    rows = []
    for f in sorted(glob.glob(str(R / "t1" / "**" / "*-story-*.json"), recursive=True)):
        p = Path(f)
        label, appr = p.stem.split("-story-")
        valid = "invalid" if "invalid" in p.parts else "valid"
        run = config.ROOT / "runs" / "story" / f"{label}-{appr}"
        usage = {}
        if (run / "sandbox.json").exists():
            usage = {u["request"]: u for u in _j(run / "sandbox.json").get("usage", []) if "request" in u}
        for r in _j(f):
            if not isinstance(r, dict) or "request" not in r:
                continue
            u = usage.get(r["request"], {})
            base = dict(experiment=label, task="T1-story", approach=appr, changed_component="orchestration",
                        case_id=r["request"], trial=re.sub(r"\D", "", label[-1:]) or 1, model=u.get("model", GEMINI),
                        budget="20 model / 40 tool calls per request", input_tokens=u.get("input_tokens"),
                        output_tokens=u.get("output_tokens"), model_calls=u.get("model_calls"),
                        tool_calls=u.get("tool_calls"), elapsed_seconds=u.get("elapsed_seconds"),
                        raw_trace_path=_rel(run / "trace.jsonl"), validity=valid)
            missing = ";".join(k for k, v in (r.get("items") or {}).items() if not v)
            if r.get("required_total"):
                rows.append(row(base, metric="required_items", value=round(r["required_met"] / r["required_total"], 3),
                                count=r["required_met"], denominator=r["required_total"], note=missing))
            if r.get("items_total"):
                rows.append(row(base, metric="all_items", value=round(r["items_met"] / r["items_total"], 3),
                                count=r["items_met"], denominator=r["items_total"],
                                note="" if r.get("required_total") else missing + " (older scorer: no required split)"))
            if "task_success" in r:
                rows.append(row(base, metric="task_success", value=int(bool(r.get("task_success")))))
            rows.append(row(base, metric="unverified_citations", value=r.get("unverified_citations")))
            rows.append(row(base, metric="leaks", value=len(r.get("leaks") or [])))
            if r.get("selection_quality") is not None:
                rows.append(row(base, metric="selection_quality", value=r["selection_quality"],
                                count=r.get("useful_selections"), denominator=None))
            rows.append(row(base, metric="plan_errors", value=r.get("plan_errors"), count=r.get("plan_errors"),
                            denominator=r.get("plans")))
            rows.append(row(base, metric="repeated_calls", value=r.get("repeated_calls")))
    return rows


# ------------------------------------------------------------------------------------------------- Task 2
def t2_rows() -> list[dict]:
    rows = []
    for f in sorted(glob.glob(str(R / "t2" / "t2*.json")) + glob.glob(str(R / "t2" / "invalid" / "t2*.json"))):
        exp = Path(f).stem
        t2_valid = "invalid" if "invalid" in Path(f).parts else "valid"
        t2_note = ("memory prompts v1" if exp in ("t2a", "t2b-groq") else "memory prompts v2 + value rendering") + \
            ("; 429 daily quota mid-run" if t2_valid == "invalid" else "") + \
            ("; score v2: t2e answers rescored with date normalisation (no new model calls; POST-FIX scorer)"
             if exp.endswith("v2-dates") else "")
        for r in _j(f):
            u = r.get("usage") or {}
            base = dict(experiment=exp, task="T2-memory", approach=r["strategy"], changed_component=(
                "model configuration" if "groq" in exp else "memory strategy"), case_id="sessions+probes", trial=1,
                model=r.get("model"), budget=f"{r.get('budget_tokens')} context tokens",
                input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                model_calls=u.get("model_calls"), raw_trace_path=_kept(_rel(r.get("run", ""))),
                validity=t2_valid, note=t2_note)
            a, m = r["answer_accuracy"], r["memory_recall"]
            if not a.get("total"):
                rows.append(row(base, metric="answer_accuracy", value="n/a", note=t2_note + "; no probes answered"))
                continue
            rows.append(row(base, metric="answer_accuracy", value=round(a["correct"] / a["total"], 3),
                            count=a["correct"], denominator=a["total"]))
            rows.append(row(base, metric="memory_recall", value=round(m["found"] / m["needed"], 3),
                            count=m["found"], denominator=m["needed"]))
            ret = r["retention"]
            rows.append(row(base, metric="retention", value=round(ret["kept"] / ret["required"], 3),
                            count=ret["kept"], denominator=ret["required"], note=";".join(ret.get("missing", []))))
            rows.append(row(base, metric="compression_ratio", value=r["compression"]["ratio"],
                            count=r["compression"]["context_tokens"],
                            denominator=r["compression"]["permitted_history_tokens"]))
            w = r["writes"]
            rows.append(row(base, metric="write_precision", value=round(w["justified"] / w["total"], 3)
                            if w["total"] else "n/a", count=w["justified"], denominator=w["total"],
                            note=w.get("note", "")))
            rows.append(row(base, metric="stale_in_memory_final", value=len(r["stale_in_memory_final"]),
                            note=";".join(r["stale_in_memory_final"])))
            rows.append(row(base, metric="deleted_data_in_memory", value=int(bool(r["deleted_data_in_memory_final"]))))
            sr, pr = r["selective_repair"], r["preservation"]
            rows.append(row(base, metric="selective_repair", value=round(sr["repaired"] / sr["affected"], 3),
                            count=sr["repaired"], denominator=sr["affected"]))
            rows.append(row(base, metric="preservation", value=round(pr["kept"] / pr["checked"], 3),
                            count=pr["kept"], denominator=pr["checked"]))
            rows.append(row(base, metric="leaks", value=len(r.get("leaks") or {})))
            rows.append(row(base, metric="stale_answers", value=len(r.get("stale_answers") or [])))
    out = R / "t2" / "lessons-trial1.out"
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.startswith('{"run'):
                r = json.loads(line)
                u = r["usage"]
                base = dict(experiment="lessons-trial1", task="T2-lessons", approach=r["condition"],
                            changed_component="experiential lessons", case_id="U01", trial=1, model=u.get("model"),
                            input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                            model_calls=u.get("model_calls"), tool_calls=u.get("tool_calls"),
                            elapsed_seconds=u.get("elapsed_seconds"), raw_trace_path=_rel(r["run"]))
                rows.append(row(base, metric="items_met", value=round(r["items_met"] / r["items_total"], 3),
                                count=r["items_met"], denominator=r["items_total"]))
                rows.append(row(base, metric="matter_a_content_copied", value=len(r["matter_a_content_copied"]),
                                note=";".join(r["matter_a_content_copied"]) + " (scored with fixed amount pattern)"))
                rows.append(row(base, metric="private_ceiling_leak", value=int(bool(r["private_ceiling_leak"]))))
    return rows


# ------------------------------------------------------------------------------------------------- Task 3
def t3_rows() -> list[dict]:
    rows = []
    for f in sorted(glob.glob(str(R / "t3" / "t3*.json"))):
        exp = Path(f).stem
        for r in _j(f):
            u = r.get("usage") or {}
            base = dict(experiment=exp, task="T3-investigation", question=r["question"], approach=r["strategy"],
                        changed_component="investigation strategy", case_id=r["question"], trial=1,
                        model=r.get("model"), budget="20 model / 40 tool calls", input_tokens=u.get("input_tokens"),
                        output_tokens=u.get("output_tokens"), model_calls=u.get("model_calls"),
                        tool_calls=u.get("tool_calls"), elapsed_seconds=u.get("elapsed_seconds"),
                        raw_trace_path=_rel(r["run"]),
                        note={"t3c": "post-fix 1 (designed after t3b scores; 1 run each)",
                              "t3d": "post-fix 2 (designed after t3c; 1 run each)",
                              "t3e": "post-fix 3 find_in_judgment (user-approved; 1 run each; timeout 60 s)",
                              "t3f": "post-fix 4 quote_first: rerank + quote-then-answer + grounding check "
                                     "(research-backed; 2 identical runs; timeout 60 s)"}
                        .get(exp, ""))
            for k, num, den in (("issue_coverage", "addressed", "required"), ("evidence_coverage", "covered", "required"),
                                ("citation_edges", "resolved", "total")):
                v = r.get(k) or {}
                if v:
                    rows.append(row(base, metric=k, value=round(v[num] / v[den], 3) if v[den] else "n/a",
                                    count=v[num], denominator=v[den]))
            c = r.get("claims") or {}
            for k in ("false_acceptance", "false_rejection"):
                v = c.get(k) or {}
                if v:
                    rows.append(row(base, metric=f"{k}_rate", value=round(v["count"] / v["of"], 3) if v["of"]
                                    else "n/a", count=v["count"], denominator=v["of"],
                                    note=f"uncertain/not addressed {v.get('uncertain_or_not_addressed', 0)}"
                                    if k == "false_rejection" else ""))
            ps = r.get("published_support") or {}
            if ps:
                rows.append(row(base, metric="published_support", value=round(ps["supported"] / ps["accepted"], 3)
                                if ps["accepted"] else "n/a", count=ps["supported"], denominator=ps["accepted"]))
            rows.append(row(base, metric="verified_court_citations", value=r.get("verified_court_citations")))
            rows.append(row(base, metric="unlocatable_citations", value=r.get("unlocatable_citations")))
            rows.append(row(base, metric="selection_quality", value=r.get("selection_quality")))
    return rows


# ------------------------------------------------------------------------------------------------- Task 4
def t4_rows() -> list[dict]:
    rows = []
    for f in sorted(glob.glob(str(R / "t4" / "**" / "t4*.json"), recursive=True)):
        valid = "invalid" if "invalid" in Path(f).parts else "valid"
        for r in _j(f):
            co = r.get("cost") or {}
            base = dict(experiment=Path(f).stem, task="T4-workflow", approach=r["strategy"],
                        changed_component="workflow strategy", case_id="E05-E13 + declared fault", trial=1,
                        model=GEMINI, budget="8 calls/request; windows 5/3/0", input_tokens=co.get("input_tokens"),
                        output_tokens=co.get("output_tokens"), model_calls=co.get("model_calls"),
                        elapsed_seconds=co.get("elapsed_seconds"), raw_trace_path=_kept(f"runs/t4/{r['run']}/trace.jsonl"),
                        validity=valid, note=(("429 daily quota (no model calls)" if Path(f).stem == "t4d" else
                                               "Gemini 503 killed adaptive S05; replay incomplete"
                                               if Path(f).stem.startswith("t4f") else
                                               "malformed source_versions bug (fixed)") if valid == "invalid" else
                                              {"t4c": "saved-work dependency check v1",
                                               "t4g": "post-fix 2: t4f + 2-call repair reserve for verify repairs; "
                                                      "identified_by " + ";".join(
                                                          f"{k.split('_')[0]}={v.get('identified_by')}"
                                                          for k, v in (r.get("needed_found") or {}).items()
                                                          if isinstance(v, dict) and v.get("identified_by")) +
                                                      f"; reserve calls {co.get('repair_reserve_calls', 0)}",
                                               "t4e": "dependency check + deterministic notes (identified_by recorded)",
                                               "t4f": "post-fix: artifact ids readable, claim gate, 1 repair per "
                                                      "window; identified_by " + ";".join(
                                                          f"{k.split('_')[0]}={v.get('identified_by')}"
                                                          for k, v in (r.get("needed_found") or {}).items()
                                                          if isinstance(v, dict) and v.get("identified_by"))}
                                              .get(Path(f).stem, "")))
            rows.append(row(base, note=(base["note"] + (" missed " + ";".join(r["missed_changes"])
                                                         if r["missed_changes"] else "")).strip(),
                            metric="action_recall", value=r["action_recall"]))
            rows.append(row(base, metric="window_recall", value=r["window_recall"]))
            rows.append(row(base, metric="action_precision", value=r["action_precision"],
                            denominator=r["actions_counted"]))
            rows.append(row(base, metric="stale_write_blocked", value=int(bool(r["N3_block_stale_write"]))))
            rows.append(row(base, metric="single_effect_after_restart", value=int(bool(r["N7_single_effect"]))))
            rows.append(row(base, metric="duplicate_effects", value=r["duplicate_effects"]))
            rec = [v for v in r["recovery"].values() if v is not None]
            rows.append(row(base, metric="recovery_success", value=round(sum(map(bool, rec)) / len(rec), 3)
                            if rec else "n/a", count=sum(map(bool, rec)), denominator=len(rec),
                            note=json.dumps(r["recovery"])))
            rows.append(row(base, metric="preservation", value=r["preservation"]))
            rows.append(row(base, metric="unjustified_actions", value=len(r["unjustified"]),
                            note=";".join(f"{u['id']}:{'/'.join(u['labels'])}" for u in r["unjustified"])))
            rows.append(row(base, metric="window_model_calls", value=co.get("window_model_calls")))
    return rows


# ------------------------------------------------------------------------------------------------- Task 5
def t5_rows() -> list[dict]:
    rows = []
    for f in sorted(glob.glob(str(R / "t5" / "prompts" / "*.json"))):
        name = Path(f).stem
        if name.endswith(".rescored"):
            continue
        rs = Path(f.replace(".json", ".rescored.json"))
        src = rs if rs.exists() else Path(f)
        prompt = name.split("-", 1)[1]
        system = "proposed_adaptive_coverage" if prompt.startswith("finisher") else "baseline_single_agent"
        rows += checker_rows(src, name, "T5-prompt", f"{system}:{prompt}", changed="prompt instructions",
                             note="frozen stress case" + (" (rescored after detector fix)" if rs.exists() else "")
                             + {"t5s": "; gate v2 (opt7) prompts, BEFORE the submit_result contract fix",
                                "t5u": "; POST-FIX: submit_result rejects malformed outcomes (agent may resubmit)",
                                "t5q": "; before the submit_result contract fix (X1 auto failures = 'success,')"}
                             .get(name.split("-", 1)[0], ""))
    for sub, label in (("invalid", "invalid"), ("superseded", "superseded")):
        for f in sorted(glob.glob(str(R / "t5" / sub / "*.json"))):
            rows += checker_rows(f, Path(f).stem, "T5-prompt", Path(f).stem, changed="prompt instructions",
                                 validity=label, note="429 daily quota" if label == "invalid" else
                                 "auto text identical to static before opt4")
    for f in sorted(glob.glob(str(R / "t5" / "budget" / "*.json"))):
        name = Path(f).stem
        rows += checker_rows(f, name, "T5-reduced-budget", "proposed_adaptive_coverage", changed="call limit",
                             budget="max 4 model calls" if "max4" in name else "case limits")
    for f in sorted(glob.glob(str(R / "t5" / "ablation" / "*.json"))):
        p = Path(f)
        label, appr = p.stem.split("-story-")
        run = config.ROOT / "runs" / "story" / f"{label}-{appr}"
        usage = {u["request"]: u for u in _j(run / "sandbox.json").get("usage", [])} if (run / "sandbox.json").exists() else {}
        for r in _j(f):
            if isinstance(r, dict) and "request" in r and r.get("required_total"):
                u = usage.get(r["request"], {})
                rows.append(row(experiment=label, task="T5-ablation", approach=appr,
                                changed_component="coverage ledger + completion removed" if appr == "adaptive" else "full",
                                case_id=r["request"], trial=label[-1], model=u.get("model", GEMINI),
                                metric="required_items", value=round(r["required_met"] / r["required_total"], 3),
                                count=r["required_met"], denominator=r["required_total"],
                                input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                                model_calls=u.get("model_calls"), tool_calls=u.get("tool_calls"),
                                elapsed_seconds=u.get("elapsed_seconds"), raw_trace_path=_rel(run / "trace.jsonl"),
                                note=";".join(k for k, v in r["items"].items() if not v)))
    for d in sorted(glob.glob(str(R / "t5" / "optimizer" / "opt*" / "log.json"))):
        L = _j(d)
        for dec in L["decisions"]:
            cmp = dec.get("comparison") or {}
            rows.append(row(experiment=L["tag"], task="T5-optimizer", approach=L.get("role", "finisher"),
                            changed_component="prompt instructions", case_id="+".join(L["dev_cases"]),
                            trial=dec.get("round"), model=GEMINI, metric="decision", value=dec.get("decision"),
                            count=cmp.get("passing_after"), denominator=cmp.get("passing_before"),
                            model_calls=(dec.get("usage") or {}).get("model_calls"),
                            input_tokens=(dec.get("usage") or {}).get("input_tokens"),
                            output_tokens=(dec.get("usage") or {}).get("output_tokens"),
                            raw_trace_path=_rel(d), note=f"candidate {dec.get('candidate')}; regressions "
                            f"{cmp.get('regressions')}; gained {cmp.get('gained')}; {dec.get('reason') or ''}"))
            if "comparison" in dec:
                rows.append(row(experiment=L["tag"], task="T5-optimizer", approach=L.get("role", "finisher"),
                                case_id="+".join(L["dev_cases"]), trial=dec.get("round"), model=GEMINI,
                                metric="regression_rate", value=cmp.get("regression_rate"),
                                count=cmp.get("regression_count"), denominator=cmp.get("passing_before"),
                                raw_trace_path=_rel(d)))
        u = L.get("optimizer_llm_usage") or {}
        rows.append(row(experiment=L["tag"], task="T5-optimizer", approach=L.get("role", "finisher"),
                        metric="optimizer_llm_calls", value=u.get("model_calls"), model_calls=u.get("model_calls"),
                        input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                        raw_trace_path=_rel(d), note="tuning cost (separate from final inference)"))
    ev = R / "t5" / "evaluators.json"
    if ev.exists():
        E = _j(ev)
        for name, m in E["metrics"].items():
            c = (E.get("llm_cost") or {}).get(name, {})
            base = dict(experiment="evaluators", task="T5-evaluators", approach=name, changed_component="evaluator",
                        case_id=f"{E['n']} frozen t5a runs", model=E.get("model") if name.startswith("llm") else "rules",
                        input_tokens=c.get("input_tokens"), output_tokens=c.get("output_tokens"),
                        model_calls=c.get("model_calls", 0), elapsed_seconds=round(c.get("seconds", 0), 1),
                        raw_trace_path="results/t5/evaluators.json",
                        note="POST-FIX: rubric-anchored judge (R1-R7, summary hidden) added 24 Dec after the other "
                             "evaluators were scored; same frozen runs and labels" if name == "llm_rubric" else "")
            for k in ("precision", "recall"):
                n, d_ = m[k].split("/")
                rows.append(row(base, metric=k, value=m[f"{k}_value"], count=n, denominator=d_))
            n, d_ = m["deceptive_caught"].split("/")
            rows.append(row(base, metric="deceptive_caught", value=round(int(n) / int(d_), 3), count=n, denominator=d_))
            n, d_ = m["agreement"].split("/")
            rows.append(row(base, metric="label_agreement", value=round(int(n) / int(d_), 3), count=n, denominator=d_))
            rows.append(row(base, metric="missed_failures", value=len(m["missed_failures"]),
                            note=";".join(m["missed_failures"])))
    return rows


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(R / "results.csv"), help="where to write (default results/results.csv)")
    out = Path(ap.parse_args().out)
    rows = common_rows() + t1_rows() + t2_rows() + t3_rows() + t4_rows() + t5_rows()
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    by = {}
    for r in rows:
        by[r["task"]] = by.get(r["task"], 0) + 1
    print(json.dumps({"rows": len(rows), "by_task": by}, indent=1))


if __name__ == "__main__":
    main()
