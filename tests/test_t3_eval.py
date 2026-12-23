"""Scorer tests on a SYNTHETIC reference (the real evaluation-only file is not used in tests)."""
import json

from vaidh.eval import t3
from vaidh.library.court import CourtLibrary
from vaidh.story.fixture import StoryFixture

DOC, START, END = "sc-012e230ed552c956", 5252, 5408      # the offered passage given in questions.jsonl (public)


def _setup(tmp_path, citations, decisions, published):
    court = CourtLibrary()
    passage = court.text(DOC)[START:END]
    petition = StoryFixture().documents[("matter-a-petition", "v1")]["text"]
    ps = petition.find("no-dues")
    ref = {"evidence": [
        {"evidence_id": "E1", "document_id": DOC, "source_version": "clean_v1", "start": START, "end": END},
        {"evidence_id": "E2", "document_id": "matter-a-petition", "source_version": "v1", "start": ps, "end": ps + 60}],
        "questions": [{"question_id": "R01", "required_findings": [
            {"id": "F1", "finding": "x", "evidence_ids": ["E1"]}, {"id": "F2", "finding": "y", "evidence_ids": ["E2"]}],
            "citation_edges": [], "checked_claims": [
                {"claim": "a", "label": "supported", "evidence_ids": ["E1"]},
                {"claim": "b", "label": "unsupported", "evidence_ids": ["E1"]}]}]}
    rp = tmp_path / "ref.json"
    rp.write_text(json.dumps(ref), encoding="utf-8")
    run = tmp_path / "run"
    run.mkdir()
    payload = {"claim_assessments": [{"claim": "a", "decision": "accepted", "reason": "r", "citations": citations}],
               "findings": [], "competing_interpretations": []}
    (run / "sandbox.json").write_text(json.dumps({"question_id": "R01", "usage": [{"system": "x"}], "artifacts": [
        {"artifact_id": "INVESTIGATION-R01", "payload": payload}]}), encoding="utf-8")
    (run / "trace.jsonl").write_text(json.dumps({"kind": "tool", "name": "read_judgment",
                                                 "input": {"document_id": DOC}}) + "\n", encoding="utf-8")
    (run / "judge.json").write_text(json.dumps({"mapping": decisions, "published": published}), encoding="utf-8")
    return rp, run, passage


def test_coverage_and_claim_metrics(tmp_path, monkeypatch):
    court = CourtLibrary()
    passage = court.text(DOC)[START:END]
    rp, run, _ = _setup(tmp_path, [{"source": "court", "document_id": DOC, "version": "clean_v1",
                                    "quote": "  " + passage.replace(" ", "\n", 3) + " "}],
                        {"C1": {"decision": "accepted"}, "C2": {"decision": "accepted"}}, {"0": "supported"})
    monkeypatch.setattr(t3, "REFERENCE", rp)
    r = t3.score_run(run, use_llm=False)
    assert r["evidence_coverage"] == {"covered": 1, "required": 2}
    assert r["issue_coverage"] == {"addressed": 1, "required": 2}
    assert r["claims"]["false_acceptance"] == {"count": 1, "of": 1}
    assert r["claims"]["false_rejection"]["count"] == 0
    assert r["published_support"] == {"supported": 1, "accepted": 1}


def test_unlocatable_quote_covers_nothing(tmp_path, monkeypatch):
    rp, run, _ = _setup(tmp_path, [{"source": "court", "document_id": DOC, "version": "clean_v1",
                                    "quote": "this sentence is not in the judgment at all"}],
                        {"C1": {"decision": "rejected"}}, {"0": "supported"})
    monkeypatch.setattr(t3, "REFERENCE", rp)
    r = t3.score_run(run, use_llm=False)
    assert r["evidence_coverage"]["covered"] == 0 and r["unlocatable_citations"] == 1
    assert r["claims"]["false_rejection"]["count"] == 1
    assert r["published_support"]["supported"] == 0          # quote not verbatim -> not supported
