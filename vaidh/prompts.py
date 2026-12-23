"""Versioned prompt files under prompts/. Name format: <role>.<condition>.<version>.md"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from .config import ROOT

PROMPTS = ROOT / "prompts"


def override(name: str) -> str:
    """Task 5 prompt conditions: VAIDH_PROMPT_OVERRIDE="finisher=finisher.auto.v1;planner=..." swaps the file
    used for a role (the part of the name before the first dot) without touching code, tools or limits."""
    spec = os.environ.get("VAIDH_PROMPT_OVERRIDE") or ""
    role = name.split(".", 1)[0]
    for part in spec.split(";"):
        k, _, v = part.partition("=")
        if k.strip() == role and v.strip():
            return v.strip()
    return name


def load(name: str) -> tuple[str, str]:
    """Return (text, short sha) so traces record the exact prompt version used."""
    name = override(name)
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8").strip()
    return text, hashlib.sha256(text.encode()).hexdigest()[:10]
