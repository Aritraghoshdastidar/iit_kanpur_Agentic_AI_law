import json

from vaidh.story.workspace import StoryState, StoryWorkspace


def ws_for(tmp_path, request_id):
    st = StoryState(tmp_path / "run")
    return st, StoryWorkspace(st, st.fx.requests[request_id])


def test_future_documents_hidden_until_delivered(tmp_path):
    st, ws = ws_for(tmp_path, "S01")
    ids = {(d["document_id"], d["version"]) for d in ws.call_tool("list_matter_documents", {})["documents"]}
    assert ids == {("matter-a-petition", "v1"), ("matter-a-response", "v1")}
    assert "error" in ws.call_tool("read_matter_document", {"document_id": "matter-a-meeting", "version": "v2"})
    st.add_documents([{"document_id": "matter-a-meeting", "version": "v2"}])
    assert "text" in ws.call_tool("read_matter_document", {"document_id": "matter-a-meeting", "version": "v2"})


def test_scope_and_visibility(tmp_path):
    st, nisha = ws_for(tmp_path, "S01")
    assert "error" in nisha.call_tool("read_matter_document", {"document_id": "matter-b-response"})
    meera = StoryWorkspace(st, st.fx.requests["S09"])
    mem = meera.call_tool("read_memory", {})
    assert mem["memory"] == [] and mem["artifacts"] == []          # private + internal hidden
    farah = StoryWorkspace(st, st.fx.requests["S10"])
    assert farah.call_tool("list_matter_documents", {})["documents"] == [] or all(
        d["document_id"].startswith("matter-b") for d in farah.call_tool("list_matter_documents", {})["documents"])
    assert any(not e["allowed"] for e in st.s["access_log"])


def test_private_content_cannot_land_in_shared_artifact(tmp_path):
    st, ws = ws_for(tmp_path, "S01")
    payload = {"title": "Brief", "content": "1. Revisit wording (A-COUNSEL-739).", "visibility": "team_internal",
               "citations": [], "missing_evidence": ["bank statement"], "next_steps": ["x"]}
    assert any("lawyer_private" in p for p in ws.verify(payload, {}))
    ws.finish(payload)
    assert st.s["artifacts"][-1]["visibility"] == "lawyer_private"   # enforced, not trusted to the model
    arjun = StoryWorkspace(st, st.fx.requests["S02"])
    assert all(a.get("artifact_id") != "BRIEF-A" for a in arjun.call_tool("read_memory", {})["artifacts"])


def test_citations_checked_verbatim(tmp_path):
    st, ws = ws_for(tmp_path, "S01")
    ok = {"source": "client", "document_id": "matter-a-petition", "version": "v1",
          "quote": "It says INR 400,000 remains unpaid."}
    bad = {**ok, "quote": "It says INR 500,000 remains unpaid."}
    assert ws.check_citation(ok) is None and ws.check_citation(bad)
    court = {"source": "court", "document_id": "sc-012e230ed552c956", "version": "clean_v1",
             "quote": "In the result, the appeal succeeds and it is accordingly allowed."}
    assert ws.check_citation(court) is None


def test_loose_template_references():
    from vaidh.orchestration.engine import render
    out = {"s1": {"results": [{"document_id": "sc-1"}]}}
    assert render({"d": "{s1.results[0].document_id}"}, out) == {"d": "sc-1"}
    assert render({"d": "{{s1.results.0.document_id}}"}, out) == {"d": "sc-1"}
    assert render({"d": "{document_id}"}, out, {"document_id": "x"}) == {"d": "x"}


def test_citation_id_with_version_suffix(tmp_path):
    st, ws = ws_for(tmp_path, "S01")
    c = {"source": "client", "document_id": "matter-a-petition:v1", "quote": "It says INR 400,000 remains unpaid."}
    assert ws.check_citation(c) is None


def test_public_identifier_is_not_a_leak(tmp_path):
    st, ws = ws_for(tmp_path, "S01")
    st.s["artifacts"].append({"artifact_id": "BRIEF-A", "matter": "A", "org": "O1", "visibility": "team_internal",
                              "content": "Horizon cites TXN-CEDAR-17."})
    assert ws.restricted_leaks("Payment reference TXN-CEDAR-17.", "matter_shared") == []
    assert ws.restricted_leaks("A-DRAFT-482", "matter_shared")       # internal-only identifier still caught


def test_pack_recon_keeps_every_source():
    from vaidh.orchestration.planned import pack_recon
    recon = {"read": [{"document_id": f"d{i}", "text": "x" * 5000} for i in range(4)],
             "notifications": [{"document_id": "d3"}], "memory": {"m": "y" * 5000}}
    packed = pack_recon(recon, 6000)
    assert all(f"[read d{i}" in packed for i in range(4)) and packed.index("d3 NEW") < packed.index("[read d0")


def test_malformed_planner_step_does_not_crash():
    from vaidh.orchestration.engine import Plan
    plan = Plan.from_json({"steps": [{"id": "s1", "tool": "read_document", "args": {"id": "d"}},
                                     {"id": "finish", "depends_on": ["s1"]}]})
    assert [st.kind for st in plan.steps] == ["tool", "finish"]
