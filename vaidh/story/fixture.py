"""Loads the vaidh-story-1 fixture (inputs only; never reviewer labels)."""
from __future__ import annotations

import json
from functools import cached_property
from pathlib import Path

from .. import config
from ..permissions import Actor


def _jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in config.guard_path(p).open(encoding="utf-8") if l.strip()]


class StoryFixture:
    def __init__(self, data: Path | None = None):
        self.dir = (data or config.DATA) / "story"

    @cached_property
    def scenario(self) -> dict:
        return json.loads((self.dir / "scenario.json").read_text(encoding="utf-8"))

    @cached_property
    def initial(self) -> dict:
        return json.loads((self.dir / self.scenario["initial_workspace"]).read_text(encoding="utf-8"))

    @cached_property
    def events(self) -> list[dict]:
        return sorted(_jsonl(self.dir / self.scenario["events"]), key=lambda e: e["sequence"])

    @cached_property
    def requests(self) -> dict[str, dict]:
        return {r["request_id"]: r for r in _jsonl(self.dir / self.scenario["requests"])}

    @cached_property
    def documents(self) -> dict[tuple[str, str], dict]:
        return {(d["document_id"], d["version"]): d for d in _jsonl(self.dir / self.scenario["documents"])}

    @cached_property
    def actors(self) -> dict[str, Actor]:
        chars = json.loads((self.dir / self.scenario["characters"]).read_text(encoding="utf-8"))["characters"]
        return {c["actor_id"]: Actor.from_character(c) for c in chars}

    @cached_property
    def windows(self) -> list[dict]:
        return json.loads((self.dir / "evaluation_windows.json").read_text(encoding="utf-8"))["windows"]
