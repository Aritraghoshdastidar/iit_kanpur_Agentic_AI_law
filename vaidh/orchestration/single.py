"""Single tool-using agent over any Workspace: one ReAct-style loop, all tools offered,
no planner, no reconnaissance, no verifier. The Task 1 baseline on the story side."""
from __future__ import annotations

import json

from ..llm import BudgetExceeded, LLMClient
from ..prompts import load
from .engine import compact
from .planned import _assistant


class SingleLoop:
    name = "single"

    def __init__(self, llm: LLMClient, prompt: str = "single_generic.static.v1", verify_repairs: int = 0,
                 repair_reserve: int = 0):
        self.llm = llm
        self.verify_repairs = verify_repairs     # Task 3: check the final answer and allow N repairs (0 = Task 1)
        # extra model calls released ONLY when the verify gate rejects a final answer and the budget is spent, so
        # the revision can happen (CRITIC: critique needs a revise step); counted in self.reserve_used
        self.repair_reserve, self.reserve_used = repair_reserve, 0
        self.system, self.sha = load(prompt)
        self.prompt = prompt

    def run(self, ws) -> dict:
        finish = ws.finish_tool()
        fname = finish["function"]["name"]
        tools = ws.tools() + [finish]
        ws.tracer.emit("plan", "orchestrator", config={"name": "single", "prompt": self.prompt},
                       prompt_sha=self.sha)
        msgs = [{"role": "system", "content": self.system},
                {"role": "user", "content": f"{ws.request()}\n\nRules: {ws.domain_rules()}\n\n"
                                            f"Budget: {self.llm.max_calls} model calls, {ws.max_tool_calls} tool "
                                            f"calls. Finish by calling {fname}."}]
        repairs = 0
        while True:
            left = (self.llm.max_calls - self.llm.usage.model_calls) if self.llm.max_calls else 99
            if left <= 0:
                ws.tracer.emit("plan", "budget_exhausted", status="stopped")
                return {}
            force = left == 1 or ws.tool_calls_used() >= ws.max_tool_calls - 1
            try:
                resp = self.llm.chat(msgs, tools=tools, purpose="single", max_tokens=3000,
                                     tool_choice={"type": "function", "function": {"name": fname}} if force else "auto")
            except BudgetExceeded:
                return {}
            msgs.append(_assistant(resp))
            if not resp.tool_calls:
                msgs.append({"role": "user", "content": f"Continue with tools, or call {fname} to finish."})
                continue
            for c in resp.tool_calls:
                if c["name"] == fname:
                    problems = []
                    if repairs < self.verify_repairs:
                        problems = ws.verify(c["arguments"], {})
                        ws.tracer.emit("plan", "verification", status="fail" if problems else "pass",
                                       problems=problems)
                    if problems and left <= 1 and self.repair_reserve and self.llm.max_calls:
                        self.llm.max_calls += self.repair_reserve
                        self.reserve_used, self.repair_reserve = self.repair_reserve, 0
                        left += self.reserve_used
                        ws.tracer.emit("plan", "repair_reserve_used", status="ok", calls=self.reserve_used,
                                       problems=problems)
                    if problems and left > 1:
                        repairs += 1
                        msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(
                            {"saved": False, "verification_failed": problems,
                             "instruction": f"Fix these (read what is missing) and call {fname} again."})})
                        done = {m.get("tool_call_id") for m in msgs if m.get("role") == "tool"}
                        for rest in resp.tool_calls:          # every call of the message needs a response
                            if rest["id"] not in done:
                                msgs.append({"role": "tool", "tool_call_id": rest["id"],
                                             "content": json.dumps({"skipped": "answer was not saved; retry"})})
                        break
                    out = ws.finish(c["arguments"])
                    ws.tracer.emit("plan", "finished", status="ok")
                    return out
                out = ws.call_tool(c["name"], c["arguments"])
                msgs.append({"role": "tool", "tool_call_id": c["id"],
                             "content": compact(out, 6000)})
