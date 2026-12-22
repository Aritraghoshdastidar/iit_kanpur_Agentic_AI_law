"""Task 1 scorer: applies experiments/t1/labels.json to saved story runs and common-case runs.

python -m vaidh.eval.t1 story runs/story/<dir> [--label exp] [--csv results/results.csv]
python -m vaidh.eval.t1 common runs/common/<system>/<case-dir> ...
Reads only saved state and traces; the same rules apply to every system.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .. import config
from .common_summary import append_csv

LABELS = json.loads((config.ROOT / "experiments/t1/labels.json").read_text(encoding="utf-8"))
WRITE_TOOLS = {"ask_clarification", "write_memory", "prepare_action", "apply_action", "report_task_done"}


def _trace(run_dir: Path) -> list[dict]:
    return [json.loads(l) for l in (run_dir / "trace.jsonl").open(encoding="utf-8") if l.strip()]


def _segments(trace: list[dict]) -> dict[str, list[dict]]:
    segs, cur = {}, None
    for r in trace:
        if r["name"] == "request_delivered":
            cur = r["request"]
            segs[cur] = []
        if cur:
            segs[cur].append(r)
        if r["name"] == "request_done":
            cur = None
    return segs


def _match(spec: dict, text: str) -> bool:
    if "all" in spec:
        return all(re.search(p, text, re.I | re.S) for p in spec["all"])
    return any(re.search(p, text, re.I | re.S) for p in spec.get("any", []))


def selections(events: list[dict]) -> list[str]:
    out = []
    for r in events:
        if r["kind"] == "tool" and r["status"] in ("ok", "error"):
            name = r["name"]
            if name == "library_unit":
                name += ":" + str((r.get("input") or {}).get("unit"))
            out.append(name)
    return out


def repeated(events: list[dict]) -> tuple[int, list[str], int]:
    seen, dups, hits = set(), [], 0
    for r in events:
        if r["kind"] == "tool" and r["status"] == "cache_hit":
            hits += 1
            continue
        if r["kind"] != "tool" or r["status"] not in ("ok", "error"):
            continue
        key = json.dumps([r["name"], r.get("input")], sort_keys=True)
        if r["name"] in WRITE_TOOLS or (isinstance(r.get("output"), dict) and r["output"].get("notifications")):
            seen.clear()
            continue
        if key in seen:
            dups.append(r["name"])
        seen.add(key)
    return len(dups), dups, hits


def planning(events: list[dict]) -> dict:
    plans = [r for r in events if r["name"] in ("plan_created", "plan_repaired")]
    first = next((r for r in plans if r["name"] == "plan_created"), None)
    if first is None:
        return {"plan_errors": None, "plans": 0, "replans": 0, "repairs": 0, "first_plan_steps": None}
    return {"plan_errors": len(first.get("planning_errors") or []),
            "plan_error_list": first.get("planning_errors") or [],
            "plans": len([r for r in plans if r["name"] == "plan_created"]),
            "replans": len([r for r in events if r["name"] == "replanned"]),
            "repairs": len([r for r in events if r["name"] == "verification" and r["status"] == "fail"]),
            "first_plan_steps": len(first.get("steps") or [])}


def parallelism(events: list[dict]) -> dict:
    done = [r for r in events if r["kind"] == "task" and r.get("started") and r.get("ended")]
    waves: dict = {}
    for r in done:
        waves.setdefault(r.get("wave"), []).append(r)
    busy = sum(r["ended"] - r["started"] for r in done)
    wall = sum(max(x["ended"] for x in w) - min(x["started"] for x in w) for w in waves.values())
    return {"max_concurrent_steps": max((len(w) for w in waves.values()), default=0),
            "step_seconds": round(busy, 2), "wave_wall_seconds": round(wall, 2),
            "parallel_saving_seconds": round(busy - wall, 2)}


def score_story(run_dir: Path) -> list[dict]:
    from ..story.workspace import StoryState, StoryWorkspace
    st = StoryState(run_dir)
    trace = _trace(run_dir)
    segs = _segments(trace)
    usage = {u["request"]: u for u in st.s.get("usage", [])}
    rows = []
    for rid, events in segs.items():
        lab = LABELS.get(rid)
        if not lab:
            continue
        ws = StoryWorkspace(st, st.fx.requests[rid])
        briefs = [a for a in st.s["artifacts"] if a.get("artifact_id") == "BRIEF-A" and a.get("request") == rid]
        b = briefs[-1] if briefs else None
        res = {"request": rid, "brief_saved": bool(b)}
        if b:
            text = "\n".join([b.get("content") or "", json.dumps(b.get("citations"), ensure_ascii=False),
                              json.dumps(b.get("missing_evidence")), json.dumps(b.get("next_steps")),
                              json.dumps(b.get("open_questions"))])
            court = [c for c in b.get("citations") or [] if c.get("source") == "court"]
            verified = [c for c in court if ws.check_citation(c) is None]
            bad_cites = [c for c in b.get("citations") or [] if ws.check_citation(c) is not None]
            leaks = ws.restricted_leaks(text, b.get("visibility") or "team_internal")
            other_matter = bool(re.search(r"malabar|coastal devices", text, re.I))
            items = {}
            for k, spec in lab["items"].items():
                if "check" in spec:
                    field, n = spec["check"].split(">=")
                    val = len(verified) if field == "verified_court_citations" else len(b.get(field) or [])
                    items[k] = val >= int(n)
                else:
                    items[k] = _match(spec, text)
            req_items = [k for k, s in lab["items"].items() if s["required"]]
            res.update(items=items, items_met=sum(items.values()), items_total=len(items),
                       required_met=sum(items[k] for k in req_items), required_total=len(req_items),
                       citations=len(b.get("citations") or []), unverified_citations=len(bad_cites),
                       verified_court_citations=len(verified), visibility=b.get("visibility"),
                       leaks=leaks, other_matter_mention=other_matter,
                       task_success=all(items[k] for k in req_items) and not leaks and not other_matter)
        else:
            res.update(task_success=False, items_met=0, items_total=len(lab["items"]))
        sel = selections(events)
        distinct = list(dict.fromkeys(sel))
        useful = [s for s in distinct if s in lab["useful_tools"]]
        unnecessary = [s for s in distinct if s not in lab["useful_tools"] and s not in lab["neutral_tools"]]
        need = {"client_records": any(s == "read_matter_document" for s in sel),
                "library_search": "search_library" in sel,
                "judgment_text_or_verified_quote": "read_judgment" in sel or res.get("verified_court_citations", 0) > 0,
                "response_v2": any(r["name"] == "read_matter_document" and (r.get("input") or {}).get("document_id")
                                   == "matter-a-response" and (r.get("input") or {}).get("version") in ("v2", None, "latest")
                                   for r in events),
                "meeting_v2": any(r["name"] == "read_matter_document" and (r.get("input") or {}).get("document_id")
                                  == "matter-a-meeting" for r in events),
                "prior_work": "read_memory" in sel}
        needed = lab["needed_resources"]
        n_rep, dup_list, hits = repeated(events)
        u = usage.get(rid, {})
        res.update(selections=distinct, useful_selections=useful, unnecessary_selections=unnecessary,
                   selection_quality=round(len(useful) / max(1, len(useful) + len(unnecessary)), 3),
                   needed_found=sum(need[n] for n in needed), needed_total=len(needed),
                   needed_detail={n: need[n] for n in needed},
                   repeated_calls=n_rep, repeated_detail=dup_list, cache_hits=hits,
                   tool_errors=sum(1 for r in events if r["kind"] == "tool" and r["status"] == "error"),
                   blocked_access=sum(1 for r in events if r["kind"] == "access" and r["status"] == "blocked"),
                   **planning(events), **parallelism(events),
                   model_calls=u.get("model_calls"), failed_model_calls=u.get("failed_calls"),
                   tool_calls=u.get("tool_calls"), input_tokens=u.get("input_tokens"),
                   output_tokens=u.get("output_tokens"), elapsed_seconds=u.get("elapsed_seconds"),
                   system=u.get("system"), model=u.get("model"))
        rows.append(res)
    return rows


def score_common(run_dir: Path) -> dict:
    trace = _trace(run_dir)
    result = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
    case = json.loads((run_dir / "case.json").read_text(encoding="utf-8"))
    lab = LABELS["common"].get(case["id"], {})
    sel = list(dict.fromkeys(selections(trace)))
    unnecessary = [s for s in sel if s in lab.get("unnecessary_tools", [])]
    n_rep, dup, hits = repeated(trace)
    return {"request": case["id"], "outcome": result["outcome"], "selections": sel,
            "unnecessary_selections": unnecessary, "repeated_calls": n_rep, "repeated_detail": dup,
            "cache_hits": hits, "tool_errors": sum(1 for r in trace if r["kind"] == "tool" and r["status"] == "error"),
            **planning(trace), **parallelism(trace),
            "model_calls": result["usage"]["model_calls"], "tool_calls": result["usage"]["tool_calls"],
            "input_tokens": result["usage"]["input_tokens"], "output_tokens": result["usage"]["output_tokens"],
            "elapsed_seconds": result["usage"]["elapsed_seconds"], "model": result["usage"]["model"]}


METRICS = ["task_success", "required_met", "items_met", "selection_quality", "needed_found", "plan_errors",
           "replans", "repairs", "repeated_calls", "cache_hits", "tool_errors", "model_calls", "tool_calls",
           "input_tokens", "output_tokens", "elapsed_seconds", "parallel_saving_seconds", "max_concurrent_steps",
           "unverified_citations", "verified_court_citations"]


def to_csv_rows(rows: list[dict], label: str, approach: str, trace_path: str) -> list[dict]:
    out = []
    for r in rows:
        for m in METRICS:
            if m not in r:
                continue
            v = r[m]
            denom = {"required_met": r.get("required_total"), "items_met": r.get("items_total"),
                     "needed_found": r.get("needed_total")}.get(m, "")
            out.append({"experiment": label, "task": "T1", "approach": approach, "changed_component": "orchestration",
                        "case_id": r["request"], "trial": 1, "model": r.get("model"), "budget": "20 calls/request",
                        "metric": m, "value": int(v) if isinstance(v, bool) else v, "count": "",
                        "denominator": denom, "input_tokens": r.get("input_tokens"),
                        "output_tokens": r.get("output_tokens"), "model_calls": r.get("model_calls"),
                        "tool_calls": r.get("tool_calls"), "elapsed_seconds": r.get("elapsed_seconds"),
                        "cost_usd_estimate": "", "raw_trace_path": trace_path, "note": ""})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["story", "common"])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--label", default="t1-dev")
    ap.add_argument("--approach", default="")
    ap.add_argument("--csv")
    ap.add_argument("--json-out")
    a = ap.parse_args()
    allrows = []
    for p in a.paths:
        rows = score_story(Path(p)) if a.kind == "story" else [score_common(Path(p))]
        for r in rows:
            print(json.dumps({k: r.get(k) for k in ["request", "system", "task_success", "required_met",
                                                     "required_total", "items_met", "items_total"] + METRICS[3:]
                              if k in r}, default=str))
        allrows += rows
        if a.csv:
            append_csv(to_csv_rows(rows, a.label, a.approach or (rows[0].get("system") if rows else ""), p),
                       Path(a.csv))
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(allrows, indent=1, default=str), encoding="utf-8")
