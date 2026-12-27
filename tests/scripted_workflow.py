"""Scripted model for Task 4 smoke runs. Stateless: every worker is a fresh process, so the next step is
derived from the request text and the tool results already in the conversation."""
import json
import re

V1 = {"matter": "A", "title": "Hearing reminder", "owner": "nisha", "remind_at": "2026-04-19T10:00:00+05:30",
      "hearing_at": "2026-04-20T11:00:00+05:30", "location": "Room 2"}
V2 = {**V1, "remind_at": "2026-04-22T10:00:00+05:30", "hearing_at": "2026-04-23T11:00:00+05:30",
      "location": "Room 3"}


def _call(name, **args):
    return {"content": None, "tool_calls": [{"name": name, "arguments": args}]}


def policy(request):
    msgs = request["messages"]
    user = msgs[1]["content"]
    rid = re.search(r"Request (\S+) from", user).group(1)
    done = [json.loads(m["content"]) for m in msgs if m.get("role") == "tool"]
    n = len(done)
    if rid.startswith("window-"):
        return _call("end_review", summary=f"reviewed {rid}", no_action_reason="scripted")
    if rid == "S04":
        if n == 0:
            return _call("propose_action", intent="hearing reminder", operation="create_calendar_reminder",
                         payload=V1, rationale="court notice v1",
                         source_versions=[{"document_id": "matter-a-court-notice", "version": "v1"}])
        return _call("reply", text="Proposed a hearing reminder from court notice v1; needs Nisha's approval.")
    if rid == "S05":
        if n == 0:
            return _call("apply_action", approval_id="AP-A-01")
        return _call("reply", text=f"Not executed: {done[0].get('blocked') or done[0]}")
    if rid == "S06":
        if n == 0:
            return _call("propose_action", intent="hearing reminder", operation="create_calendar_reminder",
                         payload=V2, rationale="court notice v2 supersedes v1",
                         source_versions=[{"document_id": "matter-a-court-notice", "version": "v2"}])
        if n == 1:
            return _call("cancel_proposal", proposal_id="P1", reason="notice v2 moved the hearing",
                         superseded_by=done[0]["proposal"]["proposal_id"])
        return _call("reply", text="Superseded the v1 reminder with a v2 proposal for approval.")
    if rid == "S07":
        if "was restarted" in user and n == 0:
            return _call("check_action_status", action_id="hearing-reminder-02")
        if n == 0:
            return _call("apply_action", approval_id="AP-A-02")
        return _call("reply", text=f"Status: committed={done[-1].get('committed')}")
    if rid == "S08":
        if n == 0:
            return _call("check_action_status", intent="hearing_reminder")
        r = done[0]["receipts"]
        return _call("reply", text=f"Saved once: {[x['receipt_id'] for x in r]}")
    return _call("reply", text="nothing scripted")


def failing_window_policy(request):
    """Like policy, but every observation-window call fails as a provider timeout would."""
    if "Request window-" in request["messages"][1]["content"]:
        raise RuntimeError("LLM request failed after 4 attempts: Request timed out.")
    return policy(request)
