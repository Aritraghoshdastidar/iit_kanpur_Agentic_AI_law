"""Task 3 investigation strategies. Same question, workspace, tools, model and budget; verification in each.

single_verify        one tool-using agent loop; the final answer is checked once and may be repaired once
retrieve_read_<p>    fixed pipeline: retrieval with profile p (plain | metadata) + keyword search, read the top
                     judgments in context, one synthesis call, check + one repair  (both RAG profiles compared)
iterative            adaptive planner-executor: reconnaissance, planned enquiries, replanning on new input,
                     check + one repair
issue_retrieve       (added after t3a showed low evidence coverage everywhere; generic, never tuned on the
                     reference) one decomposition call -> per-issue searches (metadata + bm25) -> read the hit
                     passages in context -> synthesis that must cite >= 2 exact passages per issue, from
                     different judgments where the material allows -> check + one repair
adversarial          (proposed) iterative + checked repair (snap/drop bad quotes, keep the best candidate) +
                     an independent challenger that can reopen the investigation on new verified evidence
"""
from __future__ import annotations

import json

from ..llm import BudgetExceeded, LLMClient
from ..orchestration import planned
from ..orchestration.engine import compact
from ..orchestration.single import SingleLoop
from ..prompts import load


class RetrieveRead:
    """Deterministic retrieval and reading; the model is used only to synthesise and to repair."""

    def __init__(self, llm: LLMClient, profile: str = "plain", k: int = 6, read_top: int = 4):
        self.llm, self.profile, self.k, self.read_top = llm, profile, k, read_top
        self.p_finish, self.sha = load("finisher.static.v1")

    def run(self, ws) -> dict:
        tr = ws.tracer
        tr.emit("plan", "orchestrator", config={"name": f"retrieve_read_{self.profile}", "k": self.k,
                                                "read_top": self.read_top})
        q = ws.q
        gathered = {"client": ws.recon(), "searches": [], "judgments": []}
        for query, prof in ((q["question"], self.profile), (q["question"], "bm25")):
            gathered["searches"].append(ws.call_tool("search_library", {"query": query, "profile": prof, "k": self.k}))
        order: list[str] = list(q.get("seed_document_ids") or [])
        for s in gathered["searches"]:
            for h in s.get("results", []):
                if h["document_id"] not in order:
                    order.append(h["document_id"])
        hit_text = {h["document_id"]: h["text"] for s in gathered["searches"] for h in s.get("results", [])}
        for did in order[: self.read_top]:
            find = " ".join(hit_text.get(did, "").split()[:8]) or None
            gathered["judgments"].append(ws.call_tool("read_judgment", {"document_id": did, "find": find}))
        finish = ws.finish_tool()
        fname = finish["function"]["name"]
        user = (f"{ws.request()}\n\nRules: {ws.domain_rules()}\n\nRetrieved and read material:\n"
                f"{compact(gathered, 26000)}")
        msgs = [{"role": "system", "content": self.p_finish}, {"role": "user", "content": user}]
        payload = None
        for attempt in range(2):
            try:
                resp = self.llm.chat(msgs, tools=[finish], tool_choice={"type": "function", "function": {"name": fname}},
                                     purpose="synthesise" if attempt == 0 else "repair", max_tokens=3500)
            except BudgetExceeded:
                break
            call = next((c for c in resp.tool_calls if c["name"] == fname), None)
            if not call:
                break
            payload = call["arguments"]
            problems = ws.verify(payload, {})
            tr.emit("plan", "verification", status="fail" if problems else "pass", problems=problems)
            if not problems:
                break
            msgs += [planned._assistant(resp), {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(
                {"saved": False, "verification_failed": problems, "instruction": "Fix these using only the material "
                 "above and call the function again."})}]
        if payload is None:
            tr.emit("plan", "no_final_answer", status="failed")
            return {}
        out = ws.finish(payload)
        tr.emit("plan", "finished", status="ok")
        return out


DECOMPOSE = ("Split this legal research question into 2-4 distinct issues that must each be answered from court "
             "judgments. For each issue give 2 short search queries (legal concepts, not party names unless given). "
             "Return JSON only: {\"issues\": [{\"issue\": ..., \"queries\": [..., ...]}]}.")
ISSUE_RULE = ("For EACH issue, cite at least two exact passages (copied verbatim from the read text, court version "
              "clean_v1), from different judgments where the material allows; prefer the court's reasoning or "
              "outcome over a party's argument. Put the issue's passages in findings and in the competing "
              "interpretations they support. If an issue has fewer than two usable passages, say so in "
              "missing_evidence.")


