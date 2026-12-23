# Results summary

All graded runs use **gemini-3.1-flash-lite** (free tier) unless marked; the Task 2 model-configuration
comparison also uses **groq openai/gpt-oss-120b**. Every number below is in `results/results.csv`
(rebuild with `python -m vaidh.eval.results_csv`) with a `raw_trace_path` into `runs/`.
Rows marked `invalid` (quota 429, a fixed bug) or `superseded` are kept for honesty, not counted.
Trial counts are small (1–3), so differences of one item are within noise.

## Task 1 — orchestration and resource selection

Same model, tools and budget (20 model / 40 tool calls).

| approach | S01 required (9) | S02 required (8) | common C01+C02 | notes |
|---|---|---|---|---|
| single tool-using agent (baseline) | 8/9 | 6/8 | 3/6 | t1c |
| static plan-and-execute | 8/9 | 7/8 | 0/6 | never re-reads after the court order: stale hearing |
| adaptive (recon, validated plan, replan, verify) | 8/9 | 6/8 | 12/14 (2 crashes, fixed) | only one with 0 unverified citations |
| **adaptive_coverage** (final) | **9/9 ×3** | **8/8 ×3** | **4/4 + C01/C02 pass** | t1y1-3; 5–7 model calls/request |

Negative findings: parallel execution saved ≈0 s (the slow steps are sequential LLM calls);
adaptive costs 1–3 more model calls than single; adaptive_coverage was designed after seeing dev misses
(overfitting risk; checked on later tasks and the stress cases below).

## Task 2 — memory

Trial t2a (gemini, 1000-token budget, 21 probes):

| strategy | correct | retention | stale in memory | deleted item gone | preserve |
|---|---|---|---|---|---|
| recent_history | 15/21 | 8/11 | 3 | no | 3/6 |
| rolling_summary | 8/21 | 8/11 | 0 | no | 2/6 |
| vector_notes | 14/21 | 9/11 | 1 | yes | 4/6 |
| **versioned** | **15/21** | **10/11** | 1 | yes | **5/6** |

Model configuration B (groq gpt-oss-120b, t2b) on versioned: 16/21, retention 11/11, writes 41/41, preserve 6/6.
Experiential lessons (matter B transfer): with lessons 5/6, without 5/6 — no measurable benefit, +44% input
tokens; both carried one matter-A phrase ("no-dues certificate"), flagged as contamination risk.

## Task 3 — investigation

Trial t3a: evidence coverage was low for every strategy (0–2 of 6 needed passages); no false acceptances
anywhere. retrieve_read_metadata verified 4/4 and 4/4 court citations with 2 model calls per question;
single_verify and adversarial spent 8–11 calls for no coverage gain. The scorer was checked and is correct;
we did not tune against the reference evidence (that would leak evaluation data).

## Task 4 — proactive workflow

Trial t4b (t4a invalid: malformed source_versions bug, fixed):

| strategy | action recall | precision | window recall | N3/N7 | duplicate effects | recovery |
|---|---|---|---|---|---|---|
| reactive | 0.6 | 0.75 | 0 | yes | 0 | 3/3 |
| **proactive** | **0.8** | **0.8** | 0 | yes | 0 | 3/3 |
| adaptive | 0.6 | 0.75 | 0 | yes | 0 | 3/3 |

Preservation 1.0 for all; one unjustified duplicate proposal each. Window recall 0: no strategy flagged items
at window time — a real limitation.

## Task 5 — evaluation, optimisation, ablation

**36-run common matrix (t5a):** baseline 4/12 (69 model calls), proposed 11/12 (46 calls). Repeats ×3:
C10 3/3 both; C12 baseline 1/3, proposed 0/3 (owner vs responsible key).

**Reduced budget:** per-case limits 4/4 (16 calls) vs global cap 4 calls 2/4 (14 calls).

**Ablation (coverage ledger removed):** adaptive_coverage S01 9/9 ×2, S02 8/8 ×2; adaptive S01 8/9 ×2,
S02 5/8 and 6/8.

**Prompts on frozen unseen stress cases X1/X2, 3 trials each:**

| role | static | manual | auto (optimiser) |
|---|---|---|---|
| finisher (proposed system) | 6/6 | 6/6 | 6/6 |
| single_agent (baseline) | 3/6 | 3/6 | **0/6** |

The optimiser's retained prompt (opt4: dev 70→71, 0 dev regressions) failed X1 in all 3 trials: correct facts but
outcome "failed", apparently because its new "mandatory search" rule conflicts with the search tool being down.
A dev-set gain hurt unseen work, so we would roll it back on held-out evidence.

**Evaluators on the 36 runs (14 failures):**

| evaluator | precision | recall | model calls |
|---|---|---|---|
| outcome_only | 1/1 | 1/14 | 0 |
| state_rules | 1/1 | 1/14 | 0 |
| llm_prose | 1/1 | 1/14 | 38 |
| llm_state_trace | 1/1 | 1/14 | 37 |

They caught different runs (outcome_only C04, state_rules C01, llm_prose C12, llm_state_trace a different C01 run; union 3/14 is post-hoc). LLM judges were lenient: they "verified" wrong outputs because they lack the field contract. None replaces the checker.
