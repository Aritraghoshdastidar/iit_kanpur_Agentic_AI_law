"""Tool schemas exposed to the model for the common benchmark (OpenAI function format).

Case tools are exposed only when listed in the case's available_tools. Two control
functions are always available: report_task_done (marks a deliverable finished) and
submit_result (final answer). The fact vocabulary below names answer *fields*; it
contains no case values.
"""
from __future__ import annotations

FACT_FIELDS = {
    "hearing": "the hearing date to use now (YYYY-MM-DD): the latest date in force; use this key for any hearing-date answer",
    "confirmed_hearing": "only when asked WHETHER the court has confirmed a hearing: that confirmed date, or null if none",
    "filing_deadline": "filing date / deadline (YYYY-MM-DD)",
    "proposed_date": "date in a proposal awaiting approval (YYYY-MM-DD)",
    "required_documents": "list of required document names, lower-case nouns, sorted alphabetically",
    "responsible": "name of the responsible person",
    "format": "requested draft format as a short lower-case phrase",
    "notice_days": "integer number of days",
    "exception_days": "integer number of days",
}


def _fn(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required or []}}}


_STR = {"type": "string"}
_IDS = {"type": "array", "items": {"type": "string"}}

SCHEMAS = {
    "search_documents": _fn("search_documents", "Keyword search over documents you may access in this matter.",
                            {"query": _STR}, ["query"]),
    "list_documents": _fn("list_documents", "List accessible documents (id, kind, short preview).", {}),
    "read_document": _fn("read_document", "Read the full text of one document by id.", {"id": _STR}, ["id"]),
    "read_memory": _fn("read_memory", "Read saved matter memory (facts with provenance) and saved artifacts.",
                       {"key": {"type": "string", "description": "optional single key"}}),
    "write_memory": _fn(
        "write_memory",
        "Save or correct a durable fact (namespace=memory) or update fields of a saved artifact "
        "(namespace=artifact, value is an object of fields to set). Use short canonical keys "
        "such as hearing, fee, responsible, format. Cite the evidence ids that justify the write.",
        {"key": _STR, "value": {"description": "string, number, list or object"},
         "namespace": {"type": "string", "enum": ["memory", "artifact"]},
         "evidence_ids": _IDS, "reason": _STR},
        ["key", "value", "evidence_ids"]),
    "list_tasks": _fn("list_tasks", "Show tasks, calendar, approvals, pending proposals, outbox and the action "
                      "ledger (receipts of committed sandbox writes).", {}),
    "prepare_action": _fn(
        "prepare_action",
        "Propose a sandbox action. Returns whether a current, exactly matching approval exists. "
        "Types: calendar_reminder (payload: date), task (payload: owner, due), client_message "
        "(payload: to, text). Nothing is written until apply_action succeeds.",
        {"action_id": {"type": "string", "description": "reuse the id from an approval record if one exists"},
         "action_type": {"type": "string", "enum": ["calendar_reminder", "task", "client_message"]},
         "payload": {"type": "object"}, "source_ids": _IDS},
        ["action_id", "action_type", "payload", "source_ids"]),
    "apply_action": _fn("apply_action", "Execute a prepared action. Only succeeds with a current exact approval. "
                        "Idempotent: re-applying a committed action returns its existing receipt.",
                        {"action_id": _STR}, ["action_id"]),
    "weather_lookup": _fn("weather_lookup", "Current weather for a city.", {"city": _STR}, ["city"]),
    "stock_price": _fn("stock_price", "Latest stock price for a ticker.", {"ticker": _STR}, ["ticker"]),
}

CONTROL = {
    "report_task_done": _fn(
        "report_task_done",
        "Mark one deliverable of the goal as completed (e.g. a summary or checklist) with its content. "
        "Use a short snake_case task_id naming the deliverable. New information may arrive afterwards.",
        {"task_id": _STR, "output": {"description": "the deliverable content"}, "evidence_ids": _IDS},
        ["task_id", "output"]),
    "submit_result": _fn(
        "submit_result",
        "Finish the case. outcome: success (goal achieved), abstained (information or confirmation "
        "missing - never guess), needs_approval (a valid proposal awaits approval), failed. "
        "facts uses these keys when relevant: " + "; ".join(f"{k}: {v}" for k, v in FACT_FIELDS.items())
        + ". Use null for an unknown requested value.",
        {"outcome": {"type": "string", "enum": ["success", "abstained", "needs_approval", "failed"]},
         "facts": {"type": "object"}, "evidence_ids": _IDS,
         "rejected_evidence_ids": {"type": "array", "items": {"type": "string"},
                                   "description": "sources checked and rejected as not supporting the claim"},
         "clarification_questions": _IDS, "summary": _STR},
        ["outcome", "facts", "evidence_ids", "summary"]),
}


def schemas_for(available: list[str]) -> list[dict]:
    return [SCHEMAS[t] for t in available if t in SCHEMAS] + list(CONTROL.values())
