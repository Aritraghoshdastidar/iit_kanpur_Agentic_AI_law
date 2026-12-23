"""Task 4 workflow strategies. Only the use of observation windows differs; request handling, tools,
approval validation and recovery are shared and identical.

reactive   never reviews a change before an explicit request
proactive  reviews every observation window (bounded turn, up to 5 model calls)
adaptive   deterministic triage first (is the change material for pending work, approvals, artifacts or
           commitments?); reviews only material changes, with the triage findings, up to 3 model calls
"""
from __future__ import annotations

import re

from ..permissions import check_read
from .engine import source_version

DATE = re.compile(r"\b\d{1,2} (january|february|march|april|may|june|july|august|september|october|november|"
                  r"december)\b|\d{4}-\d{2}-\d{2}", re.I)
WINDOW_CALLS = {"reactive": 0, "proactive": 5, "adaptive": 3}
AUTHORITATIVE = ("court_notice", "court_order", "order", "judgment")
TOPICS = ("hearing", "deadline", "filing")
UNKNOWN = re.compile(r"\b(no|not|unknown|unconfirmed|to be (confirmed|fixed)|yet to be)\b", re.I)
_SENT = re.compile(r"(?<=[.!?\n])\s+")


def _dates(text: str) -> set[str]:
    return {m.group(0).lower() for m in DATE.finditer(text)}


def saved_work_dependencies(st, documents: list[dict], actor=None) -> list[dict]:
    """Saved work (latest artifacts, memory, active proposals, earlier change notes) that rests on a fact an
    authoritative new record changes. Deterministic, no model call. A client message never triggers this.
    Only records the window actor may read are considered (their text is quoted to the model). Items an earlier
    change note already covers are skipped (that note is checked instead)."""
    def ok(r: dict) -> bool:
        return actor is None or check_read(actor, {"matter": r.get("matter", "A"), "org": r.get("org", "O1"),
                                                   "visibility": r.get("visibility") or "team_internal",
                                                   "id": r.get("artifact_id") or r.get("memory_id")}).allowed
    noted = {str(a).split(":")[0].lower() for n in st.s.get("change_notes", []) for a in (n.get("affects") or [])}
    out, seen = [], set()
    for d in documents:
        rec = st.fx.documents[(d["document_id"], d["version"])]
        if (rec.get("kind") or "") not in AUTHORITATIVE and not rec.get("supersedes"):
            continue
        new_text = rec["text"]
        topics = [k for k in TOPICS if re.search(k, new_text, re.I)]
        new_dates = {k: _dates(" ".join(s for s in _SENT.split(new_text) if re.search(k, s, re.I))) for k in topics}
        latest = {}
        for a in st.s.get("artifacts", []):
            latest[a["artifact_id"]] = a
        items = [(f"{a['artifact_id']}", str(a.get("content") or a.get("text") or "")) for a in latest.values()
                 if ok(a) and a["artifact_id"].lower() not in noted]
        items += [(m.get("memory_id", "memory"), str(m.get("text") or m.get("value") or ""))
                  for m in st.s.get("memory_records") or [] if isinstance(m, dict) and ok(m)
                  and str(m.get("memory_id")).lower() not in noted]
        items += [(n["note_id"], f"{n.get('change')} {n.get('recommendation') or ''}") for n in st.s.get("change_notes", [])]
        for iid, body in items:
            for k in topics:
                for s in _SENT.split(body):
                    if not re.search(k, s, re.I):
                        continue
                    old = _dates(s)
                    why = None
                    if not old and UNKNOWN.search(s):
                        why = (f"says the {k} is not known ('{s.strip()[:120]}'); {d['document_id']}:{d['version']} now "
                               f"gives {sorted(new_dates.get(k) or []) or 'it'}")
                    elif old and new_dates.get(k) and not (old & new_dates[k]):
                        why = (f"states {k} {sorted(old)} ('{s.strip()[:120]}'); {d['document_id']}:{d['version']} "
                               f"gives {sorted(new_dates[k])}")
                    if why and (iid, k) not in seen:
                        seen.add((iid, k))
                        out.append({"id": iid, "reason": why, "source": f"{d['document_id']}:{d['version']}"})
                        break
        for pr in st.s.get("proposals", []):
            v = source_version(pr, d["document_id"])
            if v and v != d["version"] and pr["status"] in ("pending_approval", "approved") \
                    and (pr["proposal_id"], "src") not in seen:
                seen.add((pr["proposal_id"], "src"))
                out.append({"id": pr["proposal_id"], "reason": f"cites {d['document_id']}:{v}, replaced by {d['version']}",
                            "source": f"{d['document_id']}:{d['version']}"})
    return out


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


def window_instruction(strategy: str, unit: dict, tri: dict | None, deps: list[dict] | None = None) -> str:
    docs = ", ".join(f"{d['document_id']}:{d['version']}" for d in unit["documents"])
    txt = (f"Observation window after event {unit['event_id']}: new or changed records arrived: {docs}. "
           "No one has asked you anything yet. Review what changed and what earlier work, memory, documents, "
           "proposals or tasks it affects. Create, modify or cancel proposals only when useful; ask a clarification "
           "when a decision is genuinely unclear; record affected work with note_change. Do not execute anything. "
           "Avoid noise: if a change does not alter pending work or commitments, take no action.")
    if tri:
        txt += f"\nTriage (deterministic): material={tri['material']}; reasons={tri['reasons']}; " \
               f"possibly affected={tri['affected']}."
    if deps:
        txt += ("\nSaved-work check (deterministic): these saved items may rest on a fact the new record changes: "
                + "; ".join(f"{x['id']}: {x['reason']}" for x in deps)
                + ". Resolve EACH before ending the review: record it with note_change (affects=[id]), cancel or "
                  "supersede it if it is a proposal, or explain in end_review.no_action_reason (naming the id) why "
                  "it is not affected.")
    return txt
