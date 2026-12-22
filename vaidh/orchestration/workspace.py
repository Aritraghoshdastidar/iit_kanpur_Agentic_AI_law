"""Interface an orchestrator needs from an environment (common benchmark case or story matter)."""
from __future__ import annotations

from typing import Any, Protocol


class Workspace(Protocol):
    tracer: Any
    max_model_calls: int
    max_tool_calls: int
    read_only_tools: set[str]

    def request(self) -> str: ...                      # task text incl. trusted actor scope
    def domain_rules(self) -> str: ...                 # environment-specific rules for prompts
    def tools(self) -> list[dict]: ...                 # tool schemas (finish excluded)
    def capability_cards(self) -> list[dict]: ...      # discovery: name, what, cost, read_only
    def call_tool(self, name: str, args: dict) -> dict: ...
    def recon(self) -> dict: ...                       # cheap deterministic context (tool calls, no model)
    def finish_tool(self) -> dict: ...                 # schema of the final payload
    def finish(self, payload: dict) -> dict: ...
    def verify(self, payload: dict, seen: dict) -> list[str]: ...   # checked problems before finishing
    def tool_calls_used(self) -> int: ...


def card(schema: dict, read_only: bool, cost: str) -> dict:
    """Capability card for discovery: what a tool does and its exact argument names."""
    f = schema["function"]
    props = f.get("parameters", {}).get("properties", {})
    return {"name": f["name"], "what": f["description"][:200], "read_only": read_only, "cost": cost,
            "args": {k: (v.get("type") or "any") + (f" ({v['description'][:60]})" if v.get("description") else "")
                     + (f" one of {v['enum']}" if v.get("enum") else "") for k, v in props.items()},
            "required": f.get("parameters", {}).get("required", [])}
