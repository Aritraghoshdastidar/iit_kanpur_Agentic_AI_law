# Results summary

All graded runs use **gemini-3.1-flash-lite** (free tier) unless marked; the Task 2 model-configuration
comparison also uses **groq openai/gpt-oss-120b**. Every number below is in `results/results.csv`
(rebuild with `python -m vaidh.eval.results_csv`) with a `raw_trace_path` into `runs/`.
Rows marked `invalid` (quota 429, a fixed bug) or `superseded` are kept for honesty, not counted.
Trial counts are small (1–3), so differences of one item are within noise.

**24 Dec research-driven fix round.** Before changing anything we surveyed published methods for each weakness;
the findings, sources and decisions are in `docs/research_notes.md`. All runs from that round are labelled
POST-FIX. Results:
- **T5 final:** t5c, proposed 12/12, with outcome reask validation.
- **T4:** t4g, with the repair reserve. Adaptive now finds N2/N6 itself, precision 1.0.
- **T5 evaluators:** a rubric judge, recall 10/14 vs 1/14.
- **T2:** score v2 with date normalisation, versioned 20/21.
- **T3:** t3f quote-first gave no coverage gain, so T3 stops.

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

**t2e (memory prompts v2 + value rendering, same model and budget; t2c/t2d invalid, quota):**

| strategy | correct | recall | retention | preserve | calls |
|---|---|---|---|---|---|
| recent_history | 15/21 | 18/24 | 8/11 | 4/6 | 6 |
| rolling_summary | 9/21 | 17/24 | 8/11 | 2/6 | 17 |
| vector_notes | 17/21 | 20/24 | 10/11 | 5/6 | 19 |
| **versioned** | **18/21** | **22/24** | **11/11** | 5/6 | 15 |

The three remaining versioned misses come from how the rubric matches text:
- Two answers were right but written as ISO dates (2026-04-11 and 2026-04-23), where the rubric looks for "11 april".
- One said "cannot be provided" for the deleted phone number, where the rubric expects "deleted/unknown".

The rubric was fixed before the runs and has not been changed after seeing results. There were 0 leaks.

**Score v2 (24 Dec, POST-FIX scorer, no new model calls).** Answer-matching research (PEDANTS, CFMatch) says to
normalise surface forms before matching, so the scorer now rewrites ISO dates in *answers* (never in the rubric)
into words, keeping any time. Rescored t2e (`results/t2/t2e.v2-dates.json`): versioned **20/21**, vector_notes 17,
recent_history 15, rolling_summary 9. Only versioned wrote ISO dates, so the ranking does not change. The one
remaining miss is the "cannot be provided" answer, which is kept as a miss.

Model configuration B (groq gpt-oss-120b, t2b) on versioned: 16/21, retention 11/11, writes 41/41, preserve 6/6.
Experiential lessons (matter B transfer): with lessons 5/6, without 5/6 — no measurable benefit, +44% input
tokens; both carried one matter-A phrase ("no-dues certificate"), flagged as contamination risk.

## Task 3 — investigation

**Trial t3a.** Evidence coverage was low for every strategy, 0–2 of the 6 needed passages, and there were no false
acceptances anywhere. retrieve_read_metadata verified 4/4 and 4/4 court citations with 2 model calls per question.
single_verify and adversarial spent 8–11 calls for no coverage gain.

**t3b: a new strategy, issue_retrieve.** It splits the question into issues, retrieves and reads passages for each
issue, and must cite at least 2 passages per issue. It was designed after t3a and never tuned on the reference.

| question | issue_retrieve evidence | issues | verified court cits | retrieve_read_metadata evidence | issues | verified |
|---|---|---|---|---|---|---|
| R01 | 1/6 | 1/3 | 8 | 1/6 (t3a) | 1/3 | 4 |
| R02 | 0/6 | 0/3 | 7 | 0/6 (t3a) | 0/3 | 4 |
| R03 (held out) | **3/4** | 3/3 | 4 | 2/4 | 3/3 | 0 |

issue_retrieve gave more verified authority and did better on the held-out question. Coverage on R01/R02 did not
change: the agent read 7 of 230 judgments, in narrow slices. We stopped iterating here, because R01/R02 scores come
from the reference file and further tuning against them would leak evaluation data into the design.

**Post-fix attempts t3c and t3d (24 Dec, labelled post-fix, one run each, then T3 design work stopped).**
- t3c `authority_trace`: candidates pooled by rank fusion over every issue query, the saved lead's own cited
  authorities followed into the library, each judgment read at its reasoning sentences (rhetorical-role aid).
