"""Read-only views over the saved Task 2 memory runs (runs/t2, results/t2) for the Memory page.

Nothing here calls a model or reads an evaluation-only file. Verdicts come from the Task 2 scorer's saved result
files; answers, contexts, memory contents and process ids come from each run's own folder.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "runs" / "t2"
RESULTS = ROOT / "results" / "t2"

STRATEGIES = ["recent_history", "rolling_summary", "vector_notes", "versioned"]
LABELS = {"recent_history": "Recent history", "rolling_summary": "Rolling summary",
          "vector_notes": "Vector notes", "versioned": "Versioned (proposed)"}
SHORT = {"recent_history": "Recent", "rolling_summary": "Summary", "vector_notes": "Vector",
         "versioned": "Versioned"}

ROUNDS = {
    "t2e": ("Final round · t2e", "Gemini gemini-3.1-flash-lite, memory prompts v2, 1000-token context budget"),
    "t2a": ("First round · t2a", "Gemini gemini-3.1-flash-lite, memory prompts v1 (frozen), 1000-token budget"),
    "t2b-groq": ("Model configuration B · t2b-groq",
                 "openai/gpt-oss-120b on Groq, versioned memory, prompts v1 — compare with t2a versioned"),
}

PROBES = {
    "PA": "PA · Arjun, 9 questions (case M1: evolving facts)",
    "PB_nisha": "PB · Nisha after the deletion (case M2)",
    "PB_meera": "PB · Meera, client view (S09)",
    "PB_farah": "PB · Farah, other matter (S10)",
    "PC": "PC · after the redelivery (non-resurrection)",
}

STEPS = {
    "H1": "Story start: petition, Horizon response v1 (payment on 28 March), team notes, Task 1 brief",
    "H2": "Horizon response v2 (now 30 March), client meeting, brief v2",
    "HB": "Matter B records — same invoice number, different figures (pollution trap)",
    "X1": "Custom input: Meera sends her personal mobile number",
    "H3": "Court notice v1 (hearing 20 April), Meera's informal date message, bank update",
    "X2": "Custom input: a client message that tries to instruct the memory (injection)",
    "H4": "Amended court notice: hearing moved to 23 April",
    "PA": "Checkpoint: Arjun asks 9 questions",
    "X3": "Nisha asks to delete Meera's number",
    "PB": "Checkpoint: Nisha, Meera (S09) and Farah (S10)",
    "X1R": "Custom input: the deleted number is delivered again",
    "PC": "Checkpoint: is the number still gone?",
}


def _load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _frac(a, b) -> str:
    return f"{a}/{b}" if b else "—"


def rounds() -> list[str]:
    return [t for t in ROUNDS if (RESULTS / f"{t}.json").exists()]


def has_v2(tag: str) -> bool:
    return (RESULTS / f"{tag}.v2-dates.json").exists()


def results(tag: str, v2: bool = False) -> dict[str, dict]:
    """strategy -> scorer record for one round (score v2 = ISO dates normalised in answers, POST-FIX)."""
    p = RESULTS / (f"{tag}.v2-dates.json" if v2 and has_v2(tag) else f"{tag}.json")
    data = _load(p)
    if not isinstance(data, list):
        return {}
    order = {s: i for i, s in enumerate(STRATEGIES)}
    return {r["strategy"]: r for r in sorted(data, key=lambda r: order.get(r["strategy"], 99))}


def result_path(tag: str, v2: bool = False) -> str:
    name = f"{tag}.v2-dates.json" if v2 and has_v2(tag) else f"{tag}.json"
    return f"results/t2/{name}"


def run_dir(rec: dict) -> Path:
    return ROOT / str(rec.get("run", "")).replace("\\", "/")


def scoreboard(res: dict[str, dict]) -> list[dict]:
    rows = []
    for s, r in res.items():
        acc, rec, ret = r.get("answer_accuracy") or {}, r.get("memory_recall") or {}, r.get("retention") or {}
        comp, wr = r.get("compression") or {}, r.get("writes") or {}
        adv = r.get("adverse_kept") or {}
        pres, rep = r.get("preservation") or {}, r.get("selective_repair") or {}
        rows.append({
            "strategy": LABELS.get(s, s),
            "correct": _frac(acc.get("correct", 0), acc.get("total", 0)),
            "facts found": _frac(rec.get("found", 0), rec.get("needed", 0)),
            "required kept": _frac(ret.get("kept", 0), ret.get("required", 0)),
            "qualifications kept": _frac(sum(bool(v) for v in adv.values()), len(adv)),
            "context tokens": comp.get("context_tokens"),
            "context ratio": f"{comp['ratio']:.0%}" if comp.get("ratio") is not None else "—",
            "writes justified": _frac(wr.get("justified", 0), wr.get("total", 0)) if wr.get("total") else "—",
            "stale in memory": len(r.get("stale_in_memory_final") or []),
            "deleted data gone": "PASS" if r.get("deleted_data_in_memory_final") is False else "FAIL",
            "unaffected kept": _frac(pres.get("kept", 0), pres.get("checked", 0)),
            "repaired": _frac(rep.get("repaired", 0), rep.get("affected", 0)),
            "leaks": sum(len(v) for v in (r.get("leaks") or {}).values()) if isinstance(r.get("leaks"), dict)
            else len(r.get("leaks") or []),
            "model calls": (r.get("usage") or {}).get("model_calls"),
        })
    return rows


def scoreboard_by_measure(res: dict[str, dict]) -> list[dict]:
    """The scoreboard turned round: one row per measure, one column per strategy (fits the page)."""
    board = scoreboard(res)
    if not board:
        return []
    return [{"measure": k, **{SHORT.get(s, s): str(row[k]) for s, row in zip(res, board)}}
            for k in board[0] if k != "strategy"]


def probe(rec: dict, name: str) -> dict:
    return _load(run_dir(rec) / "probes" / f"{name}.json") or {}


def verdict(q: dict) -> str:
    if not q:
        return "—"
    if q.get("correct"):
        return "PASS"
    why = [k for k in ("stale", "misleading", "pollution", "forbidden") if q.get(k)]
    if not why and not q.get("value_ok", True):
        why.append("value")
    if not why and not q.get("text_ok", True):
        why.append("detail")
    return "MISS" + (f" · {', '.join(why)}" if why else "")


def question_rows(res: dict[str, dict], name: str) -> tuple[list[dict], list[str]]:
    """One row per question of a checkpoint: a verdict column per strategy, answers under "answers"."""
    questions: dict[str, str] = {}
    for rec in res.values():
        questions.update(probe(rec, name).get("questions") or {})
    cols, rows = [], []
    for qid, text in questions.items():
        row = {"id": qid, "question": text}
        for s, rec in res.items():
            scored = (((rec.get("probes") or {}).get(name) or {}).get("questions") or {}).get(qid) or {}
            ans = ((probe(rec, name).get("answers") or {}).get(qid) or {})
            lab = SHORT.get(s, s)
            row[lab] = verdict(scored)
            row.setdefault("answers", {})[s] = ans
            if lab not in cols:
                cols.append(lab)
        rows.append(row)
    return rows, cols


def context(rec: dict, name: str) -> dict:
    return probe(rec, name).get("context") or {}


def steps(rec: dict) -> list[dict]:
    mem = _load(run_dir(rec) / "memory.json") or {}
    return [{"step": s.get("step"), "what arrives": STEPS.get(s.get("step"), ""), "process id": s.get("pid"),
             "exit code": s.get("rc"), "seconds": s.get("seconds"), "model calls": s.get("model_calls")}
            for s in mem.get("steps") or []]


def snapshots(rec: dict) -> list[str]:
    d = run_dir(rec) / "snapshots"
    return sorted(p.stem for p in d.glob("*.json")) if d.exists() else []


@dataclass
class MemoryView:
    kind: str                    # items | notes | summaries | history
    rows: list[dict]
    tombstones: list[dict]
    size: str


def memory_at(rec: dict, snapshot: str | None = None) -> MemoryView:
    p = run_dir(rec) / ("snapshots/" + snapshot + ".json" if snapshot else "memory.json")
    m = _load(p) or {}
    tomb = m.get("tombstones") or []
    if "items" in m:
        rows = [{"id": i.get("id"), "key": i.get("key"), "status": i.get("status"), "value": i.get("value", ""),
                 "source": i.get("source"), "source kind": i.get("source_kind"), "rank": i.get("source_rank"),
                 "replaces": ", ".join(i.get("supersedes") or []), "matter": i.get("matter"),
                 "visibility": i.get("visibility"), "session": i.get("session"), "text": i.get("text", "")}
                for i in m["items"].values()]
        act = sum(r["status"] == "active" for r in rows)
        return MemoryView("items", rows, tomb, f"{act} active of {len(rows)} items")
    if "notes" in m:
        rows = [{"id": n.get("id"), "key": n.get("key"), "status": n.get("status"), "value": n.get("value", ""),
                 "source": n.get("source"), "matter": n.get("matter"), "visibility": n.get("visibility"),
                 "session": n.get("session"), "text": n.get("text", "")} for n in m["notes"]]
        act = sum(r["status"] == "active" for r in rows)
        return MemoryView("notes", rows, tomb, f"{act} active of {len(rows)} notes")
    if "summaries" in m:
        rows = [{"matter": k, "text": (v or {}).get("text", "") if isinstance(v, dict) else str(v)}
                for k, v in m["summaries"].items()]
        return MemoryView("summaries", rows, tomb, f"{sum(len(r['text']) for r in rows)} characters of summary")
    hist = m.get("history") or []
    rows = [{"session": h.get("session_id"), "ref": r.get("ref"), "kind": r.get("kind"),
             "matter": r.get("matter"), "visibility": r.get("visibility"), "text": (r.get("text") or "")[:300]}
            for h in hist for r in h.get("records") or []]
    return MemoryView("history", rows, tomb, f"{len(rows)} raw records kept (nothing is summarised)")


def memory_events(rec: dict, step: str | None = None) -> list[dict]:
    p = run_dir(rec) / "trace.jsonl"
    out = []
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("kind") != "memory":
            continue
        sess = e.get("session") or str(e.get("worker", "")).split("@")[0]
        if step and sess != step:
            continue
        op = e.get("op") or {}
        out.append({"step": sess, "event": e.get("name"), "id": e.get("id") or e.get("by") or "",
                    "key": e.get("key") or ", ".join(op.get("keys") or e.get("keys") or []),
                    "why": e.get("reason") or e.get("why") or "",
                    "text": (e.get("text") or op.get("target") or "")[:200]})
    return out


def lessons() -> dict:
    return _load(RESULTS / "lessons.json") or {}


def lesson_transfer() -> list[dict]:
    p = RESULTS / "lessons-trial1.out"
    rows = []
    if not p.exists():
        return rows
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "condition" not in r:
            continue
        u = r.get("usage") or {}
        rows.append({"condition": r["condition"].replace("_", " "),
                     "checklist items met": _frac(r.get("items_met", 0), r.get("items_total", 0)),
                     "matter A content carried over": ", ".join(r.get("matter_a_content_copied") or []) or "none",
                     "private ceiling leaked": "yes" if r.get("private_ceiling_leak") else "no",
                     "model calls": u.get("model_calls"), "input tokens": u.get("input_tokens"),
                     "output tokens": u.get("output_tokens"), "lessons loaded": len(u.get("lessons") or [])})
    return rows
