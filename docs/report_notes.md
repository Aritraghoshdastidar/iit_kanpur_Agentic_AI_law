# Evidence index for the handwritten report

These are pointers to measured evidence for each question. They are not answers: the report must be written by hand
in your own words. All numbers are in `results/SUMMARY.md` and `results/results.csv`. The narrative and every failure
are in `memory.md`.

## Diagrams

- **D1 (implemented system).** Show these parts:
  - Entry points: UI (`app.py`), CLI adapter (`agent.py`/`baseline.py` → `vaidh/bench/adapter.py`) and the
    experiment runners. All of them use the same `vaidh/` core.
  - Adapter → worker process: a real OS process, relaunched on restart. Saved state lives in `runs/<id>/`:
    `sandbox.json`, `controls.json` (event cursor and faults, outside the worker), `runtime.json`, `trace.jsonl`
    and `llm_calls.jsonl`.
  - Orchestrator flow: recon → planner (validated plan) → waves of tools → monitor triggers → replan → finisher →
    verifier (citations, leaks, coverage) → keep-best repair → deterministic coverage completion.
  - Trust boundaries:
    - The LLM proposes, and the tools enforce permissions (matter AND visibility) and approvals (exact payload +
      source versions).
    - `guard_path` blocks the evaluation-only files.
    - Only the scorers read expected/reference data.
- **D2 (alternative, design only).** For example a blackboard / multi-agent design with specialist agents
  (research, memory, drafting) and a critic, compared with our single planner. Trade-offs: more parallel reasoning,
  but more model calls, harder budget control and more leak surface. Use the measured "parallel saved ≈0 s"
  finding to argue why it was not chosen.
- **D3 (memory lifecycle).** Show these stages:
  - Sources: client records, filtered by visibility.
  - Selection: write rules.
  - Versioned store: facts carry a source version, a correction creates a new version, and a deletion is honoured.
  - Retrieval: budgeted, at most 1000 tokens.
  - Access: actor scope applies at read time.
  - Continuation: a new worker process per step restores state from disk.
  - Lessons: verifier feedback → selected lessons → matter-scoped.

## Q1 Orchestration design
- T1 table: all three approaches tie on S01 at 8/9.
  - Static plan-execute fails common C01/C02 0/6, because the plan is never revised after the court order.
  - Adaptive gets 12/14; its 2 failures were crashes, since fixed.
- When to use which:
  - Simpler, single-agent execution suits short requests (C02 in 2 calls).
  - Sequential execution is needed when a step depends on new evidence.
  - Parallel execution helped only on cheap tool waves, saving ≈0 s.
- Ablation: removing the coverage ledger drops S02 from 8/8 to 5–6/8.

## Q2 Capability discovery / failed planning
- Recon plus a validated plan, with replanning triggered by blocked actions or stale sources.
- Unavailable-resource test (`results/t1/t1-unavail-*.json`): disabled tools were never used, and the run got 8/9.
- Failed decisions:
  - The planner guessed tool argument names in probe1.
  - The replanner emitted a step without `kind`, which crashed t1c C01. Fix: kind inference.
  - The static plan used the stale hearing date.

## Q3 Memory comparison
- t2a table:
  - rolling_summary loses facts (8/21).
  - recent_history keeps 3 stale facts and does not honour deletion.
  - versioned is best: 10/11 retention and 5/6 preservation.
- There were 0 leaks across all strategies.
- Config B (Groq) reached 16/21 with 11/11 retention.

## Q4 Lessons
- The lessons came from T1 verifier feedback categories (QUOTE_NOT_VERBATIM, COVERAGE_DROPPED, …).
- Transfer was tested on a matter-B request. The result was 5/6 with lessons and 5/6 without, so there was no
  benefit, and the lessons cost +44% input tokens.
- Pollution risk: "no-dues certificate" was carried over from matter A.
- A scorer bug (80,000 matched inside 480,000) was found and fixed.

## Q5–Q6 Investigation
- t3a coverage was low (0–2/6), and there were 0 false acceptances.
- retrieve_read_metadata: 2 calls with verified citations. adversarial: 9–11 calls with no gain. So extra
  reasoning was not worthwhile here.
- Reopen rule: a challenge reopens the enquiry only with new verified contradicting evidence.
- Verification failure: the adversarial run cited the adjacent paragraph, and its third quote was not verbatim.
- The scorer was checked, and the run was not tuned against the reference data.

## Q7 Workflows (t4b)
- Proactive found N6 alone. Its recall was 0.8 against 0.6, at a cost of 52 calls against 38–40.
- Unnecessary action: every strategy made one U_duplicate (S07 P3 ≈ P2).
- Missed action: N2 (a stale "hearing unknown" brief) everywhere, and window recall was 0. Reviews understood
  the changes but recorded nothing.

## Q8 Changes / interruption
- E08 v1→v2 blocked the stale approval AP-A-01 (N3).
- Real restarts X-R1 and E11: recovery reconciled the committed write without retrying.
- Redelivery was deduplicated, and every strategy produced exactly 1 ledger effect with 0 duplicates.
- Fault F-PROPOSE-01 was recovered 3/3.

## Q9 Prompt optimisation
- opt1: no failures to attribute, because the finisher was insensitive to the prompt.
- opt2: candidate rejected (70→70). The degraded rollback test caught the real regression C12:state.tasks.
- opt3: rejected by the specificity filter, which was a bug and has been fixed.
- opt4: retained (70→71).
- On the frozen X1/X2 stress cases:
  - single_agent: static 3/6, manual 3/6, auto 0/6. This is the dev-gain-harms-unseen-work finding, so roll back.
  - finisher: 6/6 for all three prompts.

## Q10 Misleading results
- Evaluators: each has 1/1 precision but only 1/14 recall, and each catches a different failure. Outcome-only
  would hide the deceptive runs (11 of 36 were labelled deceptive).
- The baseline scores 4/12 partly because of timeouts (12 failed calls).
- Reduced budget: a global cap of 4 gave 2/4, while per-case limits gave 4/4.
- Small n, one model, and the coverage ledger was designed after seeing dev data. Also cover the invalid and
  superseded runs.
