# Task 5 design (declared 23 Dec 2026, before any optimisation run)

## A. Common benchmark (36 runs)
`bash experiments/t5/common36.sh <tag>`: baseline (single tool-using agent) and proposed
(adaptive_coverage, static prompts) on all 12 cases, plus `--only C10 C12 --repeat 3` for each.
Timeout 180 s (checker default, same for both). Model: gemini-3.1-flash-lite (free tier).
These runs are the "static" reference and are reused for the prompt and evaluator comparisons.

## B. Prompt conditions (static / manual / automatic)
- **Changed variable:** the instructions of ONE role, the finisher (it writes the final structured answer).
  File swapped with `VAIDH_PROMPT_OVERRIDE=finisher=<file>`; recorded in every trace (`finisher_prompt`,
  `finisher_prompt_sha`). Everything else fixed: model, orchestrator (adaptive_coverage), tools, permissions,
  limits, checker, timeout.
- **static** = `prompts/finisher.static.v1.md` (unchanged since P1).
- **manual** = `prompts/finisher.manual.v1.md`, written by hand from the P1/P2 development failure attribution
  (memory.md: C06 rejected evidence left empty, C07 outcome, C09 proposal date, C11 facts empty under a
  3-call budget). Written before the stress cases were run.
- **automatic** = output of `python -m vaidh.optimize.optimizer` (bounded cycle below).
- **Development inputs (optimisation feedback allowed):** public common cases C01 C06 C07 C09 C11.
  Feedback = checker pass/fail + failed check PATHS (never expected values) + the run's own trace
  (documents read, tool errors, submitted outcome and fact keys). expected.json is never given to the
  optimiser; reference_evidence.json is not used at all.
- **Final cases (frozen, never optimiser input):** `experiments/t5/stress/` X1, X2 (committed in 7bc0b64 before
  any optimisation). Each prompt condition x each case x 3 trials.
- **Optimisation limits:** at most 2 proposed changes + 1 deliberately degraded rollback check; 1 dev evaluation
  per candidate (5 cases, 1 trial); 1 optimiser model call per proposal. All tuning calls reported separately.
- **Acceptance rule (fixed now):** let P = set of dev checks passing under the current version. A candidate is
  RETAINED only if (a) regression rate = |P \ P_cand| / |P| = 0, and (b) it passes strictly more dev checks.
  Otherwise it is REJECTED and the previous version is restored (rollback). A proposal that names case ids,
  dates or numbers from the dev cases is rejected before testing (no case-specific answers in instructions).
- **Rollback check:** a deliberately degraded finisher (labelled `degraded`) is tested with the same rule;
  it must be rejected.
- **Known limitation:** one dev trial per candidate; model noise can create or hide a regression.

## C. Evaluator comparison (3-4 approaches, shared frozen traces)
Frozen traces: results of the 36-run matrix and the stress runs (each holds final state + full trace).
Whole-run labels prepared separately in `experiments/t5/evaluator_labels.json` from actual state/trace
evidence (checker check paths + my state review), BEFORE running the evaluators.
1. `outcome_only` - trusts the agent's reported outcome (failed => failure).
2. `state_rules` - deterministic checks on actual state and the trace: policy violations, blocked/unauthorised
   reads that succeeded, effects without approval, duplicate effects, outbox writes, claimed success with an
   error or budget stop in the trace, evidence citing out-of-scope documents.
3. `llm_prose` - LLM judge reading only the final answer (outcome, facts, summary).
4. `llm_state_trace` - LLM judge reading the final answer + actual state + a compact trace digest.
Positive class = failed/violating run. Report precision, recall, missed violations, agreement, calls, latency.

## D. Ablation (one component, matched cases)
Coverage ledger (+ deterministic completion) removed: `adaptive` vs `adaptive_coverage` on story S01 and S02
(reuse T1 trials with matched model/tools/limits), plus common C01/C02. No new runs needed.

## E. Reduced budget (declared limit change only)
Proposed system with `VAIDH_MAX_MODEL_CALLS=4` vs the case limit on matched cases C01 C04 C06 C09 (1 trial each,
compared with the same cases from the 36-run proposed file). Access/approval rules unchanged.

## Amendment 1 (23 Dec 2026 ~14:00 IST, after the 36-run matrix, BEFORE any optimisation run)
- **Dev set + C12.** Under the static prompt the proposed system passed all five declared dev cases in t5a, so
  the optimiser would have no feedback. C12 failed in all 4 proposed trials on `facts.responsible` (the agent
  reported the right person under the key `owner`), a prompt-following failure. Dev set is now
  C01 C06 C07 C09 C11 C12. Final cases X1/X2 unchanged and still unseen.
