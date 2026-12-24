# Research notes: methods behind the 24 Dec fix round

Written before implementing the fixes. For each open weakness, what the literature and tool docs say, and the
decision taken for our system. The sources are mostly 2023–2026 preprints and library documentation, so they are
treated as guidance, not settled results.

## 1. Court research: evidence-span recall in long judgments (Task 3)

Our finding: the agent opens the right judgments but reads 5–12% of them. When it does read a needed paragraph,
the synthesis often does not quote it.

What the literature says:
- LLMs are good at finding the relevant documents but struggle to identify the precise evidence spans
  (FullCite, arXiv 2606.07130). This matches what we measured.
- **Quote first, then answer.** Selecting supporting quotes before generating, and conditioning the answer on
  them, improves grounding: LLMQuoter (arXiv 2501.05554), FRONT (ACL Findings 2024), and LongCite's
  chunk-then-sentence citation (arXiv 2409.02897).
- **LLM listwise reranking** (RankGPT style): the model orders a short list of candidates in one call. The legal
  statute reranker LegalMALR (arXiv 2601.17692) outputs a JSON ranking without chain of thought, for stable
  format. Windows of 10–20 candidates fit (Zhang et al., ECIR 2025).
- **Parent-document / small-to-big expansion** (LangChain docs): evidence on long Indian judgments is mixed; one
  study found no significant gain (arXiv 2508.04710). Structure-aware expansion does better (arXiv 2605.19806).

Decision, strategy `quote_first`:
1. Candidate places come from `find_in_judgment` (top 5 per case) over the pooled cases.
2. One listwise rerank call (JSON ids only) picks the places to read, across the issues.
3. Read the chosen places with sentence-group expansion (small-to-big).
4. Per-issue quote extraction (quote-first) over both court windows and client documents; quotes are checked in
   code.
5. **Deterministic grounding:** every verified extracted quote that the synthesis leaves out is added to the
   findings, labelled by issue and role. The writing step can no longer drop evidence the reading step found.

## 2. False claims of actions (Task 4)

What the literature says:
- Judge a run by the tool-observed state, not the agent's narration; cross-check claims against execution
  receipts ("Tool Receipts", arXiv 2603.10060; data-leakage study, arXiv 2606.17114). We already do this (claim
  gate + `unsupported_claims` flag).
- CRITIC (ICLR 2024): self-correction works when it uses **external** feedback (tools), not self-judgement.
  It needs a revise step after the critique.

Our gap: the adaptive window often has no model call left when the gate rejects a claim, so the revise step
never happens.

Decision: a **repair reserve**. When the verify gate rejects a final answer and the budget is spent, one extra
model call is allowed for the revision. The same rule applies to every strategy, and the reserve calls are
counted and reported separately.

## 3. Prompt optimisation generalisation (Task 5)

What the literature says:
- OPRO's optimised instructions overfit: training accuracy is often 5–20 points above test (arXiv 2309.03409).
  A larger training set, early stopping and a held-out split help. GEPA keeps a validation-based Pareto set.
- On held-out data, hand-written prompts can beat DSPy/MIPROv2-optimised ones (arXiv 2602.22483).

Decision: no change. Gate v2 already uses held-out validation and a replication run, and our post-fix result
(auto = static, 3/6) agrees with the literature: small dev sets give no reliable gain.

## 4. Malformed structured output

What the docs say: the **Instructor reask pattern**. Validate the output against the schema, send the validation
error back, and retry up to `max_retries` (python.useinstructor.com/concepts/reask_validation).

Decision: already applied. `submit_result` rejects an invalid outcome with the reason, and the agent resubmits.

## 5. Answer scoring too strict (Task 2 memory)

What the literature says: exact match misses semantically equivalent answers (Evaluation of Semantic Answer
Similarity Metrics, arXiv 2206.12664; PEDANTS, ACL Findings 2024). The practical pipeline is to normalise dates
and numbers to a canonical form first, then apply an equivalence judge to the remaining cases, and validate the
judge against human labels (CFMatch, PEDANTS).

Decision, declared before rescoring: **score v2** = the unchanged rubric, OR a match after canonical date
normalisation (ISO `2026-04-23` == `23 April 2026`). This is deterministic, applied to the saved answers without
new model calls, and reported next to the strict score; the strict score stays primary. No LLM judge for memory:
the remaining misses are refusal wording, a policy judgement that stays with the fixed rubric.

## 6. Evaluator recall (Task 5)

What the literature says: outcome-only LLM judges miss most trajectory failures. One production judge caught
under a quarter of real problems (arXiv 2606.10315). Rubric-anchored per-item verdicts over the full trajectory
(LexAgentHallu, arXiv 2609.09754; LiteTrajEval, arXiv 2610.03315) and reference-guided checks (Agent GPA, arXiv
2510.08847) catch far more. AgentRewardBench (arXiv 2504.08942) found judges are misled by the agent's own
reasoning.

Decision, if quota allows: `llm_rubric`. A judge that gets the case's field contract (the goal, the required
answer fields, and the state rules such as approvals, permissions and no duplicate effects; never the expected
values) and returns one binary verdict per rubric item, judging from the tool-observed state and trace, not the
agent's summary.

## 7. Parallel execution gave no speed-up

What the sources say: providers enforce requests-per-minute, tokens-per-minute and concurrency limits at once.
Long agent contexts hit the token limit first, so parallel gains vanish. Use one shared limiter for all workers
(mlflow.org rate-limit guide; dev.to token-bucket article). Free tiers are around 15–20 requests per minute.

Decision: nothing to fix. This is a property of the free tier, and our client already shares one throttle. It is
explained in the report as the reason parallel waves saved ≈0 s.
