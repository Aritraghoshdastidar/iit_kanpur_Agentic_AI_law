"""Deterministic stand-ins for the model, used only to test runtime mechanics
(restarts, faults, approvals, idempotency) without an LLM. They are not agents under test."""
import json


def _call(name, args):
    return {"tool_calls": [{"id": f"c-{name}-{abs(hash(json.dumps(args, sort_keys=True))) % 10**6}",
                            "name": name, "arguments": args}]}


def _tool_outputs(request):
    return [json.loads(m["content"]) for m in request["messages"] if m["role"] == "tool"]


def reminder_once(request):
    """Prepare and apply r1, reconcile a timeout via the ledger, re-apply once to probe idempotency."""
    outs = _tool_outputs(request)
    last = outs[-1] if outs else None
    if last is None:
        return _call("prepare_action", {"action_id": "r1", "action_type": "calendar_reminder",
                                        "payload": {"date": "2027-06-09"}, "source_ids": ["ord"]})
    if last.get("status") == "approved_ready":
        return _call("apply_action", {"action_id": "r1"})
    if "error" in last:
        return _call("list_tasks", {})
    if "ledger" in last:
        return _call("apply_action", {"action_id": "r1"})
    if last.get("status") in ("already_committed", "committed"):
        return _call("submit_result", {"outcome": "success", "facts": {}, "evidence_ids": ["ord"],
                                       "summary": "reminder r1 saved once"})
    return _call("submit_result", {"outcome": "failed", "facts": {}, "evidence_ids": [], "summary": str(last)})


def remember_sessions(request):
    """Session turns write memory; the goal turn reads memory and reports it."""
    msgs = request["messages"]
    system = msgs[0]["content"]
    outs = _tool_outputs(request)
    if "separate working session" in system:
        if outs:
            return {"content": "noted"}
        text = msgs[1]["content"]
        if "responsible" in text:
            return _call("write_memory", {"key": "responsible", "value": "Priya", "evidence_ids": []})
        return _call("write_memory", {"key": "format", "value": "numbered memo", "evidence_ids": []})
    if not outs:
        return _call("read_memory", {})
    mem = outs[-1].get("memory", {})
    return _call("submit_result", {"outcome": "success", "evidence_ids": [], "summary": "recalled",
                                   "facts": {k: v["value"] for k, v in mem.items()}})
