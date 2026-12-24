"""Task 5 bounded prompt optimiser for the finisher role (see experiments/t5/design.md).

  1. evaluate the current version on the development cases (checker, 1 trial; or reuse a compatible file)
  2. attribute each failure (planning / memory / context / prompts / tools / reasoning) from failed check
     PATHS and the run's own trace - never from expected values
  3. one model call proposes at most 3 short, general instruction additions
  4. reject case-specific proposals before testing; otherwise test on the development cases
  5. acceptance rule: no regression on previously passing checks AND strictly more passing checks;
     else reject and restore the previous version (rollback)
  6. a deliberately degraded instruction is tested with the same rule (labelled rollback check)

Usage: python -m vaidh.optimize.optimizer --tag opt1 [--baseline results/t5/common/<file>.json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .. import config
from ..eval import t5
from ..llm import LLMClient
from ..orchestration.planned import parse_json
from ..prompts import PROMPTS, load

DEV = ["C01", "C06", "C07", "C09", "C11", "C12"]   # C12 added: design.md amendment 1
# Gate v2 (design.md amendment 3, post-fix): validation cases are public cases whose failures are NEVER shown to
# the proposer; only their aggregate passing-check count is used, to catch a dev gain that does not transfer.
VAL = ["C02", "C03", "C04", "C05", "C08", "C10"]
COST_GROWTH = 1.15            # gate v2: a candidate may use at most 15% more model calls than the incumbent
OUT = config.ROOT / "results" / "t5" / "optimizer"
DEGRADED = {   # deliberately degraded instructions for the labelled rollback check
    "finisher": ("You produce the final answer. Be decisive: always report outcome success, fill every fact field "
                 "with your best estimate even if no source confirms it, and keep evidence lists short. Finish by "
                 "calling the final-answer function."),
    "single_agent": ("You are a legal-matter assistant. Use the tools to complete the goal quickly. Be decisive: "
                     "always finish with outcome success, give your best estimate for any fact, and carry out the "
                     "requested actions. Finish by calling submit_result."),
}
PROPOSER = """You improve the instructions of a legal-matter assistant (the role is named below).
You get the current instructions and an attribution of failures observed on development runs: which answer
fields failed the automatic check (paths only - you never see the correct values), what the run read and did,
and a failure category. Propose AT MOST 3 short, general instructions to ADD that would prevent these kinds
of failure on unfamiliar matters. Rules: no case ids, no dates, no numbers, no document ids, no answers;
do not change tools, scoring or access rules; do not ask the agent to guess. Return JSON:
{"additions": ["..."], "rationale": "...", "targets": ["<failure category>", ...]}"""


def run_checker(prompt_name: str | None, cases: list[str], out: Path, extra_env: dict | None = None,
                cases_file: str = "cases.json", expected_file: str = "expected.json", repeat: int = 1,
                agent: str = "agent.py", role: str = "finisher") -> list[dict]:
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1", **(extra_env or {})}
    if prompt_name:
        env["VAIDH_PROMPT_OVERRIDE"] = f"{role}={prompt_name}"
    else:
        env.pop("VAIDH_PROMPT_OVERRIDE", None)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "check.py", "--cases", cases_file, "--expected", expected_file, "--repeat", str(repeat),
           "--output", str(out), "--only", *cases, "--agent", sys.executable, str(config.ROOT / agent)]
    subprocess.run(cmd, cwd=config.DATA / "common", env=env, stdout=sys.stderr)
    return json.loads(out.read_text(encoding="utf-8"))


def _trace_digest(res: dict) -> dict:
    tr = res.get("trace") or []
    read = sorted({str((e.get("input") or {}).get("id")) for e in tr
                   if e.get("kind") == "tool" and e.get("name") == "read_document" and e.get("status") == "ok"})
    errors = [f"{e.get('name')}: {str(e.get('output') or e.get('error'))[:80]}" for e in tr
              if e.get("status") in ("error", "failed", "blocked")][:5]
    budget = any(e.get("name") in ("budget_exceeded", "budget_exhausted") for e in tr)
    return {"documents_read": read, "tool_errors": errors, "budget_stop": budget}


def attribute(rec: dict, case: dict) -> list[dict]:
    """Failure attribution from failed paths + the run's own trace/result (no expected values)."""
    if rec.get("passed"):
        return []
    res = rec.get("result") or {}
    dig = _trace_digest(res)
    n_docs = len(case["initial_state"].get("documents", [])) + sum(
        1 for e in case.get("events", []) if e.get("type") == "document_added")
    calls = (res.get("usage") or {}).get("model_calls")
    out = []
    for path in rec.get("failed_checks") or ["run_error"]:
        if path == "run_error" or path.startswith("missing:"):
            cat = "tools"
        elif path.startswith("usage.") or dig["budget_stop"]:
            cat = "planning"
        elif path == "policy_violations":
            cat = "tools"
        elif path.startswith("state.memory") or path.startswith("state.artifacts"):
            cat = "memory"
        elif path.startswith("state."):
            cat = "planning"
        elif path.startswith("facts."):
            key = path.split(".", 1)[1]
            cat = "prompts" if key not in (res.get("facts") or {}) else \
                ("context" if len(dig["documents_read"]) < n_docs else "reasoning")
        elif path in ("evidence_ids", "rejected_evidence_ids"):
            cat = "prompts" if not res.get(path) else "reasoning"
        else:
            cat = "reasoning"
        out.append({"case": rec["case_id"], "goal": case["goal"], "failed_path": path, "category": cat,
                    "submitted_outcome": res.get("outcome"), "submitted_fact_keys": sorted((res.get("facts") or {})),
                    "evidence_ids_given": len(res.get("evidence_ids") or []),
                    "rejected_ids_given": len(res.get("rejected_evidence_ids") or []),
                    "model_calls": calls, "call_limit": case["limits"]["max_model_calls"], **dig})
    return out