class IssueRetrieve(RetrieveRead):
    """Per-issue retrieval: wider evidence than one question-level search, at a fixed small model cost."""

    def __init__(self, llm: LLMClient, per_query: int = 3, max_reads: int = 10):
        super().__init__(llm, profile="metadata")
        self.per_query, self.max_reads = per_query, max_reads

    def run(self, ws) -> dict:
        tr, q = ws.tracer, ws.q
        tr.emit("plan", "orchestrator", config={"name": "issue_retrieve", "per_query": self.per_query,
                                                "max_reads": self.max_reads})
        try:
            resp = self.llm.chat([{"role": "system", "content": DECOMPOSE},
                                  {"role": "user", "content": ws.request()}], purpose="decompose", max_tokens=800)
            issues = (planned.parse_json(resp.content) or {}).get("issues") or []
        except BudgetExceeded:
            issues = []
        issues = [i for i in issues if isinstance(i, dict) and i.get("issue")][:4] or \
            [{"issue": q["question"], "queries": [q["question"]]}]
        tr.emit("plan", "issues", issues=issues)
        gathered = {"client": ws.recon(), "issues": []}
        read, seeds = set(), list(q.get("seed_document_ids") or [])
        reads_left = self.max_reads
        for iss in issues:
            hits = []
            for query in (iss.get("queries") or [iss["issue"]])[:2]:
                for prof in ("metadata", "bm25"):
                    r = ws.call_tool("search_library", {"query": query, "profile": prof, "k": self.per_query})
                    hits += r.get("results", [])
            passages, docs, picked = [], set(), []
            for second in (False, True):          # one passage per judgment first, then second passages
                for h in hits:
                    key = (h["document_id"], h.get("chunk_id"))
                    if key in read or key in picked or (h["document_id"] in docs) != second:
                        continue
                    if len(picked) >= 3:
                        break
                    picked.append(key)
                    docs.add(h["document_id"])
                    hit_of = h
                    if reads_left <= 0:
                        break
                    reads_left -= 1
                    read.add(key)
                    s0 = int(hit_of.get("source_start") or 0)
                    s1 = int(hit_of.get("source_end") or s0 + 1200)
                    passages.append(ws.call_tool("read_judgment", {"document_id": h["document_id"],
                                                                   "start": max(0, s0 - 500), "end": s1 + 500}))
            gathered["issues"].append({"issue": iss["issue"], "passages": passages})
        op = q.get("offered_passage")
        if op:                                     # the offered passage must be read in its surrounding text
            gathered["offered_passage_context"] = ws.call_tool("read_judgment", {
                "document_id": op["document_id"], "start": max(0, op["start"] - 900), "end": op["end"] + 900})
        for did in seeds:
            if not any(did == k[0] for k in read) and not (op and op["document_id"] == did):
                gathered.setdefault("saved_leads", []).append(ws.call_tool("read_judgment", {"document_id": did}))
        return self._synthesise(ws, gathered, extra=ISSUE_RULE, issues=[i["issue"] for i in issues])

    def _synthesise(self, ws, gathered, extra: str, issues: list[str]) -> dict:
        tr = ws.tracer
        finish = ws.finish_tool()
        fname = finish["function"]["name"]
        user = (f"{ws.request()}\n\nRules: {ws.domain_rules()} {extra}\n\nIssues: {issues}\n\n"
                f"Retrieved and read material (per issue):\n{compact(gathered, 34000)}")
        msgs = [{"role": "system", "content": self.p_finish}, {"role": "user", "content": user}]
        payload = None
        for attempt in range(2):
            try:
                resp = self.llm.chat(msgs, tools=[finish], tool_choice={"type": "function", "function": {"name": fname}},
                                     purpose="synthesise" if attempt == 0 else "repair", max_tokens=4000)
            except BudgetExceeded:
                break
            call = next((c for c in resp.tool_calls if c["name"] == fname), None)
            if not call:
                break
            payload = call["arguments"]
            problems = ws.verify(payload, {})
            tr.emit("plan", "verification", status="fail" if problems else "pass", problems=problems)
            if not problems:
                break
            msgs += [planned._assistant(resp), {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(
                {"saved": False, "verification_failed": problems, "instruction": "Fix these using only the material "
                 "above and call the function again."})}]
        if payload is None:
            tr.emit("plan", "no_final_answer", status="failed")
            return {}
        out = ws.finish(payload)
        tr.emit("plan", "finished", status="ok")
        return out


def make(strategy: str, llm: LLMClient):
    if strategy == "issue_retrieve":
        return IssueRetrieve(llm)
    if strategy == "single_verify":
        return SingleLoop(llm, verify_repairs=1)
    if strategy.startswith("retrieve_read_"):
        return RetrieveRead(llm, profile=strategy.rsplit("_", 1)[1])
    if strategy == "iterative":
        return planned.PlannedOrchestrator(llm, planned.ADAPTIVE)
    if strategy == "adversarial":
        return planned.PlannedOrchestrator(llm, planned.ADAPTIVE_CHALLENGE)
    raise SystemExit(f"unknown strategy {strategy}")


STRATEGIES = ["single_verify", "retrieve_read_plain", "retrieve_read_metadata", "iterative", "adversarial",
              "issue_retrieve"]
