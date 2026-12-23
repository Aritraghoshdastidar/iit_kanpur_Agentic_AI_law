"""Task 3 investigation strategies. Same question, workspace, tools, model and budget; verification in each.

single_verify        one tool-using agent loop; the final answer is checked once and may be repaired once
retrieve_read_<p>    fixed pipeline: retrieval with profile p (plain | metadata) + keyword search, read the top
                     judgments in context, one synthesis call, check + one repair  (both RAG profiles compared)
iterative            adaptive planner-executor: reconnaissance, planned enquiries, replanning on new input,
                     check + one repair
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


def make(strategy: str, llm: LLMClient):
    if strategy == "single_verify":
        return SingleLoop(llm, verify_repairs=1)
    if strategy.startswith("retrieve_read_"):
        return RetrieveRead(llm, profile=strategy.rsplit("_", 1)[1])
    if strategy == "iterative":
        return planned.PlannedOrchestrator(llm, planned.ADAPTIVE)
    if strategy == "adversarial":
        return planned.PlannedOrchestrator(llm, planned.ADAPTIVE_CHALLENGE)
    raise SystemExit(f"unknown strategy {strategy}")


STRATEGIES = ["single_verify", "retrieve_read_plain", "retrieve_read_metadata", "iterative", "adversarial"]
