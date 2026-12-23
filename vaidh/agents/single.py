"""Baseline: one tool-using agent (ReAct-style function-calling loop), no planner, no
specialised memory policy. Conversation history is persisted after every step so a fresh
worker process can resume it after a restart."""
from __future__ import annotations

import json

from ..bench.runtime import CaseRuntime
from ..bench.tools import schemas_for
from ..llm import BudgetExceeded, LLMClient
from ..prompts import load, override

FORCE_SUBMIT = {"type": "function", "function": {"name": "submit_result"}}


def _assistant_msg(resp) -> dict:
    msg = {"role": "assistant", "content": resp.content or ""}
    if resp.tool_calls:
        msg["tool_calls"] = []
        for c in resp.tool_calls:
            tc = {"id": c["id"], "type": "function",
                  "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
            if c.get("extra_content"):
                tc["extra_content"] = c["extra_content"]
            msg["tool_calls"].append(tc)
    return msg


def _tool_msg(call_id: str, out: dict) -> dict:
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(out, ensure_ascii=False)[:6000]}


def repair_dangling(history: list[dict]) -> int:
    """After a restart, answer tool calls that never returned so the transcript stays valid."""
    answered = {m.get("tool_call_id") for m in history if m["role"] == "tool"}
    fixed = 0
    out: list[dict] = []
    for m in history:
        out.append(m)
        if m["role"] == "assistant":
            for c in m.get("tool_calls", []):
                if c["id"] not in answered:
                    out.append(_tool_msg(c["id"], {"error": "interrupted: the worker restarted before this "
                                                            "call returned; its outcome is unknown - verify "
                                                            "saved state before retrying"}))
                    fixed += 1
    history[:] = out
    return fixed


class SingleToolAgent:
    name = "baseline"

    def __init__(self, llm: LLMClient, prompt: str = "single_agent.static.v1",
                 session_prompt: str = "session.static.v1"):
        self.llm = llm
        self.system, self.prompt_sha = load(prompt)
        self.session_system, _ = load(session_prompt)
        self.prompt_name = override(prompt)     # the file actually used (Task 5 prompt conditions)

    # ------------------------------------------------------------- sessions
    def run_session(self, rt: CaseRuntime, text: str) -> None:
        tools = [t for t in schemas_for(rt.available) if t["function"]["name"] in ("write_memory", "read_memory")]
        msgs = [{"role": "system", "content": self.session_system}, {"role": "user", "content": text}]
        rt.tracer.emit("task", "session", status="started", text=text)
        for _ in range(2):
            resp = self.llm.chat(msgs, tools=tools, purpose="session")
            msgs.append(_assistant_msg(resp))
            if not resp.tool_calls:
                break
            for c in resp.tool_calls:
                msgs.append(_tool_msg(c["id"], rt.call_tool(c["name"], c["arguments"])))
        rt.tracer.emit("task", "session", status="completed")

    # ----------------------------------------------------------------- goal
    def initial_messages(self, rt: CaseRuntime) -> list[dict]:
        notes = rt.drain_notifications()
        user = (f"Goal: {rt.case['goal']}\n"
                f"Acting for organisation {rt.actor.org}, matter {rt.actor.matter} "
                f"(permitted matters: {list(rt.actor.allowed_matters)}).\n"
                f"Budget: at most {rt.limits.get('max_model_calls')} model calls and "
                f"{rt.limits.get('max_tool_calls')} tool calls.")
        if notes:
            user += f"\nUpdates received before you started: {json.dumps(notes)}"
        return [{"role": "system", "content": self.system}, {"role": "user", "content": user}]

    def run_goal(self, rt: CaseRuntime) -> None:
        hist = rt.runtime.data.get("history")
        if hist is None:
            hist = self.initial_messages(rt)
            rt.tracer.emit("plan", "single_agent_loop", prompt=self.prompt_name, prompt_sha=self.prompt_sha)
        else:
            fixed = repair_dangling(hist)
            notes = rt.drain_notifications()
            hist.append({"role": "user", "content": "The worker process was restarted and this conversation "
                         f"was restored from saved history. Updates since then: {json.dumps(notes)}. "
                         "Verify saved state before repeating any write, then continue."})
            rt.tracer.emit("worker", "resumed_from_history", repaired_calls=fixed, notifications=notes)
        tools = schemas_for(rt.available)
        max_tools = rt.limits.get("max_tool_calls", 40)
        while rt.runtime.data.get("result") is None:
            remaining = (self.llm.max_calls - self.llm.usage.model_calls) if self.llm.max_calls else 99
            if remaining <= 0:
                rt.tracer.emit("plan", "budget_exhausted", status="stopped")
                break
            force = remaining == 1 or rt.runtime.data["tool_calls"] >= max_tools - 1
            try:
                resp = self.llm.chat(hist, tools=tools, tool_choice=FORCE_SUBMIT if force else "auto",
                                     purpose="goal")
            except BudgetExceeded:
                break
            hist.append(_assistant_msg(resp))
            rt.runtime.data["history"] = hist
            rt.runtime.save()
            if not resp.tool_calls:
                hist.append({"role": "user", "content": "Continue with tools, or call submit_result to finish."})
                continue
            for c in resp.tool_calls:
                out = rt.call_tool(c["name"], c["arguments"])
                hist.append(_tool_msg(c["id"], out))
                rt.runtime.data["history"] = hist
                rt.runtime.save()
                if c["name"] == "submit_result":
                    break
