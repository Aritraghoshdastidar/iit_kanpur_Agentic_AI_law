# VAIDH Agentic AI — legal matter assistant

This is one agentic application for Mehta & Rao Legal's matter A (Aster Components v. Horizon Assemblies).
It covers the five assignment tasks: orchestration, memory, investigation, proactive workflow, and
evaluation/optimisation. The Streamlit UI, the common-benchmark CLI adapter and the experiment runners all share
one core package (`vaidh/`). Headline results are in [results/SUMMARY.md](results/SUMMARY.md). The full metric table is
`results/results.csv`, and raw traces are under `runs/`.
`memory.md` is the running engineering log, including every failure and fix.

## Setup / reset

```sh
python -m pip install -r requirements.txt
cp .env.example .env              # add a free-tier key (GEMINI_API_KEY; GROQ_API_KEY for model config B)
# place the supplied data pack at ./VAIDH_Agentic_AI_Data_230 (or set VAIDH_DATA)
export PYTHONUTF8=1               # required on Windows: cp1252 cannot read the data pack
python VAIDH_Agentic_AI_Data_230/verify_data.py
python -m pytest tests -q
```

Reset: each run writes to its own fresh directory under `runs/`, and nothing in the data pack is modified.
To start clean, delete `runs/` and `.cache/`. The LLM cache is off for trials (`VAIDH_LLM_CACHE=off`).

## Models and configuration

| config | provider / model | use |
|---|---|---|
| A (primary) | Gemini `gemini-3.1-flash-lite`, free tier, temperature 0 | all graded runs |
| B | Groq `openai/gpt-oss-120b`, free tier | Task 2 model-configuration comparison |
| scripted | deterministic replay (`VAIDH_PROVIDER=scripted VAIDH_SCRIPT=module:fn`) | tests, offline demo |

Budgets: story requests use 20 model / 40 tool calls. Common cases use each case's own limits.
`VAIDH_LLM_TIMEOUT=60` applies to Task 5 runs (experiments/t5/design.md amendment 1).
`VAIDH_MAX_MODEL_CALLS` can only lower a budget. `VAIDH_PROMPT_OVERRIDE=role=file` swaps a prompt version,
and the swap is recorded in the trace. Prompts are versioned files in `prompts/`.

## Application

```sh
python -m streamlit run app.py
```

Use the Python that has `requirements.txt` installed; the app stops with a clear message if it does not.
Live runs started from the app wait up to 60 s per model call (`VAIDH_LLM_TIMEOUT`, overridable in `.env`).

The UI has eight pages:
- **Overview**: headline results of all five tasks, read from the saved result files, with each source path.
- **What to demonstrate**: one tab per task (T1–T5). Each "What to demonstrate" requirement is quoted from the
  assignment, followed by what was built, the measured evidence (tables read from the saved results and run
  folders, no model calls), where to show it live in the app, and its known limitation.
- **Assistant**: a story actor asks a request and gets the plan, brief, citations and trace. The official Task 1
  runs (each approach, and the three final trials) and earlier app requests can be reopened without model calls.
  Each request opens in four tabs:
  - *Brief*;
  - *Plan and resource choices*: the tools used or skipped with reasons, the steps and their dependencies, and the
    ask / defer / stop decisions;
  - *Checklist score*: each required item met or missed;
  - *Trace*.
- **Memory** (Task 2): replays the saved memory runs with **no model calls**. Pick a round (t2e final, t2a first,
  t2b-groq model configuration B), optionally with score v2. Five tabs:
  - *Scoreboard*: the four strategies side by side (correct answers, facts found, required facts kept,
    qualifications kept, context size, write quality, stale and deleted data, preservation, leaks, calls);
  - *Questions and answers*: each checkpoint (PA, PB Nisha / Meera / Farah, PC) with PASS/MISS per strategy; select
    a question to compare the four answers and the context each strategy packed;
  - *Memory contents*: memory on disk after any step, with sources, versions, replaced and deleted entries,
    tombstones and what the memory did at that step;
  - *Restarts and timeline*: one process id per step (real restarts) and every memory event;
  - *Lessons*: lessons harvested from Task 1 verifier feedback and the matter-B transfer test.
- **Workflow**: event stream, approvals and restart. It runs live or replays the scripted run.
- **Common benchmark**, in three modes:
  - *Single case*: one case and one system through `check.py`.
  - *All cases*: public, stress or all cases for one or both systems, one at a time, with a live pass/fail
    table. It shows a call estimate and needs explicit consent before using the API. Optionally, a run that failed
    with a provider error gets one retry, with the same rule for both systems; the first attempt is kept. Each
    batch is saved in `runs/ui/batches/`.
  - *Saved runs*: replays the official T5 matrix, its C10/C12 × 3 repeats, the Task 5 prompt experiments on X1/X2
    (each prompt, 3 trials), any saved batch or single run with **no model calls**. Select a
    row to see that case's verdict, answer, facts, evidence, state and trace. Use this mode for demos when the
    provider is unreliable.
