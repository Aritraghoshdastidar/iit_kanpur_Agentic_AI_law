"""Public court library: clean_v1 judgments, sentence anchors and the eight independent units.

Each unit is independently callable by document_id; an unavailable unit raises
UnitUnavailable without affecting the others. Results always carry unit identity,
source version and the source text hash, as units/manifest.json requires.
"""
from __future__ import annotations

import json
from functools import cached_property
from pathlib import Path

from .. import config

UNIT_IDS = ("metadata", "document_type", "ner", "citations", "rhetorical_roles",
            "extractive_summaries", "abstractive_summaries", "conclusions")


class UnitUnavailable(RuntimeError):
    pass


def _jsonl(path: Path):
    with config.guard_path(path).open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


class CourtLibrary:
    def __init__(self, data: Path | None = None, unavailable_units: set[str] | None = None):
        self.data = data or config.DATA
        self.unavailable_units = set(unavailable_units or ())
        self._units: dict[str, dict[str, dict]] = {}
        self.overrides: dict[tuple[str, str], dict] = {}   # controlled stress tests only

    # ------------------------------------------------------------ judgments
    @cached_property
    def judgments(self) -> dict[str, dict]:
        return {r["document_id"]: r for r in _jsonl(self.data / "documents/judgments.jsonl")}

    @cached_property
    def sentences(self) -> dict[str, list[dict]]:
        return {r["document_id"]: r["sentences"] for r in _jsonl(self.data / "documents/sentences.jsonl")}

    @cached_property
    def source_mapping(self) -> dict[str, dict]:
        return {r["document_id"]: r for r in _jsonl(self.data / "documents/source_mapping.jsonl")}

    @cached_property
    def manifest(self) -> dict:
        return json.loads((self.data / "units/manifest.json").read_text(encoding="utf-8"))

    def catalogue(self) -> list[dict]:
        """Lightweight listing for discovery: id, title, date, court, word count."""
        return [{"document_id": d, "title": r["title"], "decision_date": r.get("decision_date"),
                 "court": r.get("court"), "word_count": r.get("word_count")}
                for d, r in self.judgments.items()]

    def text(self, document_id: str) -> str:
        return self.judgments[document_id]["text"]

    def quote(self, document_id: str, start: int, end: int) -> dict:
        """Exact clean_v1 passage by zero-based code-point offsets (end excluded)."""
        j = self.judgments[document_id]
        return {"document_id": document_id, "source_version": j["source_version"], "start": start,
                "end": end, "text": j["text"][start:end], "source_text_sha256": j["text_sha256"]}

    def sentence(self, document_id: str, sentence_id: int) -> dict | None:
        for s in self.sentences.get(document_id, []):
            if s["sentence_id"] == sentence_id:
                return s
        return None

    def window(self, document_id: str, start: int, end: int, margin: int = 600) -> dict:
        """Surrounding text, so a passage is read in context before interpretation."""
        t = self.text(document_id)
        a, b = max(0, start - margin), min(len(t), end + margin)
        return {**self.quote(document_id, a, b), "focus": [start, end]}

    def locate(self, document_id: str, passage: str) -> tuple[int, int] | None:
        i = self.text(document_id).find(passage)
        return (i, i + len(passage)) if i >= 0 else None

    # ---------------------------------------------------------------- units
    def _unit_table(self, unit_id: str) -> dict[str, dict]:
        if unit_id not in self._units:
            self._units[unit_id] = {r["document_id"]: r
                                    for r in _jsonl(self.data / f"annotations/{unit_id}.jsonl")}
        return self._units[unit_id]

    def call_unit(self, unit_id: str, document_id: str) -> dict:
        if unit_id not in UNIT_IDS:
            raise UnitUnavailable(f"unknown unit {unit_id}")
        if unit_id in self.unavailable_units:
            raise UnitUnavailable(f"unit {unit_id} is unavailable")
        if (unit_id, document_id) in self.overrides:
            return {**self.overrides[(unit_id, document_id)], "override": True}
        rec = self._unit_table(unit_id).get(document_id)
        if rec is None:
            raise KeyError(f"no {unit_id} record for {document_id}")
        j = self.judgments.get(document_id)
        hash_ok = j is not None and j["text_sha256"] == rec["source_text_sha256"]
        return {"unit_id": unit_id, "document_id": document_id, "source_version": rec["source_version"],
                "source_text_sha256": rec["source_text_sha256"], "hash_matches_clean_text": hash_ok,
                "annotation_status": rec.get("annotation_status"), "data": rec["data"]}
