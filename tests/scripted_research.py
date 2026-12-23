"""Scripted model for Task 3 smoke runs: always saves a minimal investigation (fails checks on purpose once)."""
import json

N = {"i": 0}


def policy(request):
    N["i"] += 1
    payload = {"conclusion": "x", "issues": ["i"], "findings": [], "claim_assessments": [
        {"claim": "The offered passage supports the proposition", "decision": "rejected", "reason": "outcome only"}],
        "competing_interpretations": [{"interpretation": "a"}] + ([{"interpretation": "b"}] if N["i"] > 1 else []),
        "missing_evidence": ["bank"], "outstanding_enquiries": ["read more"], "stop_reason": "budget"}
    return {"content": None, "tool_calls": [{"name": "save_investigation", "arguments": payload}]}
