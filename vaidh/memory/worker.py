"""One process = one step of the Task 2 schedule (ingest a session, or answer a probe).

Usage: python -m vaidh.memory.worker <run_dir> <strategy> <step>
Every step starts a fresh interpreter and rebuilds its context from the persisted memory file only,
so each probe tests recall after a real process restart.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from .. import config
from ..llm import LLMClient, Usage
from ..prompts import load, override
from ..story.fixture import StoryFixture
from ..store import JsonDoc
from ..trace import Tracer
from .strategies import STRATEGIES

LABELS = config.ROOT / "experiments" / "t2" / "labels.json"


def probe_questions(labels: dict, probe: str) -> dict[str, dict]:
    reqs = StoryFixture().requests
    p = labels["probes"][probe]
    out = {}
    for qid, q in p["questions"].items():
        if q == "same":
            q = labels["probes"]["PA"]["questions"][qid]
        elif q == "same_as_PB_nisha":
            q = labels["probes"]["PB_nisha"]["questions"][qid]
        if str(q["q"]).startswith("<S"):
            q = {**q, "q": reqs[p["request_from_story"]]["text"]}
        out[qid] = q
    return out


def run(run_dir: Path, strategy: str, step: str) -> int:
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    sessions = json.loads((run_dir / "sessions.json").read_text(encoding="utf-8"))
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    state = JsonDoc(run_dir / "memory.json", default={"strategy": strategy})
    tracer = Tracer(run_dir / "trace.jsonl", worker=f"{step}@{os.getpid()}")
    llm = LLMClient(call_log=run_dir / "llm_calls.jsonl", max_tokens=2048,
                    temperature=cfg.get("temperature", 0.0))
    actors = StoryFixture().actors
    strat = STRATEGIES[strategy](state.data, llm, tracer, actors, budget=cfg["budget_tokens"])
    tracer.emit("worker", "started", step=step, pid=os.getpid(), strategy=strategy, llm=llm.settings)
    t0 = time.time()
    rc = 0
    try:
        if step in sessions:
            strat.ingest(sessions[step])
        else:
            probes = [p for p in labels["probes"] if p == step or p.startswith(step + "_")]
            p_answer, sha = load(override("mem_answer.static.v2"))
            for probe in probes:
                spec = labels["probes"][probe]
                actor = actors[spec["actor"]]
                qs = probe_questions(labels, probe)
                ctx = strat.context(actor, {k: v["q"] for k, v in qs.items()})
                user = (f"Person asking: {actor.name} ({actor.actor_id}); matters {list(actor.allowed_matters)}; "
                        f"may see {list(actor.allowed_visibility)}.\nTime: {spec['time']}\n\n"
                        f"MEMORY CONTEXT:\n{ctx['text'] or '(nothing available to this person)'}\n\nQUESTIONS:\n"
                        + json.dumps({k: v["q"] for k, v in qs.items()}, ensure_ascii=False))
                before = llm.usage.input_tokens
                resp = llm.chat([{"role": "system", "content": p_answer}, {"role": "user", "content": user}],
                                json_mode=True, purpose=f"answer:{probe}", max_tokens=2048)
                from ..orchestration.planned import parse_json
                answers = parse_json(resp.content).get("answers") or {}
                out = {"probe": probe, "actor": actor.actor_id, "questions": {k: v["q"] for k, v in qs.items()},
                       "context": ctx, "answers": answers, "prompt_sha": sha,
                       "answer_input_tokens": llm.usage.input_tokens - before}
                (run_dir / "probes").mkdir(exist_ok=True)
                (run_dir / "probes" / f"{probe}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                                                 encoding="utf-8")
                tracer.emit("task", "probe_answered", probe=probe, actor=actor.actor_id,
                            context_tokens=ctx["tokens"], context_refs=ctx["refs"][:80])
    except Exception as e:  # noqa: BLE001 - recorded, memory still saved
        import traceback
        tracer.emit("worker", "error", status="failed", step=step, error=repr(e), tb=traceback.format_exc()[-1500:])
        rc = 1
    finally:
        u = Usage.from_dict(state.data.get("usage") or {})
        u.add(llm.usage)
        state.data["usage"] = u.to_dict()
        state.data.setdefault("steps", []).append({"step": step, "pid": os.getpid(), "rc": rc,
                                                   "seconds": round(time.time() - t0, 2),
                                                   "model_calls": llm.usage.model_calls})
        state.save()
        snap = run_dir / "snapshots"
        snap.mkdir(exist_ok=True)
        shutil.copyfile(run_dir / "memory.json", snap / f"{len(state.data['steps']):02d}-{step}.json")
    return rc


if __name__ == "__main__":
    sys.exit(run(Path(sys.argv[1]), sys.argv[2], sys.argv[3]))