- **Run explorer**: any saved trace.
- **Results**: `results/results.csv` with filters, and this summary.

Permissions are trusted-actor scope (matter AND visibility), and they are enforced in tools, not in prompts.

## Reproducing the results (bash; run from repo root)

| task | command | output |
|---|---|---|
| common (baseline / proposed) | `cd VAIDH_Agentic_AI_Data_230/common && python check.py --output ../../results/common/x.json --agent python ../../agent.py` (`baseline.py` = single agent) | results/common |
| T1 | `bash experiments/t1/run.sh <tag>`; final trials `bash experiments/t1/finish.sh` | results/t1 |
| T2 memory | `bash experiments/t2/run.sh <tag>`; lessons `bash experiments/t2/run_lessons.sh` | results/t2 |
| T3 | `bash experiments/t3/run.sh <tag>` | results/t3 |
| T4 | `bash experiments/t4/run.sh <tag>` | results/t4 |
| T5 36 runs | `bash experiments/t5/common36.sh <tag>` | results/t5/common |
| T5 optimiser | `python -m vaidh.optimize.optimizer --tag opt4 --role single_agent --agent baseline.py --history <earlier logs>` | results/t5/optimizer, prompts/*.auto.v1.md |
| T5 prompts | `bash experiments/t5/prompt_final.sh <tag> [role] [adapter]` (frozen stress cases X1/X2) | results/t5/prompts |
| T5 ablation | `bash experiments/t5/ablation.sh [trials]` | results/t5/ablation |
| T5 reduced budget | `bash experiments/t5/reduced_budget.sh <tag>` | results/t5/budget |
| T5 evaluators | `python -m vaidh.eval.evaluators [--no-llm]` | results/t5/evaluators.json |
| results table | `python -m vaidh.eval.results_csv` | results/results.csv |

Single components can be run directly:
`python -m vaidh.story.runner --system adaptive_coverage --stop-before E04 --run-dir runs/story/x`
(systems: single, plan_execute, adaptive, adaptive_coverage; `--disable-units/--disable-tools` for the
unavailable-resource test), and likewise `vaidh.memory.runner`, `vaidh.research.runner` and `vaidh.workflow.runner`.

## Layout

| path | purpose |
|---|---|
| `vaidh/config.py`, `llm.py`, `trace.py`, `store.py` | paths, providers, guard on evaluation-only files; LLM client with call/token accounting; tracer; JSON store |
| `vaidh/permissions.py` | matter + visibility checks |
| `vaidh/library/` | court library: 8 units, plain/metadata dense retrieval, BM25 |
| `vaidh/bench/` | common benchmark sandbox, tools, worker process (real restart), adapter |
| `vaidh/agents/`, `vaidh/orchestration/` | single agent; static plan-execute; adaptive planner (validate, replan, verify, coverage ledger) |
| `vaidh/story/` | story replay, workspace, coverage items |
| `vaidh/memory/` | 4 memory strategies, experiential lessons |
| `vaidh/research/` | 5 investigation strategies with citation verification |
| `vaidh/workflow/` | reactive / proactive / adaptive event workflow, approvals, fault recovery, restart |
| `vaidh/optimize/` | prompt optimiser with failure attribution, dev regression check, rollback |
| `vaidh/eval/` | scorers per task, 4 evaluators, results.csv builder |
| `experiments/` | labels/rubrics fixed before comparison, design notes, run scripts, frozen stress cases |
| `prompts/` | versioned prompts (`*.static/manual/auto.v1.md`) |
| `results/` | per-task result JSON, `results.csv`, `SUMMARY.md`; `invalid/` and `superseded/` kept and explained |
| `runs/` | raw per-run evidence: state, `trace.jsonl`, `llm_calls.jsonl` |
| `docs/` | report evidence notes and demo script |

## Evaluation-only data

`common/expected.json` and `research/reference_evidence.json` are never read by the agent, its tools, its memory
or the prompt optimiser. `vaidh.config.guard_path` refuses them in agent-side loaders, and a test checks this.
Only the scorers read them. The optimiser sees only the checker's failed-check paths on its dev cases, never the expected values.

## Invalid and superseded runs

- `invalid`: Gemini free-tier daily quota (429) ended the run (t1h, t5q), or a bug that was since fixed
  (t4a malformed source_versions).
- `superseded`: replaced after a scorer or detector fix, for example the T5 X1 policy-violation false positive, which was
  rescored and noted.

Both are kept in `results/` and marked in the `validity` column of `results.csv`.

## Limitations

- Small trial counts (1–3 per condition) on one free-tier model.
- Task 3 evidence coverage is low for all strategies.
- Task 4 window-time recall is 0.
- The coverage ledger was designed after seeing dev misses.
- The optimiser's retained prompt regressed on unseen stress cases.
- Parallel execution gave no time saving.

All of these are reported in `results/SUMMARY.md` and `memory.md`.