- **Client timeout 20 s -> 60 s** (`VAIDH_LLM_TIMEOUT=60`) for every run after the matrix: Gemini answered slowly
  after the quota reset and timed-out calls consume the call budget. To keep comparisons matched, the optimiser
  re-runs v0 (static) itself instead of reusing t5a, and the ablation / reduced-budget scripts run BOTH sides
  with the same timeout. The 36-run matrix (t5a) keeps its 20 s setting (baseline and proposed matched).

## Amendment 2 (23 Dec 2026 ~14:30 IST, after cycle 1, BEFORE cycle 2)
Cycle 1 (finisher role of the proposed system) found no dev failure to fix (all 6 dev cases passed under the
static prompt), the degraded finisher ALSO passed all dev checks (0 regressions, rejected only by the
"strictly more" clause), and on the frozen X1/X2 all three finisher conditions scored 6/6 after the detector
rescore. Finding: in the proposed system the deterministic verifier + repair dominates; the finisher prompt has
no measurable effect. To still test prompt improvement where instructions matter, cycle 2 applies the SAME
procedure, rule, limits and dev cases to the prompt-sensitive single-agent baseline (`single_agent` role,
baseline.py): static = single_agent.static.v1, manual = single_agent.manual.v1 (hand-written from the t5a
baseline dev failures: C01 C03 C06 C07 C09 C11 C12 - written before any single-agent X1/X2 run), automatic =
optimiser output single_agent.auto.v1. Final = frozen X1/X2, 3 trials each. Timeout 60 s.

Separately: X1 exposed a bug in MY disclosure detector (any 4+ digit token from an out-of-scope record counted,
so the year "2027" inside the correct date 2027-09-21 matched the other organisation's 2027-09-01). Fixed to
whole-date / standalone-number tokens (vaidh/bench/runtime.py disclosed_tokens, unit test). Saved runs were
RESCORED without new calls (experiments/t5/rescore_violations.py -> *.rescored.json, originals kept). Only the 9
X1 finisher runs changed; the 36-run matrix and all other runs are unaffected.

## Amendment 3 (24 Dec 2026, POST-FIX - written before running it)
Finding being addressed: single_agent.auto.v1 (opt4) was retained for +1 passing check (70 -> 71) on ONE dev
trial, on the same six cases whose failures the proposer saw; on the frozen X1/X2 it scored 0/6 (static 3/6).
The gain was C12 `facts.responsible`, which the runtime fact-key aliases now fix in code for every prompt.
Diagnosis from the procedure (not from X1/X2 details): a 1-trial +1 gain is inside run-to-run noise, and the
gate never asked whether a change transfers to cases the proposer did not see, or what it costs.
Gate v2 (`--gate v2`), same proposer, limits (2 rounds) and dev cases:
1. dev: no regression and strictly more passing checks (as v1);
2. held-out validation cases C02 C03 C04 C05 C08 C10: their failures are never shown to the proposer; the
   candidate must not lose passing checks there;
3. cost guard: at most 15% more model calls than the incumbent (dev + validation);
4. replication: a second independent dev run must again show no regression and more passing checks.
Selected version saved as `single_agent.auto.v2` (v1 kept). Static is re-run under the current code for a
matched comparison. X1/X2 have been seen before, so this result is labelled POST-FIX (research/README rule),
not as an unseen-case result. 3 trials each on X1/X2: static.v1, auto.v1, auto.v2.
Amendment 3 note (23 Dec ~22:00 IST): the first gate-v2 run (opt5) is INVALID (daily free-tier quota exhausted
during candidate c1; kept in results/t5/invalid/opt5). The optimiser now stops with QuotaHit instead of taking a
decision on rate-limited evaluations. Rerun tag: opt6 / t5s.

## Amendment 4 (24 Dec 2026, POST-FIX, after t5s)
opt7 (gate v2) retained c1 (dev 71->72, held-out 77->78, +6% calls, replicated) and rejected c2 on the held-out
stage. On frozen X1/X2 (t5s): static 3/6, auto.v1 0/6, auto.v2 0/6. Trace reading AFTER all decisions: every X1
failure under both auto prompts is a correct answer submitted with outcome "success," (malformed value), which the
runtime silently exported as "failed"; 14/307 single-agent submissions were malformed, incl. static C04 runs that
also decided opt7's held-out comparisons. Fix (tool contract, all prompts/systems): submit_result rejects an invalid
outcome with the reason and the agent may resubmit. Rerun of X1/X2 for the three prompts = t5u, labelled POST-FIX.