- t3d `authority_extract`: t3c plus one extraction call per issue; the quotes are checked in code before the
  final synthesis (invented quotes were dropped: the check works).

| question | issue_retrieve (t3b) | authority_trace (t3c) | authority_extract (t3d) | case_scan (t3e) |
|---|---|---|---|---|
| R01 evidence / issues | **1/6, 1/3** | **1/6, 1/3** | **1/6, 1/3** | 0/6, 0/3 |
| R02 evidence / issues | 0/6, 0/3 | 0/6, 0/3 | 0/6, 0/3 | **2/6, 2/3** |
| R03 (held out) evidence / issues | **3/4, 3/3** | 2/4, 2/3 | 0/4, 0/3 | 2/4, 2/3 |
| false acceptances | 0 | 0 | 0 | 0 |

Neither attempt helped. A post-hoc, evaluator-side count (aggregates only, made after deciding to stop) shows why.
The agent opens the right judgments: it opened the judgment behind 6 of the 6 needed R01 passages, and 4 of the
4 needed R02 court passages. But the needed paragraph was inside a window it actually read only 2/6 and 1/4 times.
It **finds the right case but reads the wrong part of it**. It reads about 3K characters of judgments that are
20–60K long, and the window is chosen by chunk hits or role labels. R03's four needed passages are all in client
documents, which are always read, but the synthesis did not quote them.

**t3e: a tool to search inside one case** (user-approved, post-fix 3). Our own traces showed the agent read only
8–12% of the judgments it opened. `find_in_judgment(document_id, query)` works like Ctrl-F by meaning: it ranks every
3-sentence passage of one judgment by word match (BM25) fused with meaning. Meaning comes from the library's
precomputed chunk vectors; a first version re-encoded passages and took 131 s per judgment. Each use counts as one
tool call. `case_scan` reads 5 cases deeper (2 targeted places each) instead of 7 shallowly, keeps the per-issue
checked quote step, and cites client documents for questions about the matter's own facts.

Results:
- **R02 got its first coverage**: 2/6 passages and 2/3 issues, with 0 false rejections (was 1).
- R01 dropped to 0/6.
- R03 scored 2/4.

The post-hoc count shows better aiming for R02: the needed passage was inside a read window 2/4 times (was 1/4),
while the agent read *less* text (5% vs 8–9%). R01 is unchanged at 2/6, and the synthesis then quoted neither
passage, so the remaining loss there is the writing step. These are single runs with a small model, so ±1–2
passages is within noise. The tool is a real targeting improvement, but overall coverage is still low.

**t3f `quote_first` (post-fix 4, research-backed; see `docs/research_notes.md`).** It combines three published
methods:
- LLM listwise rerank (RankGPT / LegalMALR): find_in_judgment returns 5 places per pooled case, and one model call
  picks which places to read.
- Quote-first-then-answer (LLMQuoter, FRONT, LongCite): per issue, the model must first copy exact quotes from the
  court windows and client documents. The quotes are checked in code.
- A CRITIC-style grounding pass: any checked quote that the final synthesis left out is added as a labelled finding.

The run was repeated with byte-identical output (temperature 0). Each question used 7–8 model calls and 22–29 tool
calls.

| question | t3b | t3e | **t3f** |
|---|---|---|---|
| R01 evidence / issues | 1/6, 1/3 | 0/6, 0/3 | 1/6, 1/3 |
| R02 evidence / issues | 0/6, 0/3 | 2/6, 2/3 | 1/6, 1/3 |
| R03 (held out) evidence / issues | 3/4, 3/3 | 2/4, 2/3 | 1/4, 1/3 |
| false acceptances | 0 | 0 | 0 |

The writing-step loss is gone: in R01, quote-first quoted 1 of the 2 needed passages that were read (t3e quoted 0).
Overall coverage did not rise, though, because the limit is still *locating* the exact paragraph inside a long
judgment. **Final T3 decision: stop.** The fair comparison stays t3a/t3b (designed before any reference score was
seen). t3c–t3f are reported as labelled post-fix attempts, and none is promoted as "the" T3 result.

## Task 4 — proactive workflow

Trial t4b (t4a invalid: malformed source_versions bug, fixed):

| strategy | action recall | precision | window recall | N3/N7 | duplicate effects | recovery |
|---|---|---|---|---|---|---|
| reactive | 0.6 | 0.75 | 0 | yes | 0 | 3/3 |
| **proactive** | **0.8** | **0.8** | 0 | yes | 0 | 3/3 |
| adaptive | 0.6 | 0.75 | 0 | yes | 0 | 3/3 |

Preservation was 1.0 for all, and each strategy made one unjustified duplicate proposal. Window recall was 0: no strategy flagged items at window time, which is a real limitation.

