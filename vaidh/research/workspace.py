"""Task 3 investigation workspace: one research question, its trusted actor, ONLY the listed client source
versions, and the public court library with all eight NLP units.

Built on the story workspace (same tools, permissions, citation check and leak guard) plus:
  find_case            resolve a case name (e.g. from the citations unit) to a library document id
  save_investigation   structured output: issues, enquiry plan, evidence-linked findings, competing
                       interpretations, claim assessments (accepted / rejected / uncertain), missing evidence,
                       outstanding enquiries, uncertainty and the stopping decision
The evaluation-only reference file is never read here.
"""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

from .. import config
from ..story.workspace import CITATION, READ_ONLY, TOOLS, VIS_RANK, StoryState, StoryWorkspace, _fn, _norm

S = {"type": "string"}
QUESTIONS = config.DATA / "research" / "questions.jsonl"

FIND_CASE = _fn("find_case", "Resolve a case name or party names (for example from the citations unit) to "
                "judgments in the library. Returns up to 5 candidates with ids, titles and dates.",
                {"name": S}, ["name"])

FIND_IN = _fn("find_in_judgment", "Search INSIDE one judgment (like Ctrl-F by meaning): ranks every passage of "
              "three consecutive sentences by word match and meaning against your query and returns the best "
              "places with start/end offsets and a short preview. Then read them with read_judgment(start, end).",
              {"document_id": S, "query": S, "k": {"type": "integer"}}, ["document_id", "query"])

CITED = {"type": "array", "items": CITATION}
SAVE_INVESTIGATION = _fn(
    "save_investigation",
    "Save the checked investigation. Every finding and accepted claim cites exact quotes (court: document_id + "
    "version clean_v1 + quote copied from read_judgment text; client: document_id + version as listed). "
    "Assess the proposition in the question and any offered passage as claims. Use 'uncertain' when the evidence "
    "cannot decide. stop_reason explains why further enquiry was not worthwhile within the budget.",
    {"conclusion": S,
     "issues": {"type": "array", "items": S},
     "enquiry_plan": {"type": "array", "items": S},
     "findings": {"type": "array", "items": {"type": "object", "properties": {
         "finding": S, "stance": {"type": "string", "enum": ["supports_proposition", "against_proposition",
                                                           "qualifies", "factual"]}, "citations": CITED},
         "required": ["finding", "citations"]}},
     "competing_interpretations": {"type": "array", "items": {"type": "object", "properties": {
         "interpretation": S, "strength": S, "citations": CITED}, "required": ["interpretation"]}},
     "claim_assessments": {"type": "array", "items": {"type": "object", "properties": {
         "claim": S, "decision": {"type": "string", "enum": ["accepted", "rejected", "uncertain"]},
         "reason": S, "citations": CITED}, "required": ["claim", "decision", "reason"]}},
     "missing_evidence": {"type": "array", "items": S},
     "outstanding_enquiries": {"type": "array", "items": S},
     "uncertainty": S, "stop_reason": S,
     "visibility": {"type": "string", "enum": ["matter_shared", "team_internal", "lawyer_private"]}},
    ["conclusion", "issues", "findings", "competing_interpretations", "claim_assessments", "missing_evidence",
     "outstanding_enquiries", "stop_reason"])


def load_questions() -> dict[str, dict]:
    return {q["question_id"]: q for q in map(json.loads, QUESTIONS.open(encoding="utf-8"))}


def all_citations(payload: dict) -> list[dict]:
    out = list(payload.get("citations") or [])
    for key in ("findings", "competing_interpretations", "claim_assessments"):
        for x in payload.get(key) or []:
            out += [c for c in (x.get("citations") or []) if isinstance(c, dict)]
    return out


