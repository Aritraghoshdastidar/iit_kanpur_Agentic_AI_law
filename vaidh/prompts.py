"""Versioned prompt files under prompts/. Name format: <role>.<condition>.<version>.md"""
from __future__ import annotations

import hashlib
from pathlib import Path

from .config import ROOT

PROMPTS = ROOT / "prompts"


def load(name: str) -> tuple[str, str]:
    """Return (text, short sha) so traces record the exact prompt version used."""
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8").strip()
    return text, hashlib.sha256(text.encode()).hexdigest()[:10]