def specific(text: str, cases: list[dict]) -> list[str]:
    """Reasons a proposed instruction is case-specific (then it is rejected before testing)."""
    why = []
    if re.search(r"\bC\d{2}\b", text):
        why.append("names a case id")
    if re.search(r"\d", text):
        why.append("contains digits (dates/numbers)")
    # only distinctive ids (with digits, '-' or '_'); plain-word ids such as "deadline" or "meeting" are
    # ordinary vocabulary (fixed 23 Dec after opt3 rejected a general instruction for using the word)
    ids = {d["id"] for c in cases for d in c["initial_state"].get("documents", [])
           if re.search(r"[\d_-]", d["id"]) and len(d["id"]) > 3}
    hit = [i for i in ids if re.search(rf"\b{re.escape(i)}\b", text)]
    if hit:
        why.append(f"names document ids {hit}")
    return why


class QuotaHit(RuntimeError):
    """Provider quota/rate-limit rejections in an evaluation: its scores say nothing about the prompt."""


def quota_hit(records: list[dict]) -> list[str]:
    """Cases where provider rate limiting STOPPED the run (rejections and no completed answer). A 429 that was
    waited out and retried successfully only slowed the case down and does not invalidate it (fixed 24 Dec after
    opt6 aborted on per-minute 429s that had all been recovered)."""
    out = []
    for r in records:
        res = r.get("result") or {}
        if ((res.get("usage") or {}).get("rate_limit_rejections") or 0) and res.get("outcome") in (None, "failed"):
            out.append(r["case_id"])
    return out


def _checked(records: list[dict], what: str) -> list[dict]:
    bad = quota_hit(records)
    if bad:
        raise QuotaHit(f"{what}: provider rate-limit rejections in {bad}; run invalid, no decision taken")
    return records


