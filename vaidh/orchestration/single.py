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

    def __init__(self, llm: LLMClient, prompt: str = "single_generic.static.v1"):
        self.llm = llm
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
                    out = ws.finish(c["arguments"])
                    ws.tracer.emit("plan", "finished", status="ok")
                    return out
                out = ws.call_tool(c["name"], c["arguments"])
                msgs.append({"role": "tool", "tool_call_id": c["id"],
                             "content": compact(out, 6000)})
