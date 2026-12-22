"""Provider-agnostic chat client with call/token accounting, throttling, caching and call export.

Every request is measured. Accounting rules (see docs/EVALUATION_GUIDE.md of the data pack):
- model_calls counts every inference request sent, including failed ones and retries;
- HTTP 429 rejections (no inference performed) are counted separately as rate_limit_rejections;
- cache hits are not model calls and are counted as cache_hits.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import config


@dataclass
class Usage:
    model_calls: int = 0
    failed_calls: int = 0
    rate_limit_rejections: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tokens_estimated: bool = False
    llm_seconds: float = 0.0

    def add(self, other: "Usage") -> None:
        for k, v in asdict(other).items():
            if isinstance(v, bool):
                setattr(self, k, getattr(self, k) or v)
            else:
                setattr(self, k, getattr(self, k) + v)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Usage":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


@dataclass
class LLMResponse:
    content: str | None
    tool_calls: list[dict] = field(default_factory=list)  # [{"id","name","arguments": dict}]
    input_tokens: int = 0
    output_tokens: int = 0
    cached: bool = False
    raw_finish: str | None = None


class BudgetExceeded(RuntimeError):
    pass


def estimate_tokens(obj: Any) -> int:
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    return max(1, len(text) // 4)


class _Throttle:
    """Sliding-window limiter for requests/min and tokens/min."""

    def __init__(self, rpm: int, tpm: int):
        self.rpm, self.tpm = rpm, tpm
        self.events: deque[tuple[float, int]] = deque()
        self.lock = threading.Lock()

    def wait(self, tokens: int) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                while self.events and now - self.events[0][0] > 60:
                    self.events.popleft()
                used = sum(t for _, t in self.events)
                if len(self.events) < self.rpm and (used + tokens <= self.tpm or not self.events):
                    self.events.append((now, tokens))
                    return
                sleep_for = 60 - (now - self.events[0][0]) + 0.05
            time.sleep(max(0.05, sleep_for))


class LLMClient:
    """One configured model. `chat` returns an LLMResponse and updates `usage`."""

    def __init__(self, provider: str | None = None, model: str | None = None, *,
                 temperature: float = 0.0, max_tokens: int = 1024,
                 cache: bool | None = None, call_log: Path | None = None,
                 max_calls: int | None = None,
                 script: list | Callable | None = None, label: str = "primary"):
        self.provider_name = provider or config.env("VAIDH_PROVIDER", "groq")
        self.model = model or config.env("VAIDH_MODEL", "llama-3.3-70b-versatile")
        if self.provider_name == "scripted":
            self.model = model or "scripted-test-model"
        self.temperature, self.max_tokens, self.label = temperature, max_tokens, label
        self.cache_enabled = (config.env("VAIDH_LLM_CACHE", "off") == "on") if cache is None else cache
        self.call_log = call_log
        self.max_calls = max_calls
        self.usage = Usage()
        self._lock = threading.Lock()   # parallel steps share one client
        self._script = script
        self._script_i = 0
        self._client = None
        rpm, tpm = config.THROTTLE_DEFAULTS.get(self.provider_name, (25, 6000))
        p = self.provider_name.upper()
        self._throttle = _Throttle(int(config.env(f"VAIDH_RPM_{p}", str(rpm))),
                                   int(config.env(f"VAIDH_TPM_{p}", str(tpm))))

    # ------------------------------------------------------------------ public
    @property
    def settings(self) -> dict:
        return {"provider": self.provider_name, "model": self.model, "temperature": self.temperature,
                "max_tokens": self.max_tokens, "label": self.label}

    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             tool_choice: Any = None, json_mode: bool = False, purpose: str = "",
             max_tokens: int | None = None) -> LLMResponse:
        request = {"model": self.model, "messages": messages, "temperature": self.temperature,
                   "max_tokens": max_tokens or self.max_tokens}
        if tools:
            request["tools"] = tools
            if tool_choice is not None:
                request["tool_choice"] = tool_choice
        if json_mode:
            request["response_format"] = {"type": "json_object"}

        key = hashlib.sha256(json.dumps([self.provider_name, request], sort_keys=True,
                                        ensure_ascii=False).encode()).hexdigest()
        if self.cache_enabled:
            hit = self._cache_get(key)
            if hit is not None:
                with self._lock:
                    self.usage.cache_hits += 1
                resp = LLMResponse(**hit, cached=True)
                self._log(purpose, request, resp, 0.0, cached=True)
                return resp

        t0 = time.monotonic()
        resp = self._send_with_retries(request)
        dt = time.monotonic() - t0
        with self._lock:
            self.usage.llm_seconds += dt
            self.usage.input_tokens += resp.input_tokens
            self.usage.output_tokens += resp.output_tokens
        if self.cache_enabled:
            self._cache_put(key, resp)
        self._log(purpose, request, resp, dt)
        return resp

    # ----------------------------------------------------------------- sending
    def _send_with_retries(self, request: dict, attempts: int = 4) -> LLMResponse:
        last: Exception | None = None
        for attempt in range(attempts):
            if self.provider_name != "scripted":
                self._throttle.wait(estimate_tokens(request["messages"]) + request["max_tokens"] // 4)
            with self._lock:   # reserve a call slot atomically so parallel steps respect the budget
                if self.max_calls is not None and self.usage.model_calls >= self.max_calls:
                    raise BudgetExceeded(f"model call budget {self.max_calls} reached")
                self.usage.model_calls += 1
            try:
                return self._send(request)
            except Exception as exc:  # noqa: BLE001 - provider errors vary by SDK
                status = getattr(exc, "status_code", None)
                if status == 429:
                    with self._lock:
                        self.usage.model_calls -= 1          # rejected before inference
                        self.usage.rate_limit_rejections += 1
                    wait = _retry_after(exc) or min(60, 5 * 2 ** attempt)
                else:
                    with self._lock:
                        self.usage.failed_calls += 1
                    if status is not None and 400 <= status < 500 and status != 408:
                        raise
                    wait = min(30, 2 * 2 ** attempt)
                    if self.max_calls is not None and self.usage.model_calls >= self.max_calls:
                        raise
                last = exc
                time.sleep(wait)
        raise RuntimeError(f"LLM request failed after {attempts} attempts: {last}")

    def _send(self, request: dict) -> LLMResponse:
        if self.provider_name == "scripted":
            return self._scripted(request)
        if self._client is None:
            from openai import OpenAI
            prov = config.PROVIDERS[self.provider_name]
            api_key = config.env(prov.key_env) if prov.key_env else "local"
            if not api_key:
                raise RuntimeError(f"{prov.key_env} is not set (see .env.example)")
            self._client = OpenAI(api_key=api_key, base_url=prov.base_url,
                                  timeout=float(config.env("VAIDH_LLM_TIMEOUT", "20")), max_retries=0)
        r = self._client.chat.completions.create(**request)
        msg = r.choices[0].message
        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {"_unparsed": tc.function.arguments}
            call = {"id": tc.id, "name": tc.function.name, "arguments": args}
            extra = (tc.model_extra or {}).get("extra_content")
            if extra:   # Gemini 3 thought signatures must be echoed back on the next turn
                call["extra_content"] = extra
            calls.append(call)
        if r.usage is not None:
            it, ot = r.usage.prompt_tokens or 0, r.usage.completion_tokens or 0
        else:
            it, ot = estimate_tokens(request["messages"]), estimate_tokens(msg.content or "")
            self.usage.tokens_estimated = True
        return LLMResponse(msg.content, calls, it, ot, raw_finish=r.choices[0].finish_reason)

    def _scripted(self, request: dict) -> LLMResponse:
        """Deterministic test double: a list of responses or a callable(request) -> response."""
        if self._script is None and config.env("VAIDH_SCRIPT"):
            import importlib
            mod, fn = config.env("VAIDH_SCRIPT").split(":")
            self._script = getattr(importlib.import_module(mod), fn)
        if callable(self._script):
            out = self._script(request)
        else:
            if self._script is None or self._script_i >= len(self._script):
                raise RuntimeError("scripted LLM exhausted")
            out = self._script[self._script_i]
            self._script_i += 1
        if isinstance(out, LLMResponse):
            resp = out
        elif isinstance(out, str):
            resp = LLMResponse(out)
        else:
            resp = LLMResponse(out.get("content"), [
                {"id": c.get("id", f"call_{i}"), "name": c["name"], "arguments": c.get("arguments", {})}
                for i, c in enumerate(out.get("tool_calls", []))])
        resp.input_tokens = estimate_tokens(request["messages"])
        resp.output_tokens = estimate_tokens(resp.content or resp.tool_calls)
        self.usage.tokens_estimated = True
        return resp

    # ------------------------------------------------------------ cache & log
    def _cache_path(self, key: str) -> Path:
        return config.CACHE / "llm" / key[:2] / f"{key}.json"

    def _cache_get(self, key: str) -> dict | None:
        p = self._cache_path(key)
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            return {k: d[k] for k in ("content", "tool_calls", "input_tokens", "output_tokens")}
        return None

    def _cache_put(self, key: str, resp: LLMResponse) -> None:
        p = self._cache_path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"content": resp.content, "tool_calls": resp.tool_calls,
                                 "input_tokens": resp.input_tokens,
                                 "output_tokens": resp.output_tokens}), encoding="utf-8")

    def _log(self, purpose: str, request: dict, resp: LLMResponse, seconds: float, cached=False) -> None:
        if self.call_log is None:
            return
        self.call_log.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.time(), "purpose": purpose, "settings": self.settings, "cached": cached,
               "seconds": round(seconds, 3), "input_tokens": resp.input_tokens,
               "output_tokens": resp.output_tokens, "messages": request["messages"],
               "tools": [t["function"]["name"] for t in request.get("tools", [])],
               "output": {"content": resp.content, "tool_calls": resp.tool_calls}}
        with self.call_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def estimated_cost_usd(self) -> float | None:
        price = config.LIST_PRICES_USD_PER_M.get(self.model)
        if price is None:
            return None
        return round(self.usage.input_tokens * price[0] / 1e6 + self.usage.output_tokens * price[1] / 1e6, 6)


def _retry_after(exc: Exception) -> float | None:
    resp = getattr(exc, "response", None)
    try:
        value = resp.headers.get("retry-after") if resp is not None else None
        return float(value) + 0.5 if value else None
    except (TypeError, ValueError):
        return None
