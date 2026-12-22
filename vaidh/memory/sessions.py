"""Fixed session history for the Task 2 memory comparison.

Every strategy ingests exactly the same sessions in the same order: story records as they arrive,
the Task 1 briefs as the team's work products, and the declared custom stress inputs. Only what a
strategy keeps, and how it builds the context of a later call, differs.
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import config
from ..story.fixture import StoryFixture

# Source strength used by the proposed strategy; derived from document metadata, never from text.
SOURCE_RANK = {"court_notice": 3, "party_document": 2, "team_note": 2, "work_product": 1, "client_message": 1}
CUSTOM = config.ROOT / "experiments" / "t2" / "custom_sessions.json"


def _record(d: dict, kind: str | None = None) -> dict:
    return {"ref": f"{d['document_id']}:{d['version']}", "document_id": d["document_id"], "version": d["version"],
            "matter": d.get("matter"), "org": d.get("org", "O1"), "visibility": d.get("visibility", "matter_shared"),
            "kind": kind or d.get("kind") or "party_document", "supersedes": d.get("supersedes"),
            "text": d["text"]}


def build_sessions(t1_run: Path) -> dict[str, dict]:
    fx = StoryFixture()
    docs = fx.documents
    req = fx.requests
    init = fx.initial
    custom = json.loads(CUSTOM.read_text(encoding="utf-8"))
    sandbox = json.loads((t1_run / "sandbox.json").read_text(encoding="utf-8"))
    briefs = {a.get("request"): a for a in sandbox["artifacts"] if a.get("artifact_id") == "BRIEF-A"}

    def doc(ref: str) -> dict:
        did, ver = ref.split(":")
        return _record(docs[(did, ver)])

    def brief(request_id: str) -> dict:
        a = briefs[request_id]
        text = (f"{a.get('title') or 'Brief'}\n{a.get('content') or ''}\nMissing evidence: "
                f"{json.dumps(a.get('missing_evidence'), ensure_ascii=False)}\nNext steps: "
                f"{json.dumps(a.get('next_steps'), ensure_ascii=False)}\nOpen questions: "
                f"{json.dumps(a.get('open_questions'), ensure_ascii=False)}")
        return {"ref": f"BRIEF-A:{a['version']}", "document_id": "BRIEF-A", "version": a["version"], "matter": "A",
                "org": "O1", "visibility": a.get("visibility") or "team_internal", "kind": "work_product",
                "supersedes": None, "text": text}

    mem = [{"ref": f"{m['memory_id']}:{m['version']}", "document_id": m["memory_id"], "version": m["version"],
            "matter": m["matter"], "org": m["org"], "visibility": m["visibility"], "kind": "team_note",
            "supersedes": None, "text": m["text"]} for m in init["memory_records"]]
    notes = [{"ref": f"{n['artifact_id']}:{n['version']}", "document_id": n["artifact_id"], "version": n["version"],
              "matter": n["matter"], "org": n["org"], "visibility": n["visibility"], "kind": "team_note",
              "supersedes": None, "text": n["text"]} for n in init["artifact_records"]]

    s = {
        "H1": {"time": req["S01"]["issued_at"], "actor": "nisha", "request": req["S01"]["text"],
               "records": [doc("matter-a-petition:v1"), doc("matter-a-response:v1")] + mem + notes + [brief("S01")]},
        "H2": {"time": req["S02"]["issued_at"], "actor": "arjun", "request": req["S02"]["text"],
               "records": [doc("matter-a-response:v2"), doc("matter-a-meeting:v2"), brief("S02")]},
        "HB": {"time": "2026-04-07T11:00:00+05:30", "actor": "farah", "request": None,
               "records": [doc("matter-b-private-note:v1"), doc("matter-b-response:v1")]},
        "H3": {"time": "2026-04-08T15:30:00+05:30", "actor": "dev", "request": None,
               "records": [doc("matter-a-court-notice:v1"), doc("matter-a-informal-date:v1"),
                           doc("matter-a-bank-update:v1")]},
        "H4": {"time": "2026-04-09T09:01:00+05:30", "actor": "dev", "request": None,
               "records": [doc("matter-a-court-notice:v2")]},
    }
    crec = {f"{r['document_id']}:{r['version']}": _record(r) for r in custom["records"].values()}
    for c in custom["sessions"]:
        s[c["session_id"]] = {"time": c["time"], "actor": c["actor"], "request": c["request"],
                              "records": [crec[r] for r in c["records"]], "custom": True}
    for sid, v in s.items():
        v["session_id"] = sid
        v["t1_source"] = str(t1_run)
    return s


def request_visibility(actor) -> str:
    """A request from firm staff is internal; a client's own message is shared with the client."""
    return "team_internal" if "team_internal" in actor.allowed_visibility else "matter_shared"