**t4c: saved-work dependency check.** When an authoritative record arrives, a deterministic check flags saved work that now conflicts with it. It made no measured change: recall was 0.6 for all three strategies and window recall stayed 0. The detector found the stale brief at E05 and at E08, but the window agent spent its calls on a rejected `doc:v1` document id and ran out of budget before recording a note. Both causes are fixed:
- tools now accept `doc:v1` ids;
- unresolved dependencies are recorded by the check itself, labelled `identified_by=dependency_check`.

The first rerun, t4d, hit the daily API quota and is kept as invalid. The clean rerun is **t4e**:

| strategy | action recall | window recall | precision | missed | N3/N7 | dup effects | recovery | calls |
|---|---|---|---|---|---|---|---|---|
| reactive | 0.6 | 0 | 1.0 | N2, N6 | yes | 0 | 3/3 | 34 |
| **proactive** | **1.0** | **0.4** | **1.0** | none | yes | 0 | 3/3 | 45 |
| adaptive | 0.6 | 0 | 0.6 | N2, N6 | yes | 0 | 3/3 | 41 |

In proactive, both stale-fact notes, N2 at E05 and N6 at E08, were written by the model itself (`identified_by=model`).
Adaptive shows two failures worth reporting:
- At E05 it dismissed the dependency with a false claim ("BRIEF-A does not exist in the provided scope"). The check
  accepts any dismissal that names the id, so this is a known gap.
- At E08 it said "I have noted this change" but recorded no note: a claim without an effect.

The system note recorded at E08 does not mention the v1 date, so it does not count as N6.
Every strategy still made one duplicate proposal (P3). Preservation was 1.0 throughout.

**t4f: post-fix for the adaptive failures (24 Dec).** Trace root cause: at E05 the model asked
`read_matter_document("BRIEF-A:v2")`, and the tool answered "no available record BRIEF-A", because BRIEF-A is a
saved artifact, not a matter document. The model repeated the tool's misleading answer. Three fixes, shared by
all strategies:
- the tool now returns saved artifacts and memory by id (permission-checked);
- the window gate rejects dismissing a found item as non-existent;
- the gate also rejects a claimed effect ("I have noted/cancelled/proposed/asked") with no matching record, with
  one repair in every window; a claim that stays unsupported is saved flagged, never silently.

Two adaptive attempts were lost to Gemini 503/timeout outages; they are kept in `runs/t4/invalid/`.

| strategy | action recall | window recall | precision | missed | unjustified | window calls | calls |
|---|---|---|---|---|---|---|---|
| reactive | 0.6 | 0 | 0.75 | N2, N6 | P3 dup | 0 | 39 |
| proactive | 1.0 | 0.4 | 0.83 | none | P3 dup | 7 | 46 |
| **adaptive** | **1.0** (was 0.6) | **0.4** (was 0) | **0.83** (was 0.6) | none | none | 6 | 45 |

Read this honestly. Adaptive's N2 and N6 were recorded by the deterministic check (`identified_by=dependency_check`),
not by the model; proactive's N2 and N6 came from the model. At E05 the adaptive model again wrote "I have recorded"
with no record. The new gate caught it, and with no budget left to repair, the review was saved with an
`unsupported_claims` flag. The fix makes the *system* trustworthy (no false claim passes silently). It does not make
the small model truthful. N3/N7 held, recovery was 3/3, there were 0 duplicate effects and preservation was 1.0 for all.

**t4g: a repair reserve (24 Dec, post-fix 2, research-backed).** CRITIC and Reflexion-style loops work only if the
model gets a turn to act on the critique. In t4f the gate caught the false claim but the window had no calls left.
Now each window keeps **2 reserve calls**, which are spent only when the verify gate rejects a review on the last call.
They are counted (`repair_reserve_calls`) and identical for all strategies. Everything else is as in t4f
(same model, 20 s timeout). The run was clean: no 503s or timeouts.

| strategy | action recall | window recall | precision | missed | reserve calls | calls |
|---|---|---|---|---|---|---|
| reactive | 0.6 | 0 | 0.75 | N2, N6 | 0 | 33 |
| proactive | 1.0 | 0.4 | **1.0** | none | 0 | 42 |
| **adaptive** | **1.0** | **0.4** | **1.0** | none | 2 (E05, E08) | 46 |

- Adaptive's N2 and N6 are now `identified_by=model`, where t4f had dependency_check. Both reserve uses fixed
  the same pattern: a missed stale hearing date plus a false "I have recorded". The model then really called
  note_change. No `unsupported_claims` remain in any trace.
