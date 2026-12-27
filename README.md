# VAIDH Agentic AI — legal matter assistant

This is one agentic application for Mehta & Rao Legal's matter A (Aster Components v. Horizon Assemblies).
It covers the five assignment tasks: orchestration, memory, investigation, proactive workflow, and
evaluation/optimisation. The Streamlit UI, the common-benchmark CLI adapter and the experiment runners all share
one core package (`vaidh/`).

| start here | what it is |
|---|---|
| [STARTUP_CODES.md](STARTUP_CODES.md) | every command to run on a fresh machine, in order: setup, checks, the app, live reruns, reset, troubleshooting |
| [docs/guide/VAIDH_project_guide.pdf](docs/guide/VAIDH_project_guide.pdf) | illustrated project guide: architecture, each task's design and results, failures, how to reproduce |
| [docs/deeper_investigations.md](docs/deeper_investigations.md) | the two deeper experimental investigations (Task 2 memory, Task 5 prompt transfer): hypothesis, own scenario, controls, results, failures |
| [results/SUMMARY.md](results/SUMMARY.md) | headline results of every task, with the run tags behind each number |
| [results/VERIFY.md](results/VERIFY.md) | offline verification report: committed results re-derived from the committed raw runs |
| `results/results.csv` | every metric of every run (2,184 rows), each with a `raw_trace_path` into `runs/` |
| `runs/` | raw evidence: one folder per run with its trace, every model call, and the final state |
| `memory.md` | the running engineering log, including every failure and fix |
| [docs/screenshots/](docs/screenshots/) | screenshots of the application (also shown [below](#application)) |

## Quick start (no API key needed)

```sh
git clone https://github.com/Aritraghoshdastidar/iit_kanpur_Agentic_AI_law
cd iit_kanpur_Agentic_AI_law
# from git: copy the supplied VAIDH_Agentic_AI_Data_230/ folder here (the submission ZIP already includes it), then:
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1     # Windows   (Linux / macOS / Git Bash: bash scripts/setup.sh)
.venv\Scripts\Activate.ps1; $env:PYTHONUTF8 = "1"             # Windows   (bash: . .venv/bin/activate; export PYTHONUTF8=1)
python -m streamlit run app.py                                 # opens http://localhost:8501
```

Setup creates `.venv`, installs the dependencies, checks the data pack, runs the 99 unit tests and re-verifies every
committed result (expected: `0 failed`). It was tested end to end on a fresh clone of this repository. Every
step, with what it should print, the optional live reruns, reset and troubleshooting, is in
**[STARTUP_CODES.md](STARTUP_CODES.md)**.

## Results at a glance

| task | headline (saved runs, re-derived by `scripts/verify_offline.py`) |
|---|---|
| T1 orchestration | adaptive planner with a coverage checklist: S01 **9/9** and S02 **8/8** in all 3 trials, 5–7 model calls per request; on the follow-up cases C01+C02 it replanned and met **12/14** required items, while a static plan scored 0/6 (it kept a stale hearing date) |
| T2 memory | versioned memory **20/21** correct answers vs vector 17, recent history 15, rolling summary 9; the only strategy that really forgot the deleted data; **0 leaks** to the client or to a lawyer on another matter; 12 separate processes per run |
| T3 investigation | every accepted citation is checked against the judgment text: **0 false acceptances**; competing interpretations, missing facts and a stop reason are recorded; evidence coverage stayed low (at most 2 of 6 passages) |
| T4 proactive workflow | proactive and adaptive found **every** material change (recall 1.0, precision 1.0) vs 0.6 for reactive; a write approved for a superseded hearing date was **blocked**; recovery from injected faults and restarts 3/3 with **0 duplicate effects** |
| T5 benchmark | proposed system **12/12** vs single-agent baseline **6/12** on the common cases, with **62 vs 105** model calls; best evaluator (rubric judge) caught 10/14 failures with 8 false alarms; the prompt optimiser neither helped nor hurt on unseen stress cases |

Every number links to its runs in [results/SUMMARY.md](results/SUMMARY.md); failures and limitations are listed
[below](#limitations).

## Architecture

![System design: one shared core serves the Streamlit app, the benchmark adapter and the experiment runners](docs/diagrams/D1_system_design.png)

- **One core, five tasks.** The app, the command-line benchmark adapter (`agent.py`, `baseline.py`) and the
  experiment runners all use the same tools, permission checks, verifier, orchestrators, memory and workflow
  engine in `vaidh/`.
- **The model never writes directly.** It requests a tool; the tool checks the actor's permissions, that the
  source version is still current, and (for actions) an exact approval, before anything is saved.
- **Everything is traced.** Each run folder holds every event and every model call, so any result can be
  replayed and re-scored without a key.
- **Answer keys are locked away.** Evaluation-only files are refused to the agent, its tools, memory and the
  optimiser (`vaidh/config.py: guard_path`).

More diagrams (alternative architecture D2, memory lifecycle D3) are in [docs/diagrams/](docs/diagrams/) and
explained in the [project guide](docs/guide/VAIDH_project_guide.pdf).

## For reviewers: three levels of reproduction

| level | needs | time | command | what it shows |
|---|---|---|---|---|
| 1. verify | data pack, no API key | ~30 s (+75 s tests) | `python scripts/verify_offline.py --tests` | every committed result is re-derived from the committed raw runs by the task's own scorer; `results.csv` rebuilds identically; every trace path exists; reported model calls match the raw call logs |
| 2. smoke | data pack, no API key | ~10 s | `python scripts/smoke_offline.py` | the real pipelines (worker processes, restarts, approvals, memory store, the supplied `check.py`) run end to end with a deterministic scripted model |
| 3. rerun live | data pack + free Gemini key | 3–15 min per task | `bash experiments/<task>/run.sh <new tag>` | new runs with the live model, scored by the same scorers (table below) |

Level 1 is the fastest check of the submission: no number in `results/` is typed by hand, and the script shows
it. Live reruns use temperature 0, but a hosted model is not bit-for-bit deterministic, so expect small
differences (trial counts are 1–3; see Limitations).

## Setup

Starting from nothing? [STARTUP_CODES.md](STARTUP_CODES.md) lists every command in order, for Windows PowerShell and
for Linux / macOS / Git Bash, with what each step should print. The same steps in brief:

Requirements: Python 3.10+ (tested on 3.13.7, CPU only, Windows 11; the experiment scripts are bash), the
supplied data pack, and for live runs only a free-tier Gemini key.

1. Get the code: `git clone https://github.com/Aritraghoshdastidar/iit_kanpur_Agentic_AI_law`, or download the
   ZIP from GitHub, or build one from a checkout with `python scripts/make_zip.py`.
2. Place the supplied data pack folder `VAIDH_Agentic_AI_Data_230/` in the repository root (or set
   `VAIDH_DATA=<path>`). It is not in git (110 MB, supplied with the assignment); the submission ZIP already
   includes it.
3. Run the setup script. It creates `.venv`, installs the dependencies, creates `.env` from the template, checks
   the data pack, and runs the 99 unit tests and the offline verification:

```sh
bash scripts/setup.sh                 # Linux / macOS / Git Bash;  --locked for the exact tested versions
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1      # Windows PowerShell;  -Locked
```

Manual equivalent:

```sh
python -m pip install -r requirements.txt        # or requirements-lock.txt (exact tested versions)
cp .env.example .env                             # add GEMINI_API_KEY only for live runs
export PYTHONUTF8=1                              # required on Windows: cp1252 cannot read the data pack
python VAIDH_Agentic_AI_Data_230/verify_data.py
python scripts/verify_offline.py --tests        # unit tests + offline verification; rewrites results/VERIFY.md identically
```

## Models and configuration

| config | provider / model | settings | use |
|---|---|---|---|
| A (primary) | Google Gemini `gemini-3.1-flash-lite`, free tier, OpenAI-compatible endpoint | temperature 0; 1,024 output tokens per call unless a step sets more; 4 attempts; client throttle 14 requests/min | every graded run |
| B | Groq `openai/gpt-oss-120b`, free tier | temperature 0 | Task 2 model-configuration comparison (t2b-groq) and one Task 1 probe (t1x-groq) |
| scripted | deterministic replay (`VAIDH_PROVIDER=scripted VAIDH_SCRIPT=module:fn`) | no network | unit tests, smoke test, offline demo |
| query encoder | `BAAI/bge-m3` at revision `5617a9f61b028005a4858fdac845db406aefb181`, pinned in the data pack's `rag/encoder.json` | CPU, normalised | encodes new court-library queries against the supplied vectors; about 2.3 GB, downloaded on first use; query vectors cached in `.cache/` |

The raw logs confirm this: `results/VERIFY.md` counts the provider, model and temperature recorded in every
`llm_calls.jsonl` (3,056 Gemini calls and 18 Groq calls; the rest are scripted test calls).

Configuration is read from `.env` (template `.env.example`); real environment variables win.

| variable | default | meaning |
|---|---|---|
| `VAIDH_PROVIDER`, `VAIDH_MODEL` | `gemini`, `gemini-3.1-flash-lite` | model configuration |
| `GEMINI_API_KEY` (`GROQ_API_KEY` for config B) | — | free-tier key, only for live runs |
| `VAIDH_LLM_TIMEOUT` | 20 s (Task 5 scripts and live app runs: 60 s) | per-call timeout (`experiments/t5/design.md` amendment 1) |
| `VAIDH_LLM_CACHE` | `off` | response cache; always off for trials |
| `VAIDH_MAX_MODEL_CALLS` | — | can only lower a budget (reduced-budget test) |
| `VAIDH_PROMPT_OVERRIDE` | — | `role=file` swaps a prompt version; the swap is recorded in the trace |
| `VAIDH_DATA`, `VAIDH_RUNS` | `./VAIDH_Agentic_AI_Data_230`, `./runs` | data pack and run output locations |

Budgets: story requests use 20 model / 40 tool calls; common cases use each case's own limits; Task 2 packs
1,000 context tokens; Task 4 windows have 5/3/0 calls plus a 2-call repair reserve. Prompts are versioned files
in `prompts/` (`<role>.static|manual|auto.vN.md`), and traces record the prompt version and its hash.

## Re-running the experiments live

Every script takes a **new tag** (for example `rev1`) and writes to new folders, `runs/<task>/<tag>-*` and
`results/<task>/<tag>*.json`. A tag already used by the committed evidence is refused, so a rerun can never
overwrite a committed run. Run from the repository root with bash. The costs are those of the committed run.

| task | command | committed run | model calls / time |
|---|---|---|---|
| T1 orchestration (single, plan-execute, adaptive; S01/S02 + C01/C02) | `bash experiments/t1/run.sh rev1` | t1c | ~43 / 3 min |
| T1 final trials (adaptive_coverage) | `bash experiments/t1/finish.sh rev1` | t1y1–3, t1z1–5 | ~11 per trial |
| T2 memory, 4 strategies, one process per step | `bash experiments/t2/run.sh rev1` | t2e | ~57 |
| T2 model configuration B | `VAIDH_PROVIDER=groq VAIDH_MODEL=openai/gpt-oss-120b bash experiments/t2/run.sh rev1-groq versioned` | t2b-groq | ~14 |
| T2 lessons transfer (matter B) | `bash experiments/t2/run_lessons.sh rev1` | lessons-trial1 | ~10 |
| T3 investigation, 5 strategies × R01/R02 | `bash experiments/t3/run.sh rev1` | t3a | ~57 / 6 min |
| T4 proactive workflow, 3 strategies, faults + restarts | `bash experiments/t4/run.sh rev1` | t4g | ~121 / 9 min |
| T5 36-run common matrix (baseline vs proposed) | `bash experiments/t5/common36.sh rev1` | t5c | ~167 / 14 min |
| T5 reduced budget | `bash experiments/t5/reduced_budget.sh rev1` | t5b | ~30 / 4 min |
| T5 ablation (coverage ledger removed) | `bash experiments/t5/ablation.sh 2 rev1` | t5abl1–2 | ~43 / 6 min |
| T5 optimiser gate v2 + frozen X1/X2 comparison | `bash experiments/t5/gate_v2.sh rev1opt rev1` | opt7 + t5u | ~150 |
| T5 prompts on the frozen stress cases X1/X2 | `bash experiments/t5/prompt_final.sh rev1 single_agent baseline.py` | t5u | ~84 / 11 min |
| T5 evaluators | `python -m vaidh.eval.evaluators --out results/t5/evaluators-rev1.json` (`--no-llm`: rule-based ones only) | evaluators.json | ~108 |
| common checker, one system | `cd VAIDH_Agentic_AI_Data_230/common && python check.py --output ../../results/common/rev1.json --agent python ../../agent.py` (`baseline.py` = single agent) | — | ~4 per case |
| results table | `python -m vaidh.eval.results_csv` (or `--out other.csv`) | results.csv | none |

Single components can be run directly, for example
`python -m vaidh.story.runner --system adaptive_coverage --stop-before E04 --run-dir runs/story/rev1-x`
(systems: single, plan_execute, adaptive, adaptive_coverage; `--disable-units/--disable-tools` for the
unavailable-resource test), and likewise `vaidh.memory.runner`, `vaidh.research.runner` and `vaidh.workflow.runner`.
`gate_v2.sh` writes the retained candidate to `prompts/single_agent.auto.v2.md`, by design.

## Reset

```sh
python scripts/reset.py --tag rev1        # delete the runs and result files of your rerun tag (committed tags are refused)
python scripts/reset.py --restore         # list what differs from the committed runs/, results/, prompts/; add --yes to restore
python scripts/reset.py --caches          # clear .cache/ (LLM cache, query vectors), __pycache__, .pytest_cache
```

Nothing in the data pack is ever modified. Each run has its own folder; runs started from the app go to `runs/ui/`.

## Raw evidence: what a run folder contains

| file | content |
|---|---|
| `trace.jsonl` | every event in order: plans, tool calls with inputs and outputs, verifier verdicts, memory operations, approvals, worker starts and restarts with process ids |
| `llm_calls.jsonl` | every successful model call: purpose, provider/model/temperature, full messages, output, tokens, seconds (failed attempts are counted in the usage totals) |
| `sandbox.json`, `controls.json` | final state (saved work, proposals, ledger, receipts) and the run's controls (budget, faults, disabled resources) |
| `snapshots/` | state after each step (Task 2) or work unit (Task 4) |
| `memory.json`, `probes/` (Task 2) | memory on disk with versions and tombstones; each checkpoint's questions, packed context and answers |
| `judge.json` (Task 3) | the evaluator-side judge's cached verdicts, so re-scoring needs no model calls |
| `t4_score.json` (Task 4) | the scorer's output for that run |

Common-benchmark runs are in `runs/common/<system>/<case>-<time>-<pid>/`; the checker's own output files are in
`results/t5/common/`. `results/results.csv` links each metric to its run folder.

## Application

```sh
python -m streamlit run app.py
```

Use the Python that has `requirements.txt` installed; the app stops with a clear message if it does not.
Pages that show results read the saved files, so the app works without a key; only live runs need one, and they
wait up to 60 s per model call.

The UI has eight pages:
- **Overview**: headline results of all five tasks, read from the saved result files, with each source path.
- **What to demonstrate**: one tab per task (T1–T5). Each "What to demonstrate" requirement is quoted from the
  assignment, followed by what was built, the measured evidence (read from the saved results, no model calls),
  where to show it live in the app, and its known limitation.
- **Assistant**: a story actor asks a request and gets the plan, brief, citations and trace. The official Task 1
  runs and earlier app requests reopen without model calls, in four tabs: *Brief*; *Plan and resource choices*
  (tools used or skipped with reasons, steps and dependencies, ask / defer / stop decisions); *Checklist score*;
  *Trace*.
- **Memory** (Task 2): replays the saved memory runs with **no model calls**: scoreboard, questions and answers
  per checkpoint, memory contents after any step (versions, tombstones), restarts and timeline, lessons.
- **Workflow**: event stream, approvals and restart, live or as a replay of the scripted run.
- **Common benchmark**, three modes: *Single case*; *All cases* (call estimate and explicit consent before using
  the API; batches saved in `runs/ui/batches/`); *Saved runs* (the official T5 matrix, its repeats, the prompt
  experiments on X1/X2 and any saved batch, with **no model calls**).
- **Run explorer**: any saved trace.
- **Results**: `results/results.csv` with filters, and the summary.

### Screenshots

All of these are saved runs, opened without an API key.

<table>
<tr>
<td width="50%" valign="top"><b>Overview</b>: headline results of all five tasks<br><img src="docs/screenshots/01_overview.png" alt="Overview page"></td>
<td width="50%" valign="top"><b>What to demonstrate</b>: each requirement quoted, with its evidence (Task 4 shown)<br><img src="docs/screenshots/02_what_to_demonstrate.png" alt="What to demonstrate page, Task 4 tab"></td>
</tr>
<tr>
<td valign="top"><b>Assistant</b>: <i>Open a saved request</i> → t1y1 → S01 → tab <i>Plan and resource choices</i> (each tool used or skipped with a reason, steps and dependencies)<br><img src="docs/screenshots/03_assistant_plan.png" alt="Assistant page, plan and resource choices"></td>
<td valign="top"><b>Memory</b>: run <i>Final round · t2e</i>, <i>Score v2</i> → tab <i>Scoreboard</i> (four strategies, same sessions)<br><img src="docs/screenshots/04_memory_scoreboard.png" alt="Memory page, scoreboard"></td>
</tr>
<tr>
<td valign="top"><b>Memory</b> → tab <i>Questions and answers</i>: every checkpoint question, per strategy, with why an answer missed<br><img src="docs/screenshots/05_memory_questions.png" alt="Memory page, questions and answers"></td>
<td valign="top"><b>Workflow</b>: run <code>t4g-adaptive</code> → tab <i>Change notes</i> (changes found before anyone asked)<br><img src="docs/screenshots/06_workflow_change_notes.png" alt="Workflow page, change notes"></td>
</tr>
<tr>
<td valign="top"><b>Workflow</b> → tab <i>Approvals &amp; receipts</i>: exact approvals and the effects actually committed<br><img src="docs/screenshots/07_workflow_approvals.png" alt="Workflow page, approvals and receipts"></td>
<td valign="top"><b>Common benchmark</b> → <i>Saved runs</i> → <i>Official T5 matrix (t5c)</i>: proposed 12/12 vs baseline 6/12, with the checker's failed fields<br><img src="docs/screenshots/08_common_benchmark.png" alt="Common benchmark page, official T5 matrix"></td>
</tr>
</table>

Permissions are trusted-actor scope (matter AND visibility), enforced in tools, not in prompts.

## Layout

| path | purpose |
|---|---|
| `app.py`, `agent.py`, `baseline.py`, `plan_execute.py` | Streamlit UI; checker adapters (proposed system, single agent, static plan-execute) |
| `vaidh/config.py`, `llm.py`, `trace.py`, `store.py` | paths, providers, guard on evaluation-only files; LLM client with call/token accounting; tracer; JSON store |
| `vaidh/permissions.py` | matter + visibility checks |
| `vaidh/library/` | court library: 8 units, plain/metadata dense retrieval, BM25 |
| `vaidh/bench/` | common benchmark sandbox, tools, worker process (real restart), adapter |
| `vaidh/agents/`, `vaidh/orchestration/` | single agent; static plan-execute; adaptive planner (validate, replan, verify, coverage ledger) |
| `vaidh/story/` | story replay, workspace, coverage items |
| `vaidh/memory/` | 4 memory strategies, experiential lessons |
| `vaidh/research/` | investigation strategies with citation verification |
| `vaidh/workflow/` | reactive / proactive / adaptive event workflow, approvals, fault recovery, restart |
| `vaidh/optimize/` | prompt optimiser: failure attribution, dev regression check, held-out gate, rollback |
| `vaidh/eval/` | scorers per task, evaluators, results.csv builder |
| `vaidh/ui/` | Streamlit pages |
| `experiments/` | labels and rubrics fixed before comparison, design notes, run scripts, frozen stress cases, tag guard |
| `prompts/` | versioned prompts |
| `scripts/` | setup, offline verification, smoke test, reset, ZIP builder |
| `results/` | per-task result JSON, `results.csv`, `SUMMARY.md`, `VERIFY.md`; `invalid/` and `superseded/` kept and explained |
| `runs/` | raw per-run evidence |
| `tests/` | 99 unit tests and the scripted model policies |
| `STARTUP_CODES.md` | every command from a fresh machine to the running app |
| `docs/` | project guide (PDF + generator), the two deeper investigations, reference diagrams D1–D3, app screenshots, research notes |

## Evaluation-only data

`common/expected.json` and `research/reference_evidence.json` are never read by the agent, its tools, its memory
or the prompt optimiser. `vaidh.config.guard_path` refuses them in agent-side loaders, and a test checks this.
Only the scorers read them. The optimiser sees only the checker's failed-check paths on its dev cases, never the
expected values.

## Invalid and superseded runs

- `invalid`: the Gemini free-tier daily quota (429) or a provider outage ended the run (t1h, t2c, t2d, t4d, t5q, fix2,
  two t4f adaptive attempts), or a bug that was since fixed (t4a malformed source_versions). Their run folders are
  kept, under `invalid/` where they were moved.
- `superseded`: replaced after a scorer or detector fix, for example the T5 X1 policy-violation false positive,
  which was rescored and noted.

Both are kept in `results/` and marked in the `validity` column of `results.csv`. Changes made after a result was
first scored are labelled POST-FIX in `results/SUMMARY.md` and `memory.md`.

## Limitations

- Small trial counts (1–3 per condition) on one free-tier model; live reruns will differ slightly.
- Task 3 evidence coverage is low for every strategy (at most 2 of the 6 needed passages).
- Task 4 timely window recall is 0.4.
- The coverage ledger was designed after seeing dev misses, and its ablation has two trials.
- The automatic prompt optimiser neither helped nor hurt on the unseen stress cases.
- Parallel execution gave no time saving.

All of these are reported in `results/SUMMARY.md` and `memory.md`.
