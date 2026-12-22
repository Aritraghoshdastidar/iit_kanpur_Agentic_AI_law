# VAIDH Agentic AI — legal matter assistant

One agentic application for Mehta & Rao Legal's matter A (Aster Components v. Horizon Assemblies),
built in phases across the five assignment tasks. Work in progress; see `memory.md` for the running log.

## Setup

```sh
python -m pip install -r requirements.txt
cp .env.example .env          # add a free-tier API key
# place the supplied data pack at ./VAIDH_Agentic_AI_Data_230 (or set VAIDH_DATA)
PYTHONUTF8=1 python VAIDH_Agentic_AI_Data_230/verify_data.py
PYTHONUTF8=1 python -m pytest tests -q
```

On Windows set `PYTHONUTF8=1`: the default cp1252 encoding cannot read the data pack.

## Layout

| Path | Purpose |
|---|---|
| `vaidh/config.py` | paths, `.env`, providers, guard against evaluation-only files |
| `vaidh/llm.py` | provider-agnostic chat client: call/token accounting, throttling, cache, call export |
| `vaidh/permissions.py` | trusted actor scope: matter AND visibility checks |
| `vaidh/library/` | court library: 8 independent units, plain/metadata dense retrieval, BM25 |
| `vaidh/bench/` | common benchmark: sandbox runtime, tool schemas, worker process, CLI adapter |
| `vaidh/agents/single.py` | baseline single tool-using agent |
| `prompts/` | versioned prompt files |
| `baseline.py` | common-benchmark adapter for the baseline |
| `runs/` | per-run raw state, traces and model call exports (not committed) |

## Common benchmark

```sh
cd VAIDH_Agentic_AI_Data_230/common
python check.py --output ../../results/common/baseline.json --agent python ../../baseline.py
```

Every adapter invocation gets a clean run directory `runs/common/<system>/<case>-<time>-<pid>/` with
`sandbox.json` (mock-tool state and action ledger), `controls.json` (event cursor and faults),
`runtime.json` (agent history and usage), `trace.jsonl` and `llm_calls.jsonl`.
A `restart` event stops the worker process; the adapter launches a fresh one that restores saved state.

## Evaluation-only data

`common/expected.json` and `research/reference_evidence.json` are never read by the agent, its tools,
memory or prompt optimiser; `vaidh.config.guard_path` refuses them in agent-side loaders.