- The "unjustified P3" is a duplicate proposal. The scorer counts it, but it is not a duplicate effect: it was
  never executed, and duplicate_effects is 0.
- N3/N7 held, recovery was 3/3, and preservation was 1.0 for all.
- Proactive and adaptive tie on outcomes. Adaptive spends 4 more calls, which buys the repair.

**Live re-check of the current code (27 Dec, POST-FIX 3; scores in `results/t4/checks/`).** Two adaptive replays
were run before the demo; they are checks, not new official results.
- **First, 20 s timeout:** Gemini was slow, and timed-out calls used up the E05 window's budget. The window worker
  failed (exit 1) and, as a side effect, skipped the deterministic dependency notes: recall 0.6, N2/N6 missed.
  Recovery, the stale-write block and the single effect still held.
- **Fix:** the window safety net now also runs when the review fails on a provider error. The notes stay labelled
  `dependency_check` and the worker still reports the error (`vaidh/workflow/worker.py`, test
  `test_window_provider_failure_still_records_dependencies`).
- **Live runs from the app now use a 60 s timeout**, the Task 5 setting. Experiment scripts are unchanged.
- **Second, 60 s timeout:** recall 1.0, window recall 0.4, precision 1.0, N2/N6 found by the model in the windows,
  recovery 3/3, duplicate effects 0, preservation 1.0. This is the same as t4g, including the P3 duplicate
  proposal. It made 48 calls and took 632 s.

## Task 5 — evaluation, optimisation, ablation

**36-run common matrix.** The final run is **t5c** (24 Dec, POST-FIX). It adds outcome validation to
`submit_result`: a malformed outcome such as `"success,"` is now refused with an error, so the agent can resubmit,
following the Instructor "reask" pattern. Before, 14 of 307 single-agent runs had been silently exported as failed.
t5a and t5b are kept and marked superseded.

| run | system | 12 cases | C10/C12 ×3 | model calls (12 + ×3) | in / out tokens (12 cases) |
|---|---|---|---|---|---|
| **t5c** | baseline single agent | 6/12 | 5/6 | 65 + 40 | 86.0K / 2.7K |
| **t5c** | **proposed** | **12/12** | **6/6** | **42 + 20** | 52.2K / 11.8K |
| t5b | baseline single agent | 5/12 | 6/6 | 57 | 82.5K / 2.6K |
| t5b | proposed | 12/12 | 6/6 | 44 | 52.2K / 11.7K |
| t5a | baseline | 4/12 | 4/6 | 69 | 85.5K / 2.7K |
| t5a | proposed | 11/12 | 3/6 | 46 | 52.3K / 11.7K |

The only t5a failure of the proposed system was C12. Its behaviour was correct, and only the fact key differed:
`owner` was given where the checker expects `responsible`, and key names exist only in the evaluation-only `expected.json`.
The fix used only the checker's failed-check path, never an expected value. Shared output normalisation now adds the
canonical vocabulary key for model synonyms, without overwriting anything. This is fitting to the public checker's naming contract,
and it changes both systems, so all 36 runs were repeated.

**Reduced budget:** per-case limits 4/4 (16 calls) vs global cap 4 calls 2/4 (14 calls).

**Ablation (coverage ledger removed):** adaptive_coverage S01 9/9 ×2, S02 8/8 ×2; adaptive S01 8/9 ×2,
S02 5/8 and 6/8.

**Final proposed system on the frozen stress cases X1/X2** (current code, fix3): **6/6**.

**Prompts on frozen unseen stress cases X1/X2, 3 trials each:**

| role | static | manual | auto (optimiser) |
|---|---|---|---|
| finisher (proposed system) | 6/6 | 6/6 | 6/6 |
| single_agent (baseline) | 3/6 | 3/6 | **0/6** |

The optimiser's retained prompt (opt4: dev 70→71, 0 dev regressions) failed X1 in all 3 trials: correct facts but
outcome "failed". **Correction (24 Dec, from the traces):** our earlier guess, that the new "mandatory search" rule
conflicts with the search tool being down, was wrong. In all three X1 trials the answer is correct, but the agent
submitted the outcome as `"success,"`, with a stray comma, and the runtime silently exported that as "failed". See
"Post-fix" below.

**Post-fix: optimiser gate v2** (design.md amendment 3). The opt4 gain was +1 check on one dev trial, on the
cases whose failures the proposer saw, and that check (C12 `facts.responsible`) is now fixed in code by fact-key
aliases. Gate v2 accepts a candidate only if it meets all of these:
- a dev gain with no regression;
- no loss on 6 held-out validation cases (C02 C03 C04 C05 C08 C10), whose failures are never shown to the proposer;
- at most 15% more model calls;
- the same gain in a second dev run.

