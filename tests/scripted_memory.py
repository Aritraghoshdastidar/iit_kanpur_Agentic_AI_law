"""Scripted model for Task 2 smoke runs: deterministic, no network."""
import json
import re


def policy(request):
    system = request["messages"][0]["content"]
    user = request["messages"][-1]["content"]
    if "running summary" in system:
        return json.dumps({"summary": user[-1500:]})
    if "extract the items" in system:
        refs = re.findall(r"^\[([^\]|]+?) \|", user, re.M)
        items = [{"key": r.split(":")[0].replace("-", "_"), "kind": "fact", "text": f"record {r} received",
                  "source": r} for r in refs]
        ops = [{"op": "delete", "target": "Meera mobile", "keys": ["x_meera_phone"], "source": "request"}] \
            if "Delete it" in user else []
        return json.dumps({"items": items, "operations": ops, "ignored": []})
    qs = json.loads(user.split("QUESTIONS:\n", 1)[1])
    return json.dumps({"answers": {k: {"value": "unknown", "note": "", "sources": []} for k in qs}})