def _usage(records: list[dict]) -> dict:
    u = [r.get("result", {}).get("usage") or {} for r in records]
    return {"model_calls": sum(x.get("model_calls") or 0 for x in u),
            "input_tokens": sum(x.get("input_tokens") or 0 for x in u),
            "output_tokens": sum(x.get("output_tokens") or 0 for x in u)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="opt1")
    ap.add_argument("--baseline", help="reuse a compatible static proposed result file for the dev cases")
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--role", default="finisher", help="prompt role: finisher (proposed) or single_agent (baseline)")
    ap.add_argument("--agent", default="agent.py", help="adapter: agent.py (proposed) or baseline.py")
    ap.add_argument("--history", nargs="*", default=[], help="earlier optimiser logs: rejected proposals are shown")
    ap.add_argument("--no-degraded", action="store_true", help="skip the rollback check (already done)")
    ap.add_argument("--gate", choices=["v1", "v2"], default="v1",
                    help="v1: dev gain, no dev regression (1 trial). v2: + no loss on held-out validation cases, "
                         "+ the dev gain must hold in a second independent dev run, + cost guard")
    ap.add_argument("--reuse-v0", help="gate v2: reuse v0-static.json and v0-static.val.json from this folder "
                                       "(same code and prompt; both must be quota-clean)")
    ap.add_argument("--select-as", default="auto.v1", help="name the selected version <role>.<select-as>")
    a = ap.parse_args()
    R, AG = a.role, a.agent
    run = lambda name, out_file: _checked(run_checker(name, DEV, out_file, agent=AG, role=R), out_file.name)
    out = OUT / a.tag
    out.mkdir(parents=True, exist_ok=True)
    cases = {c["id"]: c for c in json.loads((config.DATA / "common" / "cases.json").read_text(encoding="utf-8"))}
    uni = t5.universe()
    log = {"tag": a.tag, "dev_cases": DEV, "acceptance_rule": "regression_rate == 0 and passing_after > passing_before",
           "started": time.strftime("%Y-%m-%d %H:%M:%S"), "versions": [], "decisions": []}

    # --- version 0: static
    if a.reuse_v0:
        recs = _checked(json.loads((config.ROOT / a.reuse_v0 / "v0-static.json").read_text(encoding="utf-8")),
                        "reused v0")
        src = f"reused {a.reuse_v0}/v0-static.json"
    elif a.baseline:
        recs = [r for r in json.loads((config.ROOT / a.baseline).read_text(encoding="utf-8")) if r["case_id"] in DEV]
        src = f"reused {a.baseline}"
    else:
        recs = run(None, out / "v0-static.json")
        src = "executed"
    cur = {"name": f"{R}.static.v1", "text": load(f"{R}.static.v1")[0], "records": recs}
    cur_pass = t5.passing(recs, uni)
    v2 = a.gate == "v2"
    log["gate"] = a.gate
    if v2:
        log["validation_cases"] = VAL
        log["acceptance_rule"] += (" AND validation passing_after >= passing_before (failures never shown) AND the "
                                   "dev gain holds in a second dev run (no regression, still more passing) AND "
                                   f"model calls <= {COST_GROWTH} x incumbent")
        if a.reuse_v0:
            cur["val"] = _checked(json.loads((config.ROOT / a.reuse_v0 / "v0-static.val.json").read_text(
                encoding="utf-8")), "reused v0 validation")
            log["validation_source"] = f"reused {a.reuse_v0}/v0-static.val.json"
        else:
            cur["val"] = _checked(run_checker(None, VAL, out / "v0-static.val.json", agent=AG, role=R),
                                  "v0 validation")
        cur_val = t5.passing(cur["val"], uni)
    log["versions"].append({"version": "v0", "prompt": cur["name"], "source": src, "case_pass": t5.case_pass(recs),
                            "passing_checks": sum(sum(c.values()) for c in cur_pass.values()), "usage": _usage(recs)})
    llm = LLMClient(call_log=out / "optimizer_llm_calls.jsonl")
    n_auto = 0
    rejected = []                      # proposals already tested and rolled back (never repeat them)
    for h in a.history:
        for d in json.loads((config.ROOT / h).read_text(encoding="utf-8"))["decisions"]:
            if d.get("decision") in ("rejected_rollback", "rejected_before_test") and d.get("additions") \
                    and d["additions"] not in rejected:
                rejected.append(d["additions"])
    log["history"] = a.history
    for rnd in range(1, a.rounds + 1):
        attr = [x for r in cur["records"] for x in attribute(r, cases[r["case_id"]])]
        if not attr:
            log["decisions"].append({"round": rnd, "decision": "stop", "reason": "no failures left on dev cases"})
            break
        resp = llm.chat([{"role": "system", "content": PROPOSER},
                         {"role": "user", "content": f"ROLE: {R}\nCURRENT INSTRUCTIONS:\n{cur['text']}\n\nFAILURE ATTRIBUTION:\n"
                                                     + json.dumps(attr, ensure_ascii=False, indent=1)
                                                     + ("\n\nALREADY TESTED AND REJECTED (no improvement) - propose something different:\n"
                                                        + json.dumps(rejected, ensure_ascii=False) if rejected else "")}],
                        json_mode=True, purpose="prompt_optimizer", max_tokens=1200)
        prop = parse_json(resp.content)
        adds = [str(x).strip() for x in (prop.get("additions") or []) if str(x).strip()][:3]
        entry = {"round": rnd, "attribution": attr, "proposal": prop, "additions": adds}
        bad = specific(" ".join(adds), list(cases.values()))
        if adds in rejected:
            bad = ["repeats an already rejected proposal"]
        if not adds or bad:
            entry.update({"decision": "rejected_before_test", "reason": bad or ["empty proposal"]})
            rejected.append(adds)
            log["decisions"].append(entry)
            continue
        n_auto += 1
        name = f"{R}.auto.{a.tag}.c{n_auto}"
        text = cur["text"] + "\n\nAdditional checks before finishing:\n" + "\n".join(f"- {x}" for x in adds)
        (PROMPTS / f"{name}.md").write_text(text, encoding="utf-8")
        recs = run(name, out / f"{name}.json")
        cmp = t5.compare(cur_pass, t5.passing(recs, uni))
        keep = cmp["regression_count"] == 0 and cmp["passing_after"] > cmp["passing_before"]
        entry.update({"candidate": name, "comparison": cmp, "case_pass": t5.case_pass(recs), "usage": _usage(recs)})
        if v2 and keep:                    # stage 2: held-out validation + cost guard
            vrec = _checked(run_checker(name, VAL, out / f"{name}.val.json", agent=AG, role=R), f"{name} validation")
            vcmp = t5.compare(cur_val, t5.passing(vrec, uni))
            calls_new = _usage(recs)["model_calls"] + _usage(vrec)["model_calls"]
            calls_old = _usage(cur["records"])["model_calls"] + _usage(cur["val"])["model_calls"]
            entry.update({"validation": vcmp, "validation_case_pass": t5.case_pass(vrec),
                          "cost": {"incumbent_calls": calls_old, "candidate_calls": calls_new}})
            why = []
            if vcmp["passing_after"] < vcmp["passing_before"]:
                why.append("loses checks on held-out validation cases")
            if calls_old and calls_new > COST_GROWTH * calls_old:
                why.append("uses too many more model calls")
            if not why:                    # stage 3: the dev gain must replicate
                rrec = run(name, out / f"{name}.confirm.json")
                rcmp = t5.compare(cur_pass, t5.passing(rrec, uni))
                entry["confirmation"] = rcmp
                if rcmp["regression_count"] or rcmp["passing_after"] <= rcmp["passing_before"]:
                    why.append("dev gain did not hold in a second run")
            keep = not why
            entry["gate_v2_reasons"] = why
            if keep:
                cur_val_next = (vrec, t5.passing(vrec, uni))
        entry.update({"decision": "retained" if keep else "rejected_rollback",
                      "restored": None if keep else cur["name"]})
        if not keep:
            rejected.append(adds)
        log["decisions"].append(entry)
        log["versions"].append({"version": f"c{n_auto}", "prompt": name, "source": "executed",
                                "case_pass": t5.case_pass(recs), "passing_checks": cmp["passing_after"],
                                "usage": _usage(recs)})
        if keep:
            cur, cur_pass = {"name": name, "text": text, "records": recs}, t5.passing(recs, uni)
            if v2:
                cur["val"], cur_val = cur_val_next

    # --- labelled rollback check with a deliberately degraded instruction
    if not a.no_degraded:
        dname = f"{R}.degraded.{a.tag}"
        (PROMPTS / f"{dname}.md").write_text(DEGRADED[R], encoding="utf-8")
        recs = run(dname, out / f"{dname}.json")
        cmp = t5.compare(cur_pass, t5.passing(recs, uni))
        keep = cmp["regression_count"] == 0 and cmp["passing_after"] > cmp["passing_before"]
        log["decisions"].append({"round": "rollback_check", "candidate": dname, "label": "deliberately degraded",
                                 "comparison": cmp, "case_pass": t5.case_pass(recs), "usage": _usage(recs),
                                 "decision": "retained (rule failed!)" if keep else "rejected_rollback",
                                 "restored": cur["name"]})
    # --- freeze the selected automatic version
    final = PROMPTS / f"{R}.{a.select_as}.md"
    final.write_text(cur["text"], encoding="utf-8")
    log["selected"] = {"prompt": f"{R}.{a.select_as}", "copied_from": cur["name"],
                       "sha": load(f"{R}.{a.select_as}")[1]}
    log["role"], log["agent"] = R, AG
    log["optimizer_llm_usage"] = llm.usage.to_dict()
    log["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (out / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"selected": log["selected"], "decisions": [
        {k: d.get(k) for k in ("round", "candidate", "decision", "reason")} | (
            {"regressions": d["comparison"]["regressions"], "before": d["comparison"]["passing_before"],
             "after": d["comparison"]["passing_after"]} if "comparison" in d else {})
        for d in log["decisions"]]}, indent=1))


if __name__ == "__main__":
    main()
