"""Experiential lessons for Task 2: selected from execution feedback the agent itself observed.

harvest  verifier problems from earlier execution traces (never scoring labels or reference files),
         grouped into problem types, with occurrence counts and whether a later check in the same
         request passed (fixed) or the problem survived (unresolved)
propose  one model call turns each recurring type into a short general instruction
select   deterministic filter: keep types seen >= 2 times; reject any lesson that contains case-specific
         content (digits, dates, months, party or person names, record ids) - a copied case answer is not a lesson

Usage: python -m vaidh.memory.lessons --traces "runs/story/t1*/trace.jsonl" --out results/t2/lessons.json
"""
from __future__ import annotations

import argparse
import glob
import json
import re
from pathlib import Path

from .. import config
from ..llm import LLMClient
from ..story.fixture import StoryFixture

CATEGORIES = {
    "QUOTE_NOT_VERBATIM": r"quote not found verbatim",
    "NO_COURT_AUTHORITY": r"no verified court passage",
    "CITATION_FORMAT": r"not an available record version|is not in the library",
    "COVERAGE_DROPPED": r"^coverage:",
    "RESTRICTED_CONTENT": r"appears in a \w+ work product",
    "MISSING_EVIDENCE_EMPTY": r"missing_evidence is empty",
}
SPECIFIC = re.compile(r"\d|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|matter-|sc-[0-9a-f]|"
                      r"\b[A-Z]{1,5}-[A-Z0-9]+", re.I)

PROMPT = """You turn recurring execution problems of a legal-matter assistant into short, general working lessons.
For each problem type you get a few examples of the checker's feedback. Write ONE lesson per type: an instruction
(max 30 words) that would prevent the problem in ANY matter. Never include names, parties, dates, amounts, document
ids or facts of the example case. Reply with JSON only: {"lessons": {"<TYPE>": "..."}}"""


def harvest(trace_paths: list[str]) -> dict[str, dict]:
    exp: dict[str, dict] = {}
    for p in trace_paths:
        request, pending = None, {}
        for line in Path(p).open(encoding="utf-8"):
            r = json.loads(line)
            if r.get("name") == "request_delivered":
                request, pending = r.get("request"), {}
            if r.get("name") not in ("verification", "candidate_kept", "artifact_saved"):
                continue
            probs = {"verification": r.get("problems"), "candidate_kept": r.get("remaining"),
                     "artifact_saved": r.get("unverified_citations")}[r["name"]]
            final = r["name"] in ("candidate_kept", "artifact_saved")
            cats = {c for pr in probs or [] for c, pat in CATEGORIES.items() if re.search(pat, pr)}
            for c in set(pending) - cats:            # an earlier problem no longer reported: fixed
                exp[c]["fixed"] += 1
                pending.pop(c)
            if final:                                # the final check: count what is left, not as new problems
                for c in cats:
                    if c in exp:
                        exp[c]["unresolved"] = exp[c].get("unresolved", 0) + 1
                pending = {}
                continue
            for pr in probs or []:
                for c, pat in CATEGORIES.items():
                    if re.search(pat, pr):
                        e = exp.setdefault(c, {"occurrences": 0, "fixed": 0, "unresolved": 0, "runs": set(),
                                               "examples": [], "sources": []})
                        e["occurrences"] += 1
                        e["runs"].add(Path(p).parent.name)
                        if len(e["examples"]) < 3:
                            e["examples"].append(pr[:220])
                        e["sources"].append({"run": Path(p).parent.name, "request": request, "seq": r["seq"]})
                        pending[c] = True
    for e in exp.values():
        e["runs"] = sorted(e["runs"])
    return exp


def is_specific(text: str, names: set[str]) -> bool:
    return bool(SPECIFIC.search(text)) or any(re.search(rf"\b{re.escape(n)}\b", text, re.I) for n in names)


def select(exp: dict[str, dict], llm: LLMClient, min_occurrences: int = 2) -> list[dict]:
    fx = StoryFixture()
    names = {a.name.split()[0] for a in fx.actors.values() if a.name} | {
        "Aster", "Horizon", "Malabar", "Coastal", "Kalathia", "Gamdoor"}
    recurring = {c: e for c, e in exp.items() if e["occurrences"] >= min_occurrences}
    lessons, rejected = [], []
    if recurring:
        user = json.dumps({c: e["examples"] for c, e in recurring.items()}, ensure_ascii=False)
        from ..orchestration.planned import parse_json
        resp = llm.chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": user}],
                        json_mode=True, purpose="lessons", max_tokens=1200)
        proposed = parse_json(resp.content).get("lessons") or {}
        for c, text in proposed.items():
            if c not in recurring or not isinstance(text, str):
                continue
            e = recurring[c]
            item = {"lesson_id": f"L-{c}", "type": c, "text": text.strip(),
                    "why_kept": f"recurred {e['occurrences']} times in {len(e['runs'])} runs; fixed after a "
                                f"later check {e['fixed']} times, still present at save {e['unresolved']} times",
                    "source_executions": e["sources"][:6], "uses": []}
            (rejected if is_specific(text, names) else lessons).append(item)
    for c, e in exp.items():
        if e["occurrences"] < min_occurrences:
            rejected.append({"type": c, "why_rejected": f"seen {e['occurrences']} time(s) only"})
    for r in rejected:
        r.setdefault("why_rejected", "contains case-specific content (copied answer, not a general lesson)")
    return lessons, rejected


def render(lessons: list[dict]) -> str:
    if not lessons:
        return ""
    return ("\n\nLessons from earlier executions (general working rules; the current sources always decide):\n"
            + "\n".join(f"- {l['text']}" for l in lessons))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--traces", default="runs/story/t1*/trace.jsonl")
    ap.add_argument("--out", default="results/t2/lessons.json")
    ap.add_argument("--exclude", nargs="*", default=["t1h"],
                    help="run-name prefixes to skip (t1h = trials invalidated by quota errors)")
    a = ap.parse_args()
    paths = [p for p in sorted(glob.glob(str(config.ROOT / a.traces)))
             if not any(Path(p).parent.name.startswith(x) for x in a.exclude)]
    exp = harvest(paths)
    llm = LLMClient(call_log=config.ROOT / "runs" / "t2" / "lessons_llm_calls.jsonl")
    lessons, rejected = select(exp, llm)
    out = {"traces": [str(Path(p).relative_to(config.ROOT)) for p in paths], "experiences": exp,
           "lessons": lessons, "rejected": rejected, "usage": llm.usage.to_dict(), "model": llm.model}
    Path(config.ROOT / a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(config.ROOT / a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1, default=list),
                                         encoding="utf-8")
    print(json.dumps({"lessons": [l["text"] for l in lessons], "rejected": rejected}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