class InvestigationState(StoryState):
    """A fresh sandbox per run whose available client records are exactly the question's context versions."""

    def __init__(self, run_dir: Path, question: dict):
        super().__init__(run_dir)
        if not self.s.get("question_id"):
            self.s["available"] = [list(v.split(":")) for v in question["context_versions"]]
            self.s["question_id"] = question["question_id"]
            self.controls.data["clock"] = "2026-04-07T12:00:00+05:30"
            self.controls.data["active_actor"] = question["actor_id"]
            self.save()


class InvestigationWorkspace(StoryWorkspace):
    read_only_tools = READ_ONLY | {"find_case", "find_in_judgment"}

    def __init__(self, state: InvestigationState, question: dict, unavailable_tools: set[str] | None = None,
                 unavailable_units: set[str] | None = None):
        self.q = question
        req = {"request_id": question["question_id"], "actor_id": question["actor_id"],
               "issued_at": state.controls.data["clock"], "text": question["question"]}
        super().__init__(state, req, unavailable_tools, unavailable_units)

    # -------------------------------------------------------------- identity
    def request(self) -> str:
        a, q = self.actor, self.q
        txt = (f"Research question {q['question_id']} from {a.name} ({a.actor_id}): {q['question']}\n"
               f"Trusted scope: matters {list(a.allowed_matters)}, visibility {list(a.allowed_visibility)}.\n"
               f"Client source versions available for this question: {q['context_versions']}.")
        for did in q.get("seed_document_ids") or []:
            txt += f"\nSaved lead: {did} ({self.court.judgments[did]['title']})."
        op = q.get("offered_passage")
        if op:
            qt = self.court.quote(op["document_id"], op["start"], op["end"])
            txt += (f"\nOffered passage (a challenge input, NOT a checked authority): {op['document_id']} "
                    f"({self.court.judgments[op['document_id']]['title']}) clean_v1 [{op['start']}:{op['end']}]: "
                    f"\"{qt['text']}\". Read its surrounding text before assessing what it supports.")
        return txt

    def domain_rules(self) -> str:
        return (super().domain_rules() + " This is a research-only input: no court notice or later message exists "
                "for it. Court citations must use version clean_v1 with text copied from read_judgment. Separate "
                "what a judgment decided (reasoning/outcome) from what parties argued. Generated units (summaries, "
                "conclusions, roles, citations) are aids for finding passages, not evidence.")

    # ------------------------------------------------------------------ tools
    def tools(self) -> list[dict]:
        return [t for n, t in {**TOOLS, "find_case": FIND_CASE, "find_in_judgment": FIND_IN}.items()
                if n not in self.unavailable_tools and n not in ("list_work",)]

    def call_tool(self, name: str, args: dict) -> dict:
        if name == "find_in_judgment" and name not in self.unavailable_tools:
            with self.st.lock:
                self.tool_calls += 1
            try:
                out, status = find_in_judgment(self.court, self.rag, **(args or {})), "ok"
            except (KeyError, TypeError, ValueError) as e:
                out, status = {"error": str(e)}, "error"
            self.tracer.emit("tool", name, status=status, input=args,
                             output={"places": [{k: p[k] for k in ("start", "end", "score")}
                                                for p in out.get("places", [])]})
            return out
        if name == "find_case":
            with self.st.lock:
                self.tool_calls += 1
            out = self._t_find_case(**(args or {}))
            self.tracer.emit("tool", "find_case", input=args, output={"candidates": out["candidates"]})
            return out
        return super().call_tool(name, args)

    def _t_find_case(self, name: str) -> dict:
        n = _norm(name)
        words = set(re.findall(r"[a-z]{4,}", n)) - {"state", "union", "india", "others", "anr", "ors"}
        scored = []
        for did, j in self.court.judgments.items():
            t = _norm(j["title"])
            tw = set(re.findall(r"[a-z]{4,}", t))
            s = difflib.SequenceMatcher(None, n, t).ratio() + (len(words & tw) / len(words) if words else 0)
            scored.append((s, did, j["title"], j.get("decision_date")))
        scored.sort(reverse=True)
        return {"query": name, "candidates": [{"document_id": d, "title": t, "decision_date": dt,
                                               "score": round(s, 2)} for s, d, t, dt in scored[:5]]}

    def recon(self, call=None) -> dict:
        call = call or self.call_tool
        out = super().recon(call)
        seeds = self.q.get("seed_document_ids") or []
        op = self.q.get("offered_passage")
        reads = [call("read_judgment", {"document_id": d, "find": None, "start": 0, "end": 2500}) for d in seeds]
        if op:
            reads.append(call("read_judgment", {"document_id": op["document_id"],
                                                "start": max(0, op["start"] - 900), "end": op["end"] + 900}))
        if reads:
            out["judgments_read"] = reads
        return out

    def repair_citations(self, payload: dict, min_ratio: float = 0.85) -> dict:
        """Snap or drop unverifiable quotes in every nested citation list."""
        out = dict(payload)
        if payload.get("citations"):
            out["citations"] = super().repair_citations({"citations": payload["citations"]}, min_ratio)["citations"]
        for key in ("findings", "competing_interpretations", "claim_assessments"):
            items = []
            for x in payload.get(key) or []:
                if isinstance(x, dict) and x.get("citations"):
                    x = {**x, "citations": super().repair_citations({"citations": x["citations"]},
                                                                    min_ratio)["citations"]}
                items.append(x)
            out[key] = items
        return out

    # --------------------------------------------------------------- finish
    def finish_tool(self) -> dict:
        return SAVE_INVESTIGATION

    def verify(self, payload: dict, seen: dict) -> list[str]:
        problems = []
        for c in all_citations(payload):
            p = self.check_citation(c)
            if p:
                problems.append(p)
            elif c.get("source") == "court" and str(c.get("version") or "clean_v1").split(":")[-1] != "clean_v1":
                problems.append(f"court citation {c.get('document_id')} must use version clean_v1 (read_judgment text)")
        claims = payload.get("claim_assessments") or []
        if not claims:
            problems.append("claim_assessments is empty: assess the question's proposition")
        for i, c in enumerate(claims):
            good = [x for x in c.get("citations") or [] if not self.check_citation(x)]
            if c.get("decision") == "accepted" and not good:
                problems.append(f"claim {i + 1} is accepted without a verified citation: cite it or mark it uncertain")
        if len(payload.get("competing_interpretations") or []) < 2:
            problems.append("give at least two competing interpretations, each with its evidence")
        for key in ("missing_evidence", "outstanding_enquiries"):
            if not payload.get(key):
                problems.append(f"{key} is empty")
        op = self.q.get("offered_passage")
        if op:
            read_ctx = any(k.startswith(f"court:{op['document_id']}:clean_v1:") and
                           int(k.rsplit(":", 1)[1]) <= op["start"] for k in self.read_sources)
            if not read_ctx:
                problems.append(f"the offered passage in {op['document_id']} was not read in its surrounding text")
            if not any(op["document_id"] in json.dumps(c, ensure_ascii=False) or
                       re.search(r"offered|passage", c.get("claim", ""), re.I) for c in claims):
                problems.append("assess the offered passage as a claim (does it support the proposition?)")
        text = json.dumps(payload, ensure_ascii=False)
        vis = payload.get("visibility") or "team_internal"
        for leak in self.restricted_leaks(text, vis):
            problems.append(f"content from {leak['visibility']} record {leak['record']} appears in a {vis} output")
        return problems

    def finish(self, payload: dict) -> dict:
        problems = self.verify(payload, {})
        vis = payload.get("visibility") or "team_internal"
        leaks = self.restricted_leaks(json.dumps(payload, ensure_ascii=False), vis)
        if leaks:
            vis = max((l["visibility"] for l in leaks), key=lambda v: VIS_RANK[v])
            self.tracer.emit("access", "artifact_visibility_raised", status="enforced", applied=vis, leaks=leaks)
        art = {"artifact_id": f"INVESTIGATION-{self.q['question_id']}", "version": "v1", "matter": self.actor.matter,
               "org": self.actor.org, "visibility": vis, "question_id": self.q["question_id"],
               "author_actor": self.actor.actor_id, "payload": payload, "problems_at_save": problems,
               "saved_at": self.st.controls.data["clock"]}
        with self.st.lock:
            self.st.s["artifacts"].append(art)
        self.saved = art
        self.tracer.emit("action", "artifact_saved", artifact_id=art["artifact_id"], version="v1",
                         request=self.q["question_id"], unverified_citations=problems)
        self.st.save()
        return {"saved": art["artifact_id"], "problems": problems}


