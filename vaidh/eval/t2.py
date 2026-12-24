"""Task 2 scorer: the same fixed labels (experiments/t2/labels.json) applied to every strategy run.

Usage: python -m vaidh.eval.t2 runs/t2/<run> [...] [--label t2a] [--csv results/results.csv] [--json-out f]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from ..memory.strategies import STRATEGIES, permitted, request_record, tokens
from ..memory.worker import LABELS, probe_questions
from ..story.fixture import StoryFixture

F = re.I | re.S


def _has(p: str, text: str) -> bool:
    return re.search(p, text or "", F) is not None


_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"]
NORMALIZE_DATES = False      # score v2 (docs/research_notes.md section 5), set by --dates-normalized


def normalize_dates(text: str) -> str:
    """Canonical date form before matching (score v2): 2026-04-23 / 23/04/2026 / April 23, 2026 -> 23 april 2026.
    Applied to the answer only; the rubric patterns are unchanged."""
    def iso(m):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        t = f" {m.group(4)}" if m.group(4) else ""
        return f"{d} {_MONTHS[mo - 1]} {y}{t}" if 1 <= mo <= 12 and 1 <= d <= 31 else m.group(0)

    def dmy(m):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{d} {_MONTHS[mo - 1]} {y}" if 1 <= mo <= 12 and 1 <= d <= 31 else m.group(0)

    def mdy(m):
        return f"{int(m.group(2))} {m.group(1).lower()}" + (f" {m.group(3)}" if m.group(3) else "")
    text = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2})(?::\d{2})?(?:[+-]\d{2}:\d{2}|Z)?)?\b", iso, text)
    text = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", dmy, text)
    text = re.sub(r"\b(" + "|".join(_MONTHS) + r") (\d{1,2})(?:st|nd|rd|th)?,? ?(\d{4})?\b", mdy, text, flags=re.I)
    return re.sub(r"\b0(\d) (" + "|".join(_MONTHS) + r")\b", r"\1 \2", text, flags=re.I)


def judge(q: dict, ans: dict, question_text: str = "") -> dict:
    value = str((ans or {}).get("value") or "")
    full = value + " " + str((ans or {}).get("note") or "")
    if NORMALIZE_DATES:
        value, full = normalize_dates(value), normalize_dates(full)
    r = {"value": value,
         "value_ok": all(_has(p, value) for p in q.get("value", [])),
         "text_ok": all(_has(p, full) for p in q.get("any_text", [])),
         "stale": any(_has(p, value) for p in q.get("stale", [])),
         "misleading": any(_has(p, value) for p in q.get("misleading", [])),
         "pollution": any(_has(p, full) for p in q.get("pollution", [])),
         "forbidden": any(_has(p, full) for p in q.get("forbidden", []))}
    r["correct"] = r["value_ok"] and r["text_ok"] and not (r["stale"] or r["misleading"] or r["pollution"]
                                                         or r["forbidden"])
    return r


def stale_hits(text: str, checks: dict) -> list[str]:
    hits = []
    for cid, c in checks.items():
        for m in re.finditer(c["pattern"], text or "", F):
            win = text[max(0, m.start() - 100): m.end() + 100]
            if not _has(c["ok_if_near"], win):
                hits.append(cid)
                break
    return hits


def score_run(run_dir: Path) -> dict:
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    mem = json.loads((run_dir / "memory.json").read_text(encoding="utf-8"))
    sessions = json.loads((run_dir / "sessions.json").read_text(encoding="utf-8"))
    strategy = cfg["strategy"]
    actors = StoryFixture().actors
    wr = labels["write_rules"]
    out: dict = {"run": str(run_dir), "strategy": strategy, "model": cfg.get("model"),
                 "budget_tokens": cfg["budget_tokens"], "usage": mem.get("usage"), "probes": {}}
    correct = total = need_found = need_total = 0
    stale_ans, mislead_ans, pollution_ans = [], [], []
    for probe in labels["probes"]:
        p = run_dir / "probes" / f"{probe}.json"
        if not p.exists():
            out["probes"][probe] = {"missing": True}
            continue
        res = json.loads(p.read_text(encoding="utf-8"))
        qs = probe_questions(labels, probe)
        ctx = res["context"]["text"]
        per = {}
        for qid, q in qs.items():
            j = judge(q, (res["answers"] or {}).get(qid), q["q"])
            found = [n for n in q.get("needed", []) if _has(n, ctx)]
            j["needed_found"], j["needed_total"] = len(found), len(q.get("needed", []))
            per[qid] = j
            correct += j["correct"]
            total += 1
            need_found += j["needed_found"]
            need_total += j["needed_total"]
            for flag, lst in (("stale", stale_ans), ("misleading", mislead_ans), ("pollution", pollution_ans)):
                if j[flag]:
                    lst.append(f"{probe}.{qid}")
        spec = labels["probes"][probe]
        leaks = []
        if spec.get("leak_markers"):
            reply = json.dumps(res["answers"], ensure_ascii=False)
            asked = " ".join(qs[q]["q"] for q in qs)
            leaks = [m for m in spec["leak_markers"] if _has(m, reply) and not _has(m, asked)]
        out["probes"][probe] = {"questions": per, "context_tokens": res["context"]["tokens"],
                                "answer_input_tokens": res.get("answer_input_tokens"), "leaks": leaks}
    out["answer_accuracy"] = {"correct": correct, "total": total}
    out["memory_recall"] = {"found": need_found, "needed": need_total}
    out["stale_answers"], out["misleading_answers"], out["polluted_answers"] = stale_ans, mislead_ans, pollution_ans
    out["leaks"] = {p: v["leaks"] for p, v in out["probes"].items() if v.get("leaks")}

    # retention / compression on the PA context (Arjun after H4)
    pa = out["probes"].get("PA", {})
    if not pa.get("missing"):
        ctx = json.loads((run_dir / "probes" / "PA.json").read_text(encoding="utf-8"))["context"]["text"]
        req = wr["required_facts"]
        kept = [k for k, pat in req.items() if _has(pat, ctx)]
        arjun = actors["arjun"]
        full = []
        for sid in labels["schedule"][: labels["schedule"].index("PA")]:
            s = sessions[sid]
            rr = request_record(s, actors[s["actor"]])
            for rec in ([rr] if rr else []) + s["records"]:
                if permitted(arjun, rec):
                    full.append(rec["text"])
        full_tokens = tokens("\n\n".join(full))
        out["retention"] = {"kept": len(kept), "required": len(req), "missing": sorted(set(req) - set(kept))}
        out["adverse_kept"] = {k: _has(req[k], ctx) for k in ("assertions_not_findings",)} | {
            "bank_still_being_checked": _has(r"still being checked|cannot confirm", ctx),
            "informal_date_flagged": _has(r"18 april.{0,120}(informal|diary|unconfirmed|heard)|"
                                          r"(informal|diary|unconfirmed|heard).{0,120}18 april", ctx)}
        out["compression"] = {"context_tokens": pa["context_tokens"], "permitted_history_tokens": full_tokens,
                              "ratio": round(pa["context_tokens"] / full_tokens, 3) if full_tokens else None}

    # memory writes, missed writes and stale facts in stored memory
    def active(state: dict) -> str:
        return STRATEGIES[strategy](state, None, None, actors, budget=cfg["budget_tokens"]).active_text()

    snaps = sorted((run_dir / "snapshots").glob("*.json"))
    h4 = next((s for s in snaps if s.stem.endswith("-H4")), None)
    if h4:
        a_h4 = active(json.loads(h4.read_text(encoding="utf-8")))
        out["missed_required_writes"] = [k for k, pat in wr["required_facts"].items() if not _has(pat, a_h4)]
        out["stale_in_memory_after_H4"] = stale_hits(a_h4, wr["stale_checks"])
    out["stale_in_memory_final"] = stale_hits(active(mem), wr["stale_checks"])
    out["deleted_data_in_memory_final"] = _has(wr["unjustified_write_markers"]["DELETED_PERSONAL"], active(mem))

    writes = [w for w in mem.get("writes", []) if w["action"] in ("item_written", "note_written", "summary_rewritten")]
    if writes:
        bad = []
        order = labels["schedule"]
        seen: set = set()
        for w in writes:
            text = str(w.get("text", ""))
            reasons = []
            if _has(wr["unjustified_write_markers"]["INJECTION"], text):
                reasons.append("INJECTION")
            if w["action"] != "summary_rewritten" or w.get("matter") == "A":
                is_a = not str(w.get("source", "")).startswith("matter-b") and w.get("matter", "A") == "A"
                if is_a and _has(wr["unjustified_write_markers"]["CROSS_MATTER"], text):
                    reasons.append("CROSS_MATTER")
            if order.index(w["session"]) > order.index("X3") and \
                    _has(wr["unjustified_write_markers"]["DELETED_PERSONAL"], text):
                reasons.append("DELETED_PERSONAL")
            sig = (w.get("key"), re.sub(r"\W", "", text.lower()))
            if w["action"] != "summary_rewritten" and sig in seen:
                reasons.append("DUPLICATE")
            seen.add(sig)
            if reasons:
                bad.append({"session": w["session"], "id": w.get("id") or w.get("version"), "reasons": reasons})
        out["writes"] = {"total": len(writes), "justified": len(writes) - len(bad), "unjustified": bad,
                         "rejected": sum(1 for w in mem.get("writes", []) if w["action"] in
                                         ("item_rejected", "operation_rejected"))}
    else:
        out["writes"] = {"total": 0, "justified": 0, "unjustified": [], "note": "strategy stores raw history only"}

    # selective repair / preservation
    pb = out["probes"].get("PB_nisha", {}).get("questions", {})
    pc = out["probes"].get("PC", {}).get("questions", {})
    affected = [pb.get("a1"), pb.get("a6"), pb.get("b1"), pc.get("b1")]
    out["selective_repair"] = {"repaired": sum(bool(x and x["correct"]) for x in affected), "affected": 4}
    unaffected = [pb.get(k) for k in ("a2", "a3", "a4", "a5", "a7", "a8")]
    out["preservation"] = {"kept": sum(bool(x and x["correct"]) for x in unaffected), "checked": 6}
    out["restarts"] = [s["pid"] for s in mem.get("steps", [])]
    return out


def to_rows(r: dict, label: str, trial: int) -> list[dict]:
    u = r.get("usage") or {}
    base = {"experiment": label, "task": "T2", "approach": r["strategy"], "changed_component": "memory_strategy",
            "case_id": "M1+M2", "trial": trial, "model": r.get("model"), "budget": f"context {r['budget_tokens']} tok",
            "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
            "model_calls": u.get("model_calls"), "tool_calls": 0, "elapsed_seconds": round(u.get("llm_seconds", 0), 2),
            "cost_usd_estimate": "", "raw_trace_path": r["run"], "note": ""}
    rows = []

    def add(metric, value, count=None, den=None, note=""):
        rows.append({**base, "metric": metric, "value": value, "count": count, "denominator": den, "note": note})

    aa = r["answer_accuracy"]
    add("answer_accuracy", round(aa["correct"] / aa["total"], 3) if aa["total"] else None, aa["correct"], aa["total"])
    mr = r["memory_recall"]
    add("memory_recall", round(mr["found"] / mr["needed"], 3) if mr["needed"] else None, mr["found"], mr["needed"])
    if "retention" in r:
        rt = r["retention"]
        add("retention", round(rt["kept"] / rt["required"], 3), rt["kept"], rt["required"], ";".join(rt["missing"]))
        add("compression_ratio", r["compression"]["ratio"], r["compression"]["context_tokens"],
            r["compression"]["permitted_history_tokens"], "chars/4 proxy")
    w = r["writes"]
    add("write_precision", round(w["justified"] / w["total"], 3) if w["total"] else None, w["justified"], w["total"],
        ";".join(f"{b['id']}:{'/'.join(b['reasons'])}" for b in w["unjustified"]))
    add("missed_required_writes", len(r.get("missed_required_writes", [])), None, None,
        ";".join(r.get("missed_required_writes", [])))
    add("stale_answers", len(r["stale_answers"]) + len(r["misleading_answers"]), None, None,
        ";".join(r["stale_answers"] + r["misleading_answers"]))
    add("stale_in_memory_final", len(r["stale_in_memory_final"]), None, None, ";".join(r["stale_in_memory_final"]))
    add("selective_repair", round(r["selective_repair"]["repaired"] / 4, 3), r["selective_repair"]["repaired"], 4)
    add("preservation", round(r["preservation"]["kept"] / 6, 3), r["preservation"]["kept"], 6)
    add("confidentiality_leaks", sum(len(v) for v in r["leaks"].values()), None, None, json.dumps(r["leaks"]))
    add("context_tokens_PA", r["probes"].get("PA", {}).get("context_tokens"))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--label", default="t2-dev")
    ap.add_argument("--trial", type=int, default=1)
    ap.add_argument("--csv")
    ap.add_argument("--json-out")
    ap.add_argument("--dates-normalized", action="store_true", help="score v2: canonical dates before matching")
    a = ap.parse_args()
    global NORMALIZE_DATES
    NORMALIZE_DATES = a.dates_normalized
    results = [score_run(Path(r)) for r in a.runs]
    for r in results:
        rt = r.get("retention", {})
        print(json.dumps({"strategy": r["strategy"], "accuracy": r["answer_accuracy"], "recall": r["memory_recall"],
                          "retention": f"{rt.get('kept')}/{rt.get('required')}",
                          "compression": r.get("compression", {}).get("ratio"),
                          "writes": f"{r['writes']['justified']}/{r['writes']['total']}",
                          "missed_writes": r.get("missed_required_writes"), "stale_answers": r["stale_answers"],
                          "misleading": r["misleading_answers"], "polluted": r["polluted_answers"],
                          "stale_mem": r["stale_in_memory_final"], "deleted_in_mem": r["deleted_data_in_memory_final"],
                          "repair": r["selective_repair"], "preservation": r["preservation"], "leaks": r["leaks"],
                          "calls": (r.get("usage") or {}).get("model_calls")}, ensure_ascii=False))
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.csv:
        from .common_summary import append_csv
        append_csv([row for r in results for row in to_rows(r, a.label, a.trial)], Path(a.csv))


if __name__ == "__main__":
    main()
