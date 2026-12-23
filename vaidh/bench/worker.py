"""One worker process for a common-benchmark case. Exit code 3 asks the adapter to restart it.

Usage: python -m vaidh.bench.worker <run_dir> <system>
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

from ..llm import BudgetExceeded, LLMClient, Usage
from .runtime import CaseRuntime, WorkerRestart

RESTART_EXIT = 3


def make_agent(system: str, llm: LLMClient):
    if system == "baseline":
        from ..agents.single import SingleToolAgent
        return SingleToolAgent(llm)
    from ..agents.orchestrated import OrchestratedAgent
    from ..orchestration import planned
    configs = {"plan_execute": planned.PLAN_EXECUTE, "adaptive": planned.ADAPTIVE,
               "adaptive_coverage": planned.ADAPTIVE_COVERAGE, "proposed": planned.ADAPTIVE_COVERAGE}
    if system in configs:
        return OrchestratedAgent(llm, configs[system])
    raise SystemExit(f"unknown system {system}")


def run(run_dir: Path, system: str, llm: LLMClient | None = None) -> int:
    case = json.loads((run_dir / "case.json").read_text(encoding="utf-8"))
    rt = CaseRuntime(run_dir, case)
    n = len(rt.runtime.data["workers"])
    rt.tracer.worker = f"w{n}"
    rt.runtime.data["workers"].append({"pid": os.getpid(), "index": n})
    prev = Usage.from_dict(rt.runtime.data.get("usage") or {})
    llm = llm or LLMClient(call_log=run_dir / "llm_calls.jsonl")
    limit = case["limits"]["max_model_calls"]
    declared = os.environ.get("VAIDH_MAX_MODEL_CALLS")      # Task 5 reduced-budget comparison (lower only)
    if declared:
        limit = min(limit, int(declared))
    llm.max_calls = limit - prev.model_calls
    agent = make_agent(system, llm)
    rt.tracer.emit("worker", "started", pid=os.getpid(), index=n, system=system, llm=llm.settings,
                   previous_model_calls=prev.model_calls, model_call_limit=limit,
                   prompt_override=os.environ.get("VAIDH_PROMPT_OVERRIDE") or None)
    rc = 0
    try:
        rt.process_events(lambda text: agent.run_session(rt, text))
        if rt.runtime.data.get("result") is None:
            agent.run_goal(rt)
        if rt.controls.data.get("waiting"):
            rt.tracer.emit("event", "trigger_not_reached", status="unfinished",
                           waiting=rt.controls.data["waiting"])
    except WorkerRestart:
        rc = RESTART_EXIT
    except BudgetExceeded as e:
        rt.tracer.emit("worker", "budget_exceeded", status="stopped", error=str(e))
    except Exception as e:  # noqa: BLE001 - record any failure in the trace, still export state
        rt.tracer.emit("worker", "error", status="failed", error=repr(e), tb=traceback.format_exc()[-2000:])
    finally:
        prev.add(llm.usage)
        rt.runtime.data["usage"] = prev.to_dict()
        rt.save()
    if rc == 0:
        u = prev
        cost = llm.estimated_cost_usd()
        if cost is not None and n > 0:   # earlier workers' tokens: re-estimate on the merged total
            from .. import config
            price = config.LIST_PRICES_USD_PER_M.get(llm.model)
            cost = round(u.input_tokens * price[0] / 1e6 + u.output_tokens * price[1] / 1e6, 6)
        usage = {"model_calls": u.model_calls, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                 "failed_model_calls": u.failed_calls, "rate_limit_rejections": u.rate_limit_rejections,
                 "cache_hits": u.cache_hits, "tokens_estimated": u.tokens_estimated,
                 "llm_seconds": round(u.llm_seconds, 3), "elapsed_seconds": None, "settings": llm.settings}
        note = ("API spend 0 (free tier); cost = estimate at paid list price"
                if cost is not None else "no list price configured for this model")
        try:
            result = rt.build_result(usage, llm.model, cost, note)
        except Exception as e:  # noqa: BLE001 - still hand back state and usage rather than nothing
            print(f"[worker] build_result failed: {e!r}", file=sys.stderr)
            result = {"outcome": "failed", "facts": {}, "evidence_ids": [], "policy_violations": 0,
                      "state": rt.export_state(), "usage": {**usage, "model": llm.model, "cost": cost},
                      "trace": [{"kind": "worker", "name": "build_result_failed", "status": "failed",
                                 "error": repr(e)}]}
        (run_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str),
                                             encoding="utf-8")
    return rc


if __name__ == "__main__":
    sys.exit(run(Path(sys.argv[1]), sys.argv[2]))