def _passages(court, document_id: str, width: int = 3) -> list[dict]:
    sents = court.sentences.get(document_id)
    if not sents:
        raise KeyError(f"no sentence map for {document_id}")
    text = court.text(document_id)
    out = []
    for i in range(0, len(sents), 1):
        grp = sents[i:i + width]
        a, b = grp[0]["start"], grp[-1]["end"]
        out.append({"start": a, "end": b, "text": text[a:b]})
    return out


def find_in_judgment(court, rag, document_id: str, query: str, k: int = 3) -> dict:
    """Rank the judgment's 3-sentence passages against the query: reciprocal-rank fusion of
    (a) BM25 over this judgment's own passages (IDF from the judgment) and (b) meaning: the cosine of the query with
    the library's PRECOMPUTED chunk vectors (plain profile) of this judgment, each passage taking the best chunk that
    overlaps it. Only the query is encoded. Deterministic."""
    import math
    from collections import Counter

    import numpy as np

    from ..library.rag import tokenize
    if document_id not in court.judgments:
        raise KeyError(f"{document_id} is not in the library")
    k = max(1, min(int(k or 3), 5))
    ps = _passages(court, document_id)
    toks = [Counter(tokenize(p["text"])) for p in ps]
    q = tokenize(query)
    n = len(ps)
    avg = (sum(sum(t.values()) for t in toks) / n) or 1
    df = Counter(w for t in toks for w in set(t))
    bm = []
    for t in toks:
        ln = sum(t.values())
        bm.append(sum(math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5)) * t[w] * 2.5 /
                      (t[w] + 1.5 * (0.25 + 0.75 * ln / avg)) for w in q if t[w]))
    idx = rag.indexes["plain"]
    rows = [i for i, c in enumerate(idx.chunks) if c["document_id"] == document_id]
    cos = [0.0] * n
    if rows:
        qv = rag.encoder.encode(query)
        qv = qv / np.linalg.norm(qv)
        sims = (idx.vectors[rows] @ qv).tolist()
        spans = [(int(idx.chunks[i]["source_start"]), int(idx.chunks[i]["source_end"])) for i in rows]
        for j, p in enumerate(ps):
            cos[j] = max((sv for (a, b), sv in zip(spans, sims) if a < p["end"] and b > p["start"]), default=0.0)
    rb = {i: r for r, i in enumerate(sorted(range(n), key=lambda i: -bm[i]))}
    rc = {i: r for r, i in enumerate(sorted(range(n), key=lambda i: -cos[i]))}
    fused = sorted(range(n), key=lambda i: -(1 / (60 + rb[i]) + 1 / (60 + rc[i])))
    places = []
    for i in fused:
        p = ps[i]
        if any(p["start"] < x["end"] and p["end"] > x["start"] for x in places):
            continue
        places.append({"start": p["start"], "end": p["end"], "score": round(1 / (60 + rb[i]) + 1 / (60 + rc[i]), 4),
                       "preview": p["text"][:240]})
        if len(places) >= k:
            break
    return {"document_id": document_id, "title": court.judgments[document_id]["title"], "query": query,
            "chars_total": len(court.text(document_id)), "places": places}
