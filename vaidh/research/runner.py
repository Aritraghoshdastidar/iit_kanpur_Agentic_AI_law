"""Task 3 runner: one strategy on one research question in a fresh sandbox.

Usage: python -m vaidh.research.runner --strategy adversarial --question R01 --run-dir runs/t3/dev-adv-R01
       [--disable-tools read_judgment] [--disable-units conclusions]
"""
from __future__ import annotations

import argparse
import json
import time

from .. import config
from ..llm import LLMClient
from .strategies import STRATEGIES, make
from .workspace import InvestigationState, InvestigationWorkspace, load_questions


def run(run_dir, strategy: str, qid: str, unavailable_tools=None, unavailable_units=None) -> dict:
    q = load_questions()[qid]
    st = InvestigationState(run_dir, q)
    ws = InvestigationWorkspace(st, q, set(unavailable_tools or ()), set(unavailable_units or ()))
    llm = LLMClient(call_log=run_dir / "llm_calls.jsonl", max_calls=ws.max_model_calls)
    st.tracer.emit("event", "request_delivered", request=qid, actor=q["actor_id"], system=strategy, llm=llm.settings,
                   unavailable_tools=sorted(unavailable_tools or []), unavailable_units=sorted(unavailable_units or []))
    t0, error = time.time(), None
    try:
        make(strategy, llm).run(ws)
    except Exception as e:  # noqa: BLE001 - recorded honestly
        error = repr(e)
        st.tracer.emit("worker", "request_error", status="failed", error=error)
    u = llm.usage
    usage = {"request": qid, "system": strategy, "model": llm.model, "model_calls": u.model_calls,
             "failed_calls": u.failed_calls, "tool_calls": ws.tool_calls, "input_tokens": u.input_tokens,
             "output_tokens": u.output_tokens, "elapsed_seconds": round(time.time() - t0, 2), "error": error,
             "saved": ws.saved is not None}
    st.s.setdefault("usage", []).append(usage)
    st.tracer.emit("event", "request_done", **usage)
    st.save()
    return usage


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", choices=STRATEGIES, required=True)
    ap.add_argument("--question", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--disable-tools", nargs="*", default=[])
    ap.add_argument("--disable-units", nargs="*", default=[])
    a = ap.parse_args()
    d = config.ROOT / a.run_dir
    d.mkdir(parents=True, exist_ok=True)
    print(json.dumps(run(d, a.strategy, a.question, a.disable_tools, a.disable_units)))


if __name__ == "__main__":
    main()
