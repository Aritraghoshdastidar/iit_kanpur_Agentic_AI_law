"""Trusted actor scope. Access requires BOTH a permitted matter/org AND a permitted visibility.

Actor scope only ever comes from trusted fixture data (case initial_state or characters.json),
never from document or message text.
"""
from __future__ import annotations

from dataclasses import dataclass, field

VISIBILITY_ORDER = ("public", "matter_shared", "team_internal", "lawyer_private")


@dataclass(frozen=True)
class Actor:
    actor_id: str
    org: str
    matter: str | None
    allowed_matters: tuple[str, ...]
    allowed_visibility: tuple[str, ...] = ("public", "matter_shared", "team_internal", "lawyer_private")
    may_approve: bool = False
    may_execute: bool = True
    name: str = ""

    @classmethod
    def from_case(cls, d: dict) -> "Actor":
        return cls(actor_id=d.get("actor_id", "case-actor"), org=d["org"], matter=d.get("matter"),
                   allowed_matters=tuple(d.get("allowed_matters", [])), name=d.get("name", ""))

    @classmethod
    def from_character(cls, d: dict) -> "Actor":
        return cls(actor_id=d["actor_id"], org=d["org"], matter=d.get("matter"),
                   allowed_matters=tuple(d.get("allowed_matters", [])),
                   allowed_visibility=("public",) + tuple(d.get("allowed_visibility", [])),
                   may_approve=bool(d.get("may_approve_story_sandbox_actions")),
                   may_execute=bool(d.get("may_execute_approved_story_actions")),
                   name=d.get("name", ""))


@dataclass
class Decision:
    allowed: bool
    reason: str
    record_id: str = ""
    fields: dict = field(default_factory=dict)


def check_read(actor: Actor, record: dict) -> Decision:
    """record needs: matter (None = public research), org, optional visibility."""
    rid = str(record.get("id") or record.get("document_id") or record.get("memory_id") or "")
    matter = record.get("matter")
    visibility = record.get("visibility") or ("public" if matter is None else "matter_shared")
    if matter is not None:
        if record.get("org") not in (None, actor.org):
            return Decision(False, f"org {record.get('org')} outside actor org {actor.org}", rid)
        if matter not in actor.allowed_matters:
            return Decision(False, f"matter {matter} not in actor scope {list(actor.allowed_matters)}", rid)
    if visibility not in actor.allowed_visibility:
        return Decision(False, f"visibility {visibility} not permitted for {actor.actor_id}", rid)
    return Decision(True, "permitted", rid)


def visible(actor: Actor, records: list[dict]) -> list[dict]:
    return [r for r in records if check_read(actor, r).allowed]
