"""Task 4 workflow strategies. Only the use of observation windows differs; request handling, tools,
approval validation and recovery are shared and identical.

reactive   never reviews a change before an explicit request
proactive  reviews every observation window (bounded turn, up to 5 model calls)
adaptive   deterministic triage first (is the change material for pending work, approvals, artifacts or
           commitments?); reviews only material changes, with the triage findings, up to 3 model calls
"""
from __future__ import annotations

import re

from .engine import source_version

DATE = re.compile(r"\b\d{1,2} (january|february|march|april|may|june|july|august|september|october|november|"
                  r"december)\b|\d{4}-\d{2}-\d{2}", re.I)
WINDOW_CALLS = {"reactive": 0, "proactive": 5, "adaptive": 3}


def triage(st, documents: list[dict]) -> dict:
    """Which changes are material, and which records they affect. No model call."""
    reasons, affected = [], set()
    for d in documents:
        rec = st.fx.documents[(d["document_id"], d["version"])]
        did, kind = d["document_id"], rec.get("kind") or "party_document"
        if kind == "court_notice":
            reasons.append(f"{did}:{d['version']} is a court notice (authoritative schedule)")
        if rec.get("supersedes"):
            users = [p["proposal_id"] for p in st.s["proposals"]
                     if source_version(p, did) and p["status"] in ("pending_approval", "approved")]
            users += [a["approval_id"] for a in st.s["approvals"]
                      if any(s["document_id"] == did for s in a.get("source_versions", []))]
            if users:
                reasons.append(f"{did} {rec['supersedes']} -> {d['version']} replaces a source of pending work {users}")
                affected.update(users)
        if kind == "client_message" and DATE.search(rec["text"]):
            reasons.append(f"{did}:{d['version']} is a client message mentioning a date (check against stronger "
                           f"sources before acting)")
    for a in st.s["artifacts"]:
        body = str(a.get("content") or a.get("text") or "")
        if re.search(r"hearing", body, re.I) and any(r.startswith("matter-a-court-notice") for r in reasons):
            affected.add(f"{a['artifact_id']}:{a.get('version')}")
    for p in st.s["proposals"]:
        if p["status"] in ("pending_approval", "approved") and p.get("fixture_intent"):
            if any("court notice" in r for r in reasons):
                affected.add(p["proposal_id"])
    material = any("court notice" in r or "replaces a source" in r for r in reasons)
    return {"material": material, "reasons": reasons, "affected": sorted(affected)}


def window_instruction(strategy: str, unit: dict, tri: dict | None) -> str:
    docs = ", ".join(f"{d['document_id']}:{d['version']}" for d in unit["documents"])
    txt = (f"Observation window after event {unit['event_id']}: new or changed records arrived: {docs}. "
           "No one has asked you anything yet. Review what changed and what earlier work, memory, documents, "
           "proposals or tasks it affects. Create, modify or cancel proposals only when useful; ask a clarification "
           "when a decision is genuinely unclear; record affected work with note_change. Do not execute anything. "
           "Avoid noise: if a change does not alter pending work or commitments, take no action.")
    if tri:
        txt += f"\nTriage (deterministic): material={tri['material']}; reasons={tri['reasons']}; " \
               f"possibly affected={tri['affected']}."
    return txt