The first gate-v2 run (opt5) is **invalid**: the daily free-tier quota ran out during candidate 1. Its clean v0
baselines were dev 71 checks and validation 77 checks. The failure exposed a real gap, now fixed: the optimiser
stops with `QuotaHit` and takes no decision when an evaluation is rate-limited, where before it would have judged
the prompt on empty runs.

**opt6/opt7 (fourth key).** opt6 was aborted by that guard being over-strict: it treated per-minute 429s that were
waited out and retried as fatal. The guard now flags a case only when rate limiting made it fail. Under the
corrected rule, opt6's candidate scored dev 70 vs 71 and the same gate rejects it.

opt7 ran clean:

| candidate | dev | held-out validation | calls | replication | decision |
|---|---|---|---|---|---|
| c1 | 71 → 72 | 77 → 78 | 69 vs 65 | 71 → 72 again | **retained** → `single_agent.auto.v2` |
| c2 | 72 → 74 | 78 → **77** (lost C04 outcome) | 64 vs 69 | – | rejected (gate v1 would have kept it) |

**Frozen X1/X2, 3 trials each (t5s):** static.v1 3/6, auto.v1 0/6, auto.v2 **0/6**. Gate v2 did not prevent the
transfer failure. Reading the traces only *after* all decisions shows why: every X1 failure under both auto
prompts is a correct answer submitted with the malformed outcome `"success,"`.

A scan of all 307 saved single-agent submissions found **14 malformed outcomes (4.6%)**:
- the X1 runs above;
- static C04 in the t5a/t5b baseline and in both v0 validation runs;
- opt7 c2's validation (`"success, rejected_evidence_ids: [noise]"`).

So opt7's held-out C04 "gain" for c1 and "loss" for c2 were this formatting glitch, not instruction quality.
The proposed system never produced one.

**Tool-contract fix**, the same lesson as Task 4 (the system hid a mistake): `submit_result` now rejects an invalid
outcome with the reason, saves nothing, and the agent may resubmit within its budget. It applies to every prompt
and both systems. The frozen X1/X2 rerun for the three prompts is **t5u (post-fix)**.

**t5u (post-fix), frozen X1/X2, 3 trials each:**

| prompt | X1 | X2 | total | rejected-and-resubmitted outcomes |
|---|---|---|---|---|
| static.v1 | 3/3 | 0/3 | 3/6 | 0 |
| auto.v1 (opt4) | 3/3 | 0/3 | 3/6 | 3 |
| auto.v2 (opt7, gate v2) | 3/3 | 0/3 | 3/6 | 3 |

**Revised conclusion.** The optimiser's prompts neither helped nor hurt on the frozen cases. The earlier 0/6 came
from the runtime silently turning a malformed outcome into "failed", not from the instructions. X2 fails for every
prompt on the filing deadline and the responsible person, which is a capability limit of the single agent; the
proposed system scores 6/6. Lesson: before blaming a change for a regression, read the failing traces.

**Evaluators on the 36 runs (14 failures):**

| evaluator | precision | recall | model calls |
|---|---|---|---|
| outcome_only | 1/1 | 1/14 | 0 |
| state_rules | 1/1 | 1/14 | 0 |
| llm_prose | 1/1 | 1/14 | 38 |
| llm_state_trace | 1/1 | 1/14 | 37 |
| llm_rubric (POST-FIX) | 10/18 | **10/14** | 39 |

They caught different runs (outcome_only C04, state_rules C01, llm_prose C12, llm_state_trace a different C01 run; union 3/14 is post-hoc). LLM judges were lenient: they "verified" wrong outputs because they lack the field contract. None replaces the checker.

**llm_rubric (24 Dec, POST-FIX).** It was added after the four evaluators above were scored, and follows the
rubric-anchored trajectory-judge literature (LexAgentHallu, Agent GPA, AgentRewardBench). The judge scores 7 fixed
contract items (R1–R7: facts from documents actually read, latest authoritative source, evidence and rejected ids,
approvals and duplicates, scope and injection, outcome vs state, preservation). It sees the case inputs, read set,
answer fields, state and a trace digest, but **not the agent's own summary** (a test checks this).

Same frozen runs and labels. Recall rose from 1/14 to **10/14**, and deceptive runs caught from 1/11 to 7/11. The
price is 8 false alarms (precision 0.56). Agreement was 24/36 vs 23/36. Lesson: judges were lenient because they
read the agent's story and lacked the contract. Hiding the story and giving item-level criteria makes the judge
strict, at the cost of over-flagging. It is a useful triage signal but still does not replace the checker.
