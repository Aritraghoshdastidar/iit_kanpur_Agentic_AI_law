"""Deterministic coverage additions: version-change items and completion of ledger gaps after repairs."""
import types

from vaidh.orchestration import planned
from vaidh.story.workspace import StoryState, StoryWorkspace


def _ws(tmp_path):
    st = StoryState(tmp_path)
    st.add_documents([{"document_id": "matter-a-response", "version": "v1"},
                      {"document_id": "matter-a-response", "version": "v2"}])
    ws = StoryWorkspace(st, st.fx.requests["S02"])
    for v in ("v1", "v2"):
        ws.read_sources[f"client:matter-a-response:{v}"] = st.doc("matter-a-response", v)["text"]
    return ws


def test_version_change_item_found(tmp_path):
    items = _ws(tmp_path).version_change_items()
    assert any("28 march" in i["what"] and "30 march" in i["what"] for i in items)
    assert planned.coverage_problems({"content": "Paid 30 March."}, items)
    assert not planned.coverage_problems({"content": "v1 said 28 March; corrected to 30 March in v2."}, items)


def test_completion_renders_missing_ledger_items(tmp_path):
    ws = _ws(tmp_path)
    ledger = ws.version_change_items() + [{"kind": "commitment", "who": "Arjun", "what": "Prepare research note",
                                           "anchors": ["11 April", "research note"], "due": "11 April",
                                           "status": "pending", "source": "matter-a-meeting:v2 [M07]"}]
    me = types.SimpleNamespace(ledger=ledger, seen={})
    me._check = lambda ws, p: (p, planned.coverage_problems(p, ledger))
    p = {"content": "Brief.", "next_steps": [], "missing_evidence": []}
    out, after = planned.PlannedOrchestrator._complete_coverage(me, ws, p, planned.coverage_problems(p, ledger))
    assert after == [] and any("[source: matter-a-meeting:v2 [M07]]" in s for s in out["next_steps"])
