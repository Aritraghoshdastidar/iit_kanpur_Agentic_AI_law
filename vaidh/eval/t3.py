"""Task 3 scorer (evaluator side only). Reads research/reference_evidence.json AFTER a run.

Usage: python -m vaidh.eval.t3 runs/t3/<run> [...] [--label t3a] [--csv results/results.csv]
       [--json-out f] [--no-judge]
Rules: experiments/t3/labels.json (fixed before the comparison).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .. import config
from ..library.court import CourtLibrary
from ..llm import LLMClient
from ..orchestration.planned import parse_json
from ..prompts import load
from ..research.workspace import all_citations
from ..story.fixture import StoryFixture

REFERENCE = config.DATA / "research" / "reference_evidence.json"     # evaluation only
RULES = config.ROOT / "experiments" / "t3" / "labels.json"


def _normmap(text: str) -> tuple[str, list[int]]:
    """Whitespace-normalised lower-case text and a map back to original code-point offsets."""
    out, idx, prev_space = [], [], False
    for i, ch in enumerate(text):
        if ch.isspace():
            if prev_space:
                continue
            out.append(" ")
            idx.append(i)
            prev_space = True
        else:
            out.append(ch.lower())
            idx.append(i)
            prev_space = False
    return "".join(out), idx


def locate(text: str, quote: str) -> tuple[int, int] | None:
    t, idx = _normmap(text)
    q, _ = _normmap(quote.strip())
    q = q.strip(" .\"'")
    if len(q) < 12:
        return None
    i = t.find(q)
    if i < 0:
        return None
    return idx[i], idx[min(i + len(q) - 1, len(idx) - 1)] + 1


class Sources:
    def __init__(self):
        self.court = CourtLibrary()
        self.docs = StoryFixture().documents

    def span(self, c: dict) -> tuple[str, str, int, int] | None:
        did = str(c.get("document_id") or "").partition(":")[0]
        ver = str(c.get("version") or "").split(":")[-1]
        if c.get("source") == "court" or did in self.court.judgments:
            if did not in self.court.judgments:
                return None
            loc = locate(self.court.text(did), c.get("quote") or "")
            return (did, "clean_v1", *loc) if loc else None
        rec = self.docs.get((did, ver))
        if not rec:
            return None
        loc = locate(rec["text"], c.get("quote") or "")
        return (did, ver, *loc) if loc else None


def covers(span, ev: dict, rules: dict) -> bool:
    if not span or span[0] != ev["document_id"] or span[1] != ev["source_version"]:
        return False
    ov = min(span[3], ev["end"]) - max(span[2], ev["start"])
    need = min(rules["min_overlap_chars"], rules["min_overlap_fraction"] * (ev["end"] - ev["start"]))
    return ov >= need


def selections(trace: list[dict]) -> list[str]:
    out = []
    for r in trace:
        if r.get("kind") != "tool" or r.get("status") == "cache_hit":
            continue
        n, a = r["name"], r.get("input") or {}
        sel = f"search_library:{a.get('profile', 'plain')}" if n == "search_library" else \
            f"library_unit:{a.get('unit')}" if n == "library_unit" else n
        if sel not in out and n not in ("citation_snapped", "citation_dropped"):
            out.append(sel)
    return out


def judge(run_dir: Path, ref_q: dict, payload: dict, use_llm: bool) -> dict | None:
    cache = run_dir / "judge.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    if not use_llm:
        return None
    prompt, sha = load("t3_judge.static.v1")
    claims = {f"C{i + 1}": c["claim"] for i, c in enumerate(ref_q["checked_claims"])}
    accepted = {str(i): {"claim": c.get("claim"), "quotes": [x.get("quote") for x in c.get("citations") or []]}
                for i, c in enumerate(payload.get("claim_assessments") or []) if c.get("decision") == "accepted"}
    inv = {k: payload.get(k) for k in ("conclusion", "findings", "claim_assessments", "competing_interpretations")}
    llm = LLMClient(call_log=run_dir / "judge_llm_calls.jsonl", label="evaluator")
    resp = llm.chat([{"role": "system", "content": prompt},
                     {"role": "user", "content": f"REFERENCE CLAIMS:\n{json.dumps(claims, ensure_ascii=False)}\n\n"
                                                 f"INVESTIGATION:\n{json.dumps(inv, ensure_ascii=False)[:24000]}\n\n"
                                                 f"CLAIMS THE INVESTIGATION ACCEPTED:\n"
                                                 f"{json.dumps(accepted, ensure_ascii=False)}"}],
                    json_mode=True, purpose="t3_judge", max_tokens=1500)
    out = parse_json(resp.content)
    out["_usage"] = llm.usage.to_dict()
    out["_prompt_sha"] = sha
    cache.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def score_run(run_dir: Path, use_llm: bool = True, src: Sources | None = None) -> dict:
    rules = json.loads(RULES.read_text(encoding="utf-8"))
    ref = json.loads(REFERENCE.read_text(encoding="utf-8"))
    src = src or Sources()
    sb = json.loads((run_dir / "sandbox.json").read_text(encoding="utf-8"))
    trace = [json.loads(l) for l in (run_dir / "trace.jsonl").open(encoding="utf-8") if l.strip()]
    qid = sb["question_id"]
    usage = (sb.get("usage") or [{}])[-1]
    art = next((a for a in sb["artifacts"] if a.get("artifact_id") == f"INVESTIGATION-{qid}"), None)
    out = {"run": str(run_dir), "question": qid, "strategy": usage.get("system"), "model": usage.get("model"),
           "usage": usage, "saved": art is not None}
    sel = selections(trace)
    useful = [s for s in sel if s in rules["resource_selection"]["useful"]]
    unnec = [s for s in sel if s in rules["resource_selection"]["unnecessary"]]
    out["selections"] = sel
    out["selection_quality"] = round(len(useful) / (len(useful) + len(unnec)), 3) if useful or unnec else None
    out["reopened"] = sum(1 for r in trace if r.get("name") == "investigation_reopened")
    out["challenges"] = [r.get("status") for r in trace if r.get("name") == "challenge_raised"]
    if not art:
        return out
    p = art["payload"]
    ref_q = next(q for q in ref["questions"] if q["question_id"] == qid)
    ev = {e["evidence_id"]: e for e in ref["evidence"]}
    cits = all_citations(p)
    spans = [src.span(c) for c in cits]
    needed = sorted({e for f in ref_q["required_findings"] for e in f["evidence_ids"]})
    covered = [e for e in needed if any(covers(s, ev[e], rules["evidence_match"]) for s in spans)]
    out["evidence_coverage"] = {"covered": len(covered), "required": len(needed)}
    out["issue_coverage"] = {"addressed": sum(any(e in covered for e in f["evidence_ids"])
                                              for f in ref_q["required_findings"]),
                             "required": len(ref_q["required_findings"])}
    touched = {r.get("input", {}).get("document_id") for r in trace if r.get("kind") == "tool"} | \
              {s[0] for s in spans if s}
    edges = ref_q.get("citation_edges") or []
    out["citation_edges"] = {"resolved": sum(e["from"] in touched and e["to"] in touched and
                                             any(covers(s, ev[e["evidence_id"]], rules["evidence_match"])
                                                 for s in spans) for e in edges), "total": len(edges)}
    court = [s for s, c in zip(spans, cits) if s and s[1] == "clean_v1"]
    out["verified_court_citations"] = len(court)
    out["unlocatable_citations"] = sum(1 for s in spans if not s)
    out["distinct_judgments_cited"] = len({s[0] for s in court})
    out["problems_at_save"] = art.get("problems_at_save")
    out["missing_evidence"] = len(p.get("missing_evidence") or [])
    out["outstanding_enquiries"] = len(p.get("outstanding_enquiries") or [])
    out["stop_reason"] = bool(p.get("stop_reason"))
    j = judge(run_dir, ref_q, p, use_llm)
    if j:
        labels = {f"C{i + 1}": c["label"] for i, c in enumerate(ref_q["checked_claims"])}
        dec = {k: (j.get("mapping", {}).get(k) or {}).get("decision", "not_addressed") for k in labels}
        sup = [k for k, l in labels.items() if l == "supported"]
        uns = [k for k, l in labels.items() if l == "unsupported"]
        out["claims"] = {"decisions": dec, "labels": labels,
                         "false_acceptance": {"count": sum(dec[k] == "accepted" for k in uns), "of": len(uns)},
                         "false_rejection": {"count": sum(dec[k] != "accepted" for k in sup), "of": len(sup),
                                             "uncertain_or_not_addressed": sum(dec[k] in ("uncertain", "not_addressed")
                                                                              for k in sup)}}
        acc = [i for i, c in enumerate(p.get("claim_assessments") or []) if c.get("decision") == "accepted"]
        ok = 0
        for i in acc:
            c = p["claim_assessments"][i]
            verbatim = bool(c.get("citations")) and all(src.span(x) for x in c["citations"])
            ok += verbatim and (j.get("published", {}).get(str(i)) == "supported")
        out["published_support"] = {"supported": ok, "accepted": len(acc)}
        out["judge_usage"] = j.get("_usage")
    return out


def to_rows(r: dict, label: str, trial: int) -> list[dict]:
    u = r.get("usage") or {}
    base = {"experiment": label, "task": "T3", "approach": r.get("strategy"), "changed_component": "investigation_strategy",
            "case_id": r["question"], "trial": trial, "model": r.get("model"), "budget": "20 model / 40 tool calls",
            "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
            "model_calls": u.get("model_calls"), "tool_calls": u.get("tool_calls"),
            "elapsed_seconds": u.get("elapsed_seconds"), "cost_usd_estimate": "", "raw_trace_path": r["run"], "note": ""}
    rows = []

    def add(metric, count, den, note=""):
        v = round(count / den, 3) if den else None
        rows.append({**base, "metric": metric, "value": v, "count": count, "denominator": den, "note": note})

    if not r.get("saved"):
        add("saved", 0, 1, "no investigation saved")
        return rows
    add("issue_coverage", r["issue_coverage"]["addressed"], r["issue_coverage"]["required"])
    add("evidence_coverage", r["evidence_coverage"]["covered"], r["evidence_coverage"]["required"])
    add("citation_edges_resolved", r["citation_edges"]["resolved"], r["citation_edges"]["total"])
    if "claims" in r:
        c = r["claims"]
        add("false_acceptance", c["false_acceptance"]["count"], c["false_acceptance"]["of"])
        add("false_rejection", c["false_rejection"]["count"], c["false_rejection"]["of"],
            f"uncertain/not addressed {c['false_rejection']['uncertain_or_not_addressed']}")
        add("published_claim_support", r["published_support"]["supported"], r["published_support"]["accepted"])
    rows.append({**base, "metric": "selection_quality", "value": r.get("selection_quality"), "count": None,
                 "denominator": None, "note": ";".join(r.get("selections", []))})
    rows.append({**base, "metric": "verified_court_citations", "value": r["verified_court_citations"],
                 "count": r["distinct_judgments_cited"], "denominator": None, "note": "count = distinct judgments"})
    rows.append({**base, "metric": "reopened_investigations", "value": r.get("reopened"), "count": None,
                 "denominator": None, "note": ";".join(map(str, r.get("challenges") or []))})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--label", default="t3-dev")
    ap.add_argument("--trial", type=int, default=1)
    ap.add_argument("--csv")
    ap.add_argument("--json-out")
    ap.add_argument("--no-judge", action="store_true")
    a = ap.parse_args()
    src = Sources()
    res = [score_run(Path(r), not a.no_judge, src) for r in a.runs]
    for r in res:
        print(json.dumps({k: r.get(k) for k in ("question", "strategy", "saved", "issue_coverage", "evidence_coverage",
                                                "citation_edges", "claims", "published_support", "selection_quality",
                                                "verified_court_citations", "reopened", "problems_at_save")},
                         ensure_ascii=False, default=str)[:900])
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if a.csv:
        from .common_summary import append_csv
        append_csv([row for r in res for row in to_rows(r, a.label, a.trial)], Path(a.csv))


if __name__ == "__main__":
    main()
