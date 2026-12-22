"""Project settings: paths, .env loading and provider definitions."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader (KEY=VALUE lines). Existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")

DATA = Path(os.environ.get("VAIDH_DATA", ROOT / "VAIDH_Agentic_AI_Data_230")).resolve()
RUNS = Path(os.environ.get("VAIDH_RUNS", ROOT / "runs")).resolve()
CACHE = Path(os.environ.get("VAIDH_CACHE_DIR", ROOT / ".cache")).resolve()

# Files that only evaluators may open. Loaders refuse these paths (see guard_path).
EVALUATION_ONLY = {
    (DATA / "common" / "expected.json").resolve(),
    (DATA / "research" / "reference_evidence.json").resolve(),
}


def guard_path(path: Path | str) -> Path:
    """Raise if agent-side code tries to open an evaluation-only file."""
    p = Path(path).resolve()
    if p in EVALUATION_ONLY:
        raise PermissionError(f"evaluation-only file is not available to the agent: {p.name}")
    return p


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str | None
    key_env: str | None


PROVIDERS = {
    "groq": Provider("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "gemini": Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    "cerebras": Provider("cerebras", "https://api.cerebras.ai/v1", "CEREBRAS_API_KEY"),
    "openrouter": Provider("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "ollama": Provider("ollama", "http://localhost:11434/v1", None),
    "scripted": Provider("scripted", None, None),
}

# Client-side throttle (requests/min, tokens/min) kept just under observed free-tier limits.
# Groq headers (22 Dec 2026): 100 requests/day and 8,000 tokens/min per model.
THROTTLE_DEFAULTS = {"groq": (25, 7500), "gemini": (14, 200_000), "cerebras": (25, 50_000),
                     "openrouter": (15, 50_000)}

# Reference list prices (USD per 1M tokens: input, output) used ONLY to estimate what the
# same token volume would cost on a paid tier. Actual API spend on free tiers is 0.
# Source: provider public pricing pages; verify and date these before reporting.
LIST_PRICES_USD_PER_M = {
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "openai/gpt-oss-120b": (0.15, 0.75),
    "openai/gpt-oss-20b": (0.10, 0.50),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
}


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default
