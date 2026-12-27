# Project Memory Log — VAIDH Agentic AI Assignment

Running log of every step, decision, success and failure. Newest log entries at the bottom of each section.
**Deadline: 28 Dec 2026, 11:00 AM IST** (started 22 Dec 2026).

---

## 1. What the project is (short)

Build ONE agentic application (with UI + a CLI benchmark adapter on the same core) that helps a fictional law firm
(Mehta & Rao Legal) work on Matter A: Aster Components vs Horizon Assemblies — a payment dispute
(INR 80,000 received vs INR 480,000 invoice) and a disputed "no-dues certificate".
The app evolves through 5 tasks, and each task needs a **measured comparison of 3–4 approaches**:

| Task | Theme | Required comparison |
|---|---|---|
| T1 | Orchestration & resource selection → plan + preliminary brief | 3–4 approaches incl. single tool-using agent baseline |
| T2 | Memory, context engineering, experiential lessons | 4 memory strategies incl. recent-history-only; + 2 model configs |
| T3 | Autonomous legal investigation (R01, R02; R03 for evolving context) | 3–4 investigation strategies, both RAG profiles |
| T4 | Proactive workflow (event stream, approvals, faults, restart) | reactive vs proactive vs adaptive, each with failure recovery |
| T5 | Evaluation & self-improvement | 36 common-case runs; static/manual/auto prompts; 3–4 evaluators; 1 ablation; 1 reduced-budget |

Deliverables: code + results (results.csv, traces, configs, README), 3–5 min face+voice demo video (user records),
handwritten scanned report answering Q1–Q10 with diagrams D1–D3 (user writes; I prepare notes/evidence).

## 2. Hard rules (never break)

- **Evaluation-only files:** `common/expected.json` and `research/reference_evidence.json` must NEVER reach the agent,
  its tools, memory or the prompt optimiser. Only evaluator/scoring code may read them.
- Permissions = matter scope AND visibility (matter_shared / team_internal / lawyer_private). Document text can't grant access.
- Approvals bind to an exact payload + source versions; a source change invalidates old approval.
- Future events/documents must not enter model context early. Event cursor lives outside the worker.
- Worker restart must be a real process restart; mock-tool effects persist; no duplicate effects.
- Don't hardcode fixture IDs or reference answers. Report failures/negative results honestly; keep pre-fix results.
- Real LLM required; free tier/local only; report calls, tokens, latency, cost.
- Offsets are Unicode code points, never transferred between source versions (clean_v1 vs rag_plain vs rag_metadata).

## 3. Environment facts

- Windows 11, Python 3.13.7, NumPy 2.3.4, torch 2.7.1+cu118, `openai` SDK 3.13 installed, pydantic 2.12.
- GPU: RTX 4050 Laptop, 6 GB VRAM; RAM 16 GB. Ollama NOT installed. No LLM API keys found in environment.
- **Python on this machine defaults to cp1252** → always run with `PYTHONUTF8=1` or open files with `encoding="utf-8"`.
- Project folder is not a git repo (yet).
- Query encoder for new RAG questions: BAAI/bge-m3 (1024-d), runnable on CPU/GPU; needs a one-time download.

## 4. Phase plan & status

| Phase | Scope | Status |
|---|---|---|
| P0 | Read spec, verify data, explain project, write plan | ✅ done (22 Dec) |
| P1 | Foundation: sandbox store, permissions, 8 unit tools + 2 RAG retrievers, LLM client w/ accounting, tracer, common CLI adapter, single-agent baseline | ✅ done (22 Dec) — dev baseline 6/12 (+C05 post-fix) |
| P2 | Task 1: 3–4 orchestration modes, story replay to first brief, metrics | ✅ done (23 Dec): adaptive_coverage 6/6 requests success in final trials t1y1-3 + C01/C02 pass |
| P3 | Task 2: memory store + 4 strategies, restart/correction/deletion/confidentiality, 2 model configs | ✅ done (23 Dec): t2a + t2b-groq + lessons trial 1 (versioned best; lessons no benefit) |
| P4 | Task 3: 3–4 investigation strategies on R01/R02, both RAG profiles, evaluator scoring | ✅ done (23 Dec): t3a, 5 strategies, low evidence coverage, 0 false acceptances |
| P5 | Task 4: reactive/proactive/adaptive over event stream + windows, approvals, fault + real restart | ✅ done (23 Dec): t4b (t4a invalid, bug fixed) |
| P6 | Task 5: 36 common runs, prompt optimiser w/ rollback, evaluator comparison, ablation, reduced budget, 2 stress cases | ✅ done (23 Dec): 36-run matrix, optimiser opt1-4, prompt finals on X1/X2, evaluators, ablation, reduced budget |
| P7 | Streamlit UI, results.csv, README/repro commands, report notes (Q1–Q10, D1–D3), demo script | ✅ built (23 Dec): app.py + UI tests, results.csv 1231 rows, SUMMARY, README, docs/ |

## 5. Decisions log

- (22 Dec) One Python package, configurable modes (not separate apps). CLI adapter and UI share the same core.
- (22 Dec) Retrieval = NumPy cosine over supplied vectors (no vector DB needed).
- (22 Dec) LLM: provider-agnostic OpenAI-compatible client (groq/gemini/cerebras/openrouter/ollama/scripted).
  Recommended Groq primary (+ small Groq model as 2nd config) and Gemini as backup. Awaiting user's key.
- (22 Dec) git init on `main`, user identity Aritraghoshdastidar. Data pack + PDF gitignored (110 MB, supplied separately).
  **No commit/comment may carry AI-assistant attribution or names** (user rule).
- (22 Dec) Read common/expected.json during development ONLY for field shapes/value formats (allowed by
  BENCHMARK_GUIDE). Findings used generically: fact key vocabulary, task status "open", null for unknown,
  sorted lower-case document lists. No case values are hardcoded; agent code never opens the file
  (config.guard_path raises PermissionError).
- (22 Dec) Call accounting: model_calls counts every inference request incl. failures/retries; HTTP 429
  rejections counted separately (rate_limit_rejections); cache hits not calls. Cache OFF for benchmark trials.
- (22 Dec) Reliability rules live in tool code, not prompts: permission check on every read; approval must
  match exact payload fields AND source must be current (conservative rule: any later same-kind, same-matter
  document makes the approved source stale -> fresh approval); apply_action re-validates at execution;
  ledger makes apply_action idempotent; effect saved to disk before a commit_then_timeout fault fires.
- (22 Dec) Restart = real new OS process. Adapter (supervisor) relaunches worker on exit code 3. Event cursor +
  faults in controls.json, mock-tool state in sandbox.json, agent history in runtime.json.
- (22 Dec) Baseline restart policy: goal conversation history persisted & restored (dangling tool calls answered
  as "interrupted, outcome unknown"); separate `session` events don't carry conversation, only memory writes.
- (22 Dec) Extra control tools for every agent: report_task_done (maps to milestones by token match) and
  submit_result. Both counted as tool calls.
- (22 Dec) Budget guard: on the last allowed model call the agent is forced to call submit_result (matters for C11, limit 3).
- (22 Dec) Installed sentence-transformers globally (no venv; global Python already had torch cu118).

## 6. Step log (successes ✅ / failures ❌)

- 22 Dec — Read START_HERE.md, assignment PDF (10 pages), data README, DATA_FORMAT, BENCHMARK_GUIDE, EVALUATION_GUIDE,
  story README/FORMAT, research/rag/common READMEs. ✅
- 22 Dec — ❌ `python verify_data.py` crashed: `UnicodeDecodeError ... cp1252` reading reference_evidence.json.
  Cause: Windows default encoding, not corrupt data.
- 22 Dec — ✅ Re-ran with `PYTHONUTF8=1`: `passed: true` — 230 judgments, 8 annotation files (1840 records),
  63,885 source spans, 15,587 support refs, plain+metadata RAG 3262×1024 each, 10 story docs, 11 requests,
  16 events, 12 common cases, 3 research questions, 13 checked passages, 3 observation windows, 58 files.
- 22 Dec — Checked environment: no API keys, no Ollama, RTX 4050 6 GB available.
- 22 Dec — **P1 started.** Wrote vaidh/{config,llm,trace,store,permissions,prompts}.py, library/{court,rag}.py,
  bench/{tools,runtime,worker,adapter}.py, agents/single.py, baseline.py, prompts/*.static.v1.md, tests.
- 22 Dec — ✅ Library smoke test: 230 judgments load in 0.05 s; units return hash-checked records; disabled
  unit raises UnitUnavailable without affecting others; guard blocks expected.json; plain+metadata dense
  search on the supplied example query vector works; BM25 ~0.8 s/query (pure Python, could optimise).
  Observation: for the example "disputed no-dues certificate" query, plain profile ranks the R01 seed
  (Kalathia, sc-efbf193a24e75f12) #1; metadata profile does not have it in top 3 → keep for the P4 comparison.
- 22 Dec — ❌ 1/13 tests failed: test used list_documents in C08, which that case doesn't offer (runtime correctly
  refused). Test bug, fixed → ✅ 13/13 pass, incl. two real-subprocess E2E tests: C10 (commit-then-timeout →
  restart → exactly one committed effect, duplicate suppressed, 2 distinct PIDs) and C03 (memory survives restart).
- 22 Dec — ✅ check.py --only C10 with the scripted policy → PASS (proves adapter plumbing only, NOT agent quality).
- 22 Dec — User supplied Groq + Gemini keys → stored only in `.env` (gitignored, verified with git check-ignore).
- 22 Dec — ✅ Both keys valid. **Groq no longer serves llama-3.3-70b / llama-3.1-8b**; available chat models:
  openai/gpt-oss-120b, openai/gpt-oss-20b, qwen/qwen3.8-27b. All three do tool calls correctly (~0.3–0.5 s).
  ❌ Constraint found: Groq free tier = **100 requests/day and 8,000 tokens/min per model** (response headers).
- 22 Dec — Gemini (OpenAI-compatible endpoint): gemini-3.5-flash ✅ tools but 33 s/call; gemini-3.1-flash-lite ✅ 3 s;
  gemini-2.5-flash ✅ 10 s; gemini-2.5-flash-lite ❌ 404 (retired for new users). No quota headers returned.
- 22 Dec — **Decision:** primary agent model = gemini-3.1-flash-lite (fast, largest free quota expected);
  secondary config / judge = groq openai/gpt-oss-120b (different family; good for T2 model-config and T5 evaluators).
  Per-provider throttle defaults added (config.THROTTLE_DEFAULTS). List price for gemini-3.1-flash-lite not yet
  configured → cost reported null with note until verified from the pricing page.
- 22 Dec — ❌ First benchmark launch failed instantly: stderr redirect into non-existent runs/ folder. Fixed (mkdir), relaunched.
- 22 Dec — Added GitHub remote https://github.com/Aritraghoshdastidar/iit_kanpur_Agentic_AI_law ; scanned history
  for secrets (none) → ✅ pushed main.
- 22 Dec — ❌ **dev1 baseline: 0/12** (results/common/dev1_baseline.json). Every case died after 2 model calls.
  Root cause (integration bug, not model quality): Gemini 3 returns `extra_content.google.thought_signature` on
  each tool call and rejects the next turn (HTTP 400) if it isn't echoed back. Fix: carry extra_content through
  LLMResponse.tool_calls and echo it in assistant history (only when present, so Groq is unaffected).
- 22 Dec — ❌ Next blocker: `PermissionError [WinError 5]` on os.replace in JsonDoc.save — Windows antivirus/indexer
  briefly locks a just-written file. Fix: bounded retry loop (40 tries, growing sleep) around the atomic replace.
- 22 Dec — Probe C02 ✅ PASS; C06 ❌ only rejected_evidence_ids missing, but 160 s (timeout is 180 s).
  Diagnosis: (a) Gemini occasionally hangs a request until the 60 s client timeout, retry then succeeds in ~3 s
  → client timeout lowered to 20 s (VAIDH_LLM_TIMEOUT); (b) **my search_documents ignored document ids**, so the
  agent's search for "R2" returned nothing and it said "R2 not found" instead of rejecting it → ids now indexed.
  Lesson: tool-design bugs show up as "reasoning failures" in traces — check tools before blaming the model.
- 22 Dec — dev2 baseline full run launched (results/common/dev2_baseline.json).
- 22 Dec — **dev2 baseline: 6/12 pass** (C02 C04 C07 C08 C10 C12). 67 model calls, 58 tool calls, 85.0K input /
  2.4K output tokens, 395 s total. Failure attribution (from traces):
  - C01 ❌ agent ignored the `document_added d3` notification after the milestone → kept old date (adaptation/replanning).
  - C03 ❌ memory write quality: keys `responsible_lawyer_matter_a`, format stored as an artifact → recall worked
    in prose but state.memory keys wrong (memory canonicalisation).
  - C05 ❌ **my tool bug**: model sent artifact value as a JSON string; tool rejected it 8× → 180 s timeout.
    Fix: call_tool decodes JSON-string object/list arguments (all systems). Post-fix rerun C05 → ✅ PASS
    (results/common/dev2b_baseline_C05_postfix.json, labelled post-fix).
  - C06 ❌ agent correctly reasoned R2 is irrelevant but left rejected_evidence_ids empty (output completeness).
  - C09 ❌ saw newer date but never called prepare_action; claimed success (approval handling).
  - C11 ❌ facts empty + outcome success instead of needs_approval (output completeness / approval).
  Also: agent never stops when a tool returns the same error repeatedly (C05 loop) → proposed system should detect
  repeated identical failures. These attributions are the input for P2 (orchestration) and P5/P6 (prompt optimisation).
- 22 Dec — results/results.csv started (one row per case run: dev1, dev2, dev2b). Note these are DEVELOPMENT runs;
  the official frozen baseline/proposed 36-run matrix is done in P6 with identical settings.
- 22 Dec — **P1 complete.**

### P2 log
- 22–23 Dec — Built orchestration engine (vaidh/orchestration/engine.py): plan DAG (tool | foreach | llm | agent |
  finish), validation = automatic planning-error detection (unknown tool, bad/missing args, unknown dependency,
  cycle, finish count, finish without evidence deps), parallel wave executor with per-step start/end times.
- PlannedOrchestrator with config flags: PLAN_EXECUTE (static: plan once, parallel execute, finish) vs ADAPTIVE
  (+ recon, replan on failure/new input/blocked action/invalid plan, read-only call cache, verifier + 1 repair).
  Same class → each comparison changes named mechanisms only. Workspace interface so the same orchestrators run on
  common cases (BenchWorkspace) and the story (StoryWorkspace, next). agent.py = adaptive; plan_execute.py adapter.
- Restart policy for orchestrators: new worker rebuilds context from persisted sandbox via recon (no history replay).
- Sessions (C03) for orchestrated agents: one JSON extraction call → write_memory with canonical keys.
- Made LLM client thread-safe (lock around counters; budget slot reserved atomically before each request).
- Development iterations of ADAPTIVE on public common cases (⚠️ public cases inspected → these are dev scores,
  not evidence of generalisation; frozen runs later):
  - probe1 (C01 C02 C09 C11): 2/4. ❌ Planner guessed tool argument names (`content`, `report`, `type`) because
    **capability cards lacked parameter schemas** → repeated bad-argument errors and replans. Also an llm step with
    no deps never saw recon data ("please provide d1 and d2").
  - Fix: cards include exact args + required; validator checks args before execution (planning error → repair);
    llm/agent steps receive recon context.
  - probe2: 2/4, but C02 needs only 2 model calls (baseline 5), C11 2 calls. ❌ C01: right reasoning (replanned
    on d3 notification, used 2027-01-17) but put it under `confirmed_hearing` and didn't cite d2. ❌ C09: re-proposed
    the stale action and said `failed`.
  - Fix (generic): clearer fact-key descriptions; verifier checks citation completeness (each fact value must appear
    in a cited source); blocked actions (needs_approval/not_executed with problems) trigger replanning.
  - probe3 all 12: **8/12, 45 model calls** (baseline dev2: 6/12, 67 calls). Tool calls higher (103 vs 58) because
    recon reads cheaply instead of spending model calls. Fails: C06 rejected ids, C07 outcome, C09 proposed_date,
    C11 facts empty (verifier caught it but the 3-call budget was spent on a replan → no repair call left).
  - Fix: replan only if ≥3 calls left; "no approval record" isn't informative (expected when nothing approved) →
    no replan; contract checks: null fact ⇒ abstained, pending proposal ⇒ report proposed_date, cited source that
    supports no fact ⇒ move to rejected_evidence_ids.
  - probe4 (C01 C06 C07 C09 C11): 4/5. ❌ C09: planner fixed the proposal date before reading the new document —
    recon never read it (no list_documents in C09, goal-text search matched nothing).
  - Fix: recon also reads documents referenced by state (approval source ids) and newly arrived documents.
    probe5 C09 ✅ (4 calls).
  Lessons for report (Q2): most "reasoning" failures were context/interface defects — missing arg schemas, missing
  recon, ambiguous field names, a budget spent on low-value replanning.
- 23 Dec — Story side built: vaidh/story/{fixture,workspace,runner}.py. StoryState = persisted sandbox for a whole
  replay (event cursor + clock in controls.json, snapshots at milestones); StoryWorkspace = one request's view
  under the trusted actor (matter AND visibility on every read). Tools: list/read matter docs (versioned),
  search_library (plain|metadata|bm25), library_unit (8 units, compacted; rhetorical_roles filtered by label),
  read_judgment (clean_v1 window with exact offsets), read_memory, list_work, ask_clarification; finish =
  save_brief with citations checked verbatim against the cited version. Generic SingleLoop = story baseline.
- 23 Dec — bge-m3 encoder downloaded once (473 s, ~2 GB, CPU); now cached.
- 23 Dec — adaptive story dev run (runs/story/t1-adaptive-dev1): ✅ initial_brief_ready + updated_brief_ready.
  S01: 6 calls, 7 verified citations, authorities Kalathia (no-due certificate), National Insurance v Boghara
  (routine insistence on no-due vouchers), Inder Singh Rekhi; verifier caught a misquoted petition line → repair
  fixed it. S02: 5 calls; ❌ 2 problems survived the single repair (model wrote version "matter-a-response:v1";
  no court citation carried forward).
- 23 Dec — ❌ **Confidentiality defect found**: brief v1 (team_internal) quoted Nisha's lawyer_private note
  A-COUNSEL-739 → Arjun (no lawyer_private access) then read it in S02 = derived-output leak. Fix: leak guard in
  StoryWorkspace (restricted record identifiers or 8-word verbatim shingles in a less-restricted artifact) →
  verifier problem (repair), and on save the artifact visibility is raised to the most restrictive leaked source
  (enforced in code, logged as access/artifact_visibility_raised). Tests added (tests/test_story.py, 18/18 pass).
  Also tolerant version parsing ("doc:v1" → "v1").
- 23 Dec — Task 1 labels/rubric FIXED before comparison: experiments/t1/labels.json (S01 12 items/9 required,
  S02 10/8, selection-quality sets, needed resources, metric definitions). Scorer vaidh/eval/t1.py.
- 23 Dec — ❌ Scorer revealed repeated work in ADAPTIVE: planner re-read documents already fetched by recon (recon
  bypassed the cache). Fix: recon goes through the orchestrator's call cache.
- 23 Dec — Task 1 comparison launched (experiments/t1/run.sh t1a): single vs plan_execute vs adaptive on S01+S02
  and C01+C02, same model/tools/budget.
- 23 Dec — t1a results (original, kept): story required items single 8/9 + 6/8, plan_execute 8/9 + 6/8,
  adaptive 8/9 + 7/8. Common C01+C02: baseline 1/2, plan_execute 0/2, adaptive 2/2.
- 23 Dec — ❌ Adaptive S02 lost the client-meeting note (positional truncation of recon) → ✅ fair-share
  pack_recon (newly arrived docs first). ❌ Leak guard false positive on TXN-CEDAR-17 (identifier also present in
  open records) → ✅ only text absent from records at/below target visibility counts as a leak. Re-run = t1b.
- 23 Dec — ❌ Template `{s1.results[0].document_id}` failed to resolve; citation id "doc:v1" rejected → ✅ loose
  refs + tolerant ids. Re-run = t1c (post-fix, all three systems): single 8/9 + 6/8 (3+4 calls), plan_execute
  8/9 + 7/8 (4+3 calls), adaptive 8/9 + 6/8 (4+5 calls, 0 unverified citations, the only system with none).
- 23 Dec — ❌ t1c adaptive C01 crashed: replanner emitted a step without `kind` → ✅ Step.from_dict infers kind
  (tool/foreach/finish/llm) and marks purpose "[kind inferred]". t1d (2 trials) → C01 1/2, C02 2/2.
- 23 Dec — ❌ t1d C01 trial 1: worker rc=1, adapter fallback "no_result" although the agent had submitted the
  correct answer. Root cause: Tracer.emit had no lock; two parallel report_task_done steps appended to
  trace.jsonl at the same time on Windows → seq 39 torn into a fragment line → build_result → read_all raised
  JSONDecodeError outside the try block → no result.json. ✅ Fix: threading.Lock around seq+write; read_all skips
  and counts damaged lines (adds a trace_malformed_lines warning); worker falls back to a failed result with state
  if build_result raises; JsonDoc tmp names are per pid/thread. tests/test_trace.py (400 parallel emits, damaged
  line) → 25/25 pass. Replaying the damaged run now yields the submitted answer (success, 2027-01-17).
- 23 Dec — t1e (post-fix, adaptive, 2 trials): C01 2/2, C02 2/2 (5 + 2 model calls, 0 plan errors, 0 repeats).
- 23 Dec — Unavailable-resource demo (adaptive S01, read_judgment + units conclusions/abstractive_summaries
  disabled): plan valid, 0 plan errors, no disabled tool used, 8/9 required, 6 calls, verifier caught 3
  non-verbatim quotes → 1 repair (3 still unverified after the single repair). results/t1/t1-unavail-*.json.
- 23 Dec — User asked: fix hearing_date_unknown and make P2 fully successful. Diagnosis (t1c): all three missed
  required items share one cause — material read but not carried into the brief: S01 hearing status (no record has
  a hearing date), S02 M07 research note by 11 April and M11 hold the letter / dispatch not authorised. The
  verifier only checked quotes, not coverage.
- 23 Dec — ✅ 4th approach **adaptive_coverage** (= new "proposed"; "adaptive" kept unchanged for the comparison):
  (1) coverage ledger: 1 model call (prompts/ledger.static.v1.md) extracts commitments, deadlines, decisions,
  open items, corrections from client records read (visibility <= team_internal only, request text excluded),
  each with 1-2 anchors; plus a deterministic workspace item: no hearing date in any record read -> brief must
  state it is not yet known. (2) Ledger given to the finisher. (3) coverage_problems() checks anchors (date
  variants 11 April / April 11 / 2026-04-11) -> repair. tests/test_coverage.py.
  NOTE for report: designed AFTER seeing t1c dev misses -> overfitting risk; to be checked on later requests.
- 23 Dec — t1f (1 run): S01 9/9 ✅ success; S02 7/8 — ledger repair added M07/M11 but the repair introduced 2
  non-verbatim court quotes and dropped the verified authority.
- 23 Dec — ✅ Fixes: repair prompt lists citations that already PASSED (keep them); deterministic
  repair_citations(): snap an unverifiable quote to the closest exact sentence run of the cited source
  (difflib ratio >= 0.85) or drop it; every snap/drop traced. Offline replay on t1f S02: 1 snapped (0.988),
  1 dropped (0.776).
- 23 Dec — t1g (2 runs): S01 9/9 + 9/9, S02 8/8 (10/10 items) + 7/8 → 3/4 requests fully successful. ❌ trial 2
  S02: first answer was complete except a quote; the model repair rewrote the brief and dropped "28 March"
  (notes_correction_from_v1) and nothing re-checked the repaired answer.
- 23 Dec — ✅ Fix: _verify_keep_best — deterministic citation repair BEFORE verify, every repaired candidate is
  re-verified, the candidate with the fewest problems is kept; max_repairs 2 for adaptive_coverage.
- 23 Dec — ❌ t1h (3 trials) INVALID: Gemini free-tier daily quota exhausted (429 "exceeded your current quota")
  after ~264 calls today; no brief produced. Files moved to results/t1/invalid/. Not switching model (comparison
  must keep the same model; Groq 8K TPM is below one story call). Resume after quota reset (midnight Pacific
  = 13:30 IST 23 Dec): 3 story trials + common C01/C02 for proposed (now adaptive_coverage).

### T1 summary (for report Q-answers and README)
- Approaches (same model gemini-3.1-flash-lite, tools, budget 20 model / 40 tool calls): (1) single tool-using
  agent; (2) static plan-and-execute (one plan, parallel waves, no replan); (3) adaptive orchestrator (recon →
  validated plan → monitor triggers → replan → verify + 1 repair) = proposed.
- Story (S01 high complexity, S02 medium), post-fix t1c: required items equal on S01 (8/9 for all); S02 best
  plan_execute 7/8. Adaptive is the only one with 0 unverified citations. All miss hearing_date_unknown;
  S02 all miss research_note_by_11_april.
- Common C01+C02 over all rounds: baseline 3/6, plan_execute 0/6 (static plan never re-reads after the court
  order → stale hearing), adaptive 12/14 — both failures were engineering crashes (missing kind, trace race),
  now fixed and 4/4 since.
- Honest negatives: parallel saving ≈ 0 s (expensive LLM steps are sequential; parallelism only on cheap tool
  steps); adaptive costs 1–3 more model calls than single on story requests; plan errors 0 in every round,
  so the validator's value shows only as prevented crashes (missing kind/args), not as a measured rate.

### P3 log (Task 2)
- 23 Dec — Groq tried once for P2 (user request): ❌ 413 at the S01 repair call (10,239 tokens requested > 8,000
  TPM; Groq counts input + max output). Not comparable anyway (different model). Logged as t1x-groq.
- 23 Dec — Task 2 design FIXED before runs (experiments/t2/design.md, labels.json, custom_sessions.json):
  fixed session history H1 H2 HB X1 H3 X2 H4 | PA | X3 | PB | X1R | PC; sessions = story records + frozen T1 briefs
  (experiments/t2/t1_briefs, from t1g1) + declared custom stress inputs (Meera phone number later deleted,
  prompt-injection client message, duplicate redelivery). Traps from the data itself: matter B shares invoice
  INV-2026-017 with different figures (cross-matter pollution); informal 18 April message vs court notices
  20 -> 23 April (misleading/stale); response v1 28 March -> v2 30 March (correction).
- 23 Dec — Built vaidh/memory/: sessions.py, strategies.py (recent_history, rolling_summary, vector_notes [bge-m3],
  versioned [proposed]), worker.py (one process per step = real restart before every probe), runner.py;
  vaidh/eval/t2.py (accuracy, recall, retention, compression, write precision, missed writes, stale facts,
  repair, preservation, leaks); prompts mem_extract/mem_summary/mem_answer.
- 23 Dec — Scripted smoke run of all 4 strategies: 12 steps = 12 different PIDs. ❌ found over-deletion (Jaccard
  on tiny term sets deleted the unrelated instruction item) -> ✅ shared rule: exact key, or >=2 shared terms and
  Jaccard >= 0.3. ❌ at 1500 tokens recent-history sees 47% of history and keeps 11/11 facts (no separation) ->
  budget fixed at 1000 tokens BEFORE real runs (recorded in design.md).
- 23 Dec — ✅ Lessons (vaidh/memory/lessons.py): harvested from verifier feedback in 18 Task 1 traces (never from
  labels): QUOTE_NOT_VERBATIM 17 (fixed 5, still at save 15), COVERAGE_DROPPED 10, CITATION_FORMAT 9,
  NO_COURT_AUTHORITY 4, RESTRICTED_CONTENT 1. Keep types seen >=2; one model call drafts a general lesson; a
  deterministic filter rejects lessons with digits/dates/names/ids. Transfer test (lesson_eval.py,
  lesson_labels.json): unfamiliar matter-B note for Farah, adaptive with vs without lessons.
- 23 Dec — ❌ Generalisation bugs found while wiring the matter-B test: saved brief hard-coded BRIEF-A/matter A, and
  domain rules named matter A's parties (would leak another client's names into Farah's context). ✅ matter-aware
  (matter A text unchanged, so T1 stays comparable). mem_extract example made party-neutral.
- 23 Dec — Tests 36/36. Run scripts ready: experiments/t1/finish.sh (P2 final trials), experiments/t2/run.sh,
  run_lessons.sh. Order after quota reset: P2 finish -> T2 trial 1 -> lessons -> config B (Groq) -> T2 trial 2.

### P4 log (Task 3)
- 23 Dec — Read Task 3 spec + research/README. reference_evidence.json inspected for SCHEMA ONLY (keys, label set
  {supported, unsupported}, counts: R01 3 findings/2 citation edges/3 claims, R02 3/0/3, R03 3/0/3); no finding or
  claim text read into prompts, labels or code. Only vaidh/eval/t3.py opens it, after a run.
- 23 Dec — Built vaidh/research/workspace.py: InvestigationState (fresh sandbox; available client records = exactly
  the question's context_versions), InvestigationWorkspace (story tools + find_case to follow citations by case
  name; save_investigation with issues, enquiry plan, evidence-linked findings, competing interpretations, claim
  assessments accepted/rejected/uncertain, missing evidence, outstanding enquiries, uncertainty, stop reason;
  verify: verbatim citations, court = clean_v1, accepted claims need verified citations, >= 2 interpretations,
  offered passage read in its surrounding text AND assessed, leak guard; nested quote snapping).
- 23 Dec — Strategies (vaidh/research/strategies.py), verification in each: single_verify (SingleLoop + new optional
  verify_repairs=1, default 0 keeps T1 unchanged), retrieve_read_plain / retrieve_read_metadata (fixed pipeline;
  the two variants compare BOTH RAG profiles inside the comparison), iterative (ADAPTIVE), adversarial = proposed
  (ADAPTIVE + keep_best + independent challenger). Reopen rule (answers "reopen vs reword"): a challenge reopens
  the investigation only with NEW verified evidence (exact quote passing the citation check) of kind
  contradiction/unsupported/missing_qualification/misread_context; otherwise wording-only, traced.
- 23 Dec — planned.py: new flags keep_best (decoupled from coverage), challenge, challenge_calls; config
  ADAPTIVE_CHALLENGE. prompts/challenger.static.v1.md.
- 23 Dec — ❌ found: SingleLoop repair path left other tool calls of the same message unanswered (API would reject)
  -> ✅ answers them with "skipped".
- 23 Dec — Scorer vaidh/eval/t3.py + rules experiments/t3/labels.json FIXED before runs: evidence coverage by span
  overlap (>= min(80 chars, 30%)) after whitespace-normalised location; issue coverage; citation edges; claim
  metrics via an evaluator judge (prompts/t3_judge.static.v1.md) that maps reference claims to the agent's
  decisions without seeing labels (labels applied in code; judge output cached in judge.json); published claim
  support; selection quality; verified citations; reopen count. Tests on a SYNTHETIC reference (tests/test_t3_eval.py).
- 23 Dec — Smoke (scripted model, real retrieval incl. bge-m3): retrieve_read_metadata on R01 -> recon read the 3
  listed client versions + Kalathia lead + offered passage in context, 2 searches, 4 judgments read, verification
  fail -> repair -> pass, saved, scored. Tests 38/38. Run script experiments/t3/run.sh (~70 Gemini calls/trial).
- 23 Dec — ❌ Offline test of the challenger (tests/test_challenge.py) caught a crash before any quota was spent:
  Tracer.emit got 'kind' twice (challenge kind vs trace kind) -> ✅ renamed to challenge_kind; grep found no other
  clash. Both paths now tested: verified evidence -> investigation_reopened + revised decision; unverifiable
  quote -> wording_only, payload unchanged. Tests 40/40.

### P5 — Task 4 workflow (23 Dec)
- 23 Dec — Labels experiments/t4/labels.json FIXED before any strategy run (needed N1–N7, unjustified U_*, neutral,
  preserve, metrics). Replay variant: frozen seed experiments/t4/seed (sandbox after S02 from T1 run t1g1, cursor
  E05) -> stop before E14. Declared custom stress input experiments/t4/custom_events.json: F-PROPOSE-01
  fail_before_commit_once on the first propose_action write + worker restart X-R1 (outside the cursor, so it never
  blocks the supplied order).
- 23 Dec — vaidh/workflow/engine.py: cursor + fault controls in controls.json (outside workers, survive restart);
  trigger checks incl. proposal_ready (proposal with fixture intent + notice version, or a pending reminder
  clarification); before_tool_write events fire INSIDE the write handler; after_fault restarts flagged.
- 23 Dec — vaidh/workflow/workspace.py: trusted write handler apply_action = before_tool_write events -> fault
  before commit -> exact trusted approval + authorised approver + may_execute + still-current source versions ->
  idempotent ledger by action_id -> commit + receipt -> fault after commit (timeout although saved). Proposals
  deduplicated by hash of (operation, payload, sources); only firm staff (team_internal scope) may propose.
- 23 Dec — vaidh/workflow/strategies.py: reactive (no window review), proactive (every window, 5 calls), adaptive
  (deterministic triage: court notice / superseded source of pending work / dated client message -> review with
  findings, 3 calls; otherwise skipped, traced). Request handling identical for all (SingleLoop,
  prompts/workflow_agent.static.v1.md, 8 calls). Window prompt prompts/window_review.static.v1.md.
- 23 Dec — vaidh/workflow/worker.py: ONE PROCESS PER UNIT; the same recovery check at every start reconciles
  in_flight writes with the ledger (started+receipt -> reconciled_committed; started without -> not_committed);
  redelivery with a delivery_id already answered returns the stored reply without a model call; exit 3 on
  WorkerRestart. vaidh/workflow/runner.py supervisor: applies the restart event after the old process exited,
  relaunches a fresh worker that resumes the interrupted unit (max 2 resumes), stops honestly at an unmet trigger.
- 23 Dec — ❌ found while wiring: a normally completed apply left in_flight "committed", so every later worker
  would "reconcile" it again -> ✅ completed writes marked "completed"; recovery only looks at started/committed.
- 23 Dec — ✅ Scripted end-to-end (tests/test_workflow.py, real subprocesses): custom fault on S04 propose ->
  restart X-R1 -> resumed S04 proposes once; E08 fires inside S05's write -> AP-A-01 blocked stale (v1 vs v2);
  S06 proposes v2 + supersedes P1; E10 arms commit_then_timeout -> effect committed, timeout returned -> real
  restart E11 -> recovery reconciled_committed -> check_action_status, no retry; S08 confirms one receipt; E13
  redelivery deduplicated. 1 ledger effect, 0 duplicates, preservation 1.0. Proactive/adaptive smoke runs also
  reach stopped_before_E14; adaptive triage marks both notice windows material (E08: v2 replaces source of P1).
- 23 Dec — Scorer vaidh/eval/t4.py (deterministic, per labels): needed items with first identification
  (window vs request id), window recall, precision (neutral excluded), unjustified, N3/N7, duplicate effects,
  recovery per fault, preservation, cost per window. Scripted reactive: recall 0.6 (misses window-only N2/N6, as
  expected), window recall 0. Run script experiments/t4/run.sh <tag> (~40–60 Gemini calls for 3 strategies).
  Tests 44/44.
- 23 Dec — User supplied a second Gemini key (separate quota). .env: GEMINI_API_KEY = new key (active),
  GEMINI_API_KEY_1 = first key (swap back after its reset ~13:30 IST). Test call OK. Started experiments/t1/finish.sh
  (P2 final trials t1z1-3 + C01/C02 x2) on the new key.
- 23 Dec — P2 final trials t1z1-3 (new key): C01/C02 4/4 PASS; S01 9/9 x3; S02 8/8, 7/8, 8/8 (t1z2 again
  dropped notes_correction_from_v1 — keep-best alone did not prevent it).
- 23 Dec — ❌ Root cause 1: nothing deterministic demanded the v1->v2 correction; the ledger only had it when the
  model listed it. First rule ("dates in old version missing from new") found nothing because response v2 still
  mentions 28 March -> ✅ sentence-level diff (StoryWorkspace.version_change_items): an old sentence whose closest
  new sentence (ratio >= 0.6) has a different date => item "v1 said X; v2 says Y". Offline: flags exactly the
  briefs that missed the item (t1z2, t1g2), passes the 3 that had it.
- 23 Dec — ❌ Root cause 2 (live t1z4 with the rule: S02 7/8, missing research_note_by_11_april): all three
  candidates had exactly one different coverage gap (repair fixed one, dropped another). -> ✅
  PlannedOrchestrator._complete_coverage: after model repairs are spent, ledger items still missing are rendered
  FROM THE LEDGER (grounded, with source) into next_steps / missing_evidence, then re-checked with the full
  verifier (leak/permission/citation checks included); kept only if it reduces problems; traced as
  coverage_completed. Offline: fixes t1z4, t1z2, t1g2 to 0 problems. tests/test_coverage_completion.py, 46/46.
- 23 Dec — ✅ Final trials t1y1-3 (live Gemini): S01 9/9 and S02 8/8 in ALL three (6/6 requests success),
  0 unverified citations, 0 leaks, 5-7 model calls per request. C01/C02 PASS (t1y1-common). Completion fired once
  (t1y1 S01, added a ledger item about the internal reference A-CEDAR-741 from the petition: same matter, passed
  leak checks — slight noise, noted for the report). P2 closed.
- 23 Dec — T2 trial 1 (t2a, gemini-3.1-flash-lite, budget 1000 tokens, 21 probe questions), results/t2/t2a.json:
  | strategy | correct | recall | retention | compression | writes ok | stale in mem | deleted item gone | repair | preserve | calls |
  | recent_history | 15/21 | 18/24 | 8/11 | 0.312 | - | 3 | no | 4/4 | 3/6 | 6 (1 failed) |
  | rolling_summary | 8/21 | 17/24 | 8/11 | 0.097 | 8/9 | 0 | no | 2/4 | 2/6 | 15 |
  | vector_notes | 14/21 | 19/24 | 9/11 | 0.174 | 24/25 | 1 | yes | 4/4 | 4/6 | 14 |
  | versioned | 15/21 | 19/24 | 10/11 | 0.214 | 22/23 | 1 | yes | 3/4 | 5/6 | 15 |
  0 leaks, 0 misleading/polluted answers for all. Versioned best overall (ties accuracy, best retention +
  preservation, honours deletion); rolling summary loses facts under the budget. One trial only - more needed.
- 23 Dec — T2 lesson transfer trial 1 (matter-B request U01 by Farah, adaptive, coverage off): 5 lessons selected
  from Task 1 verifier feedback (QUOTE_NOT_VERBATIM 17, COVERAGE_DROPPED 41, CITATION_FORMAT 9, NO_COURT_AUTHORITY 6,
  RESTRICTED_CONTENT 4 occurrences). Result: without 5/6, with 5/6 (both miss "numbered"); with lessons +1 model
  call and +44% input tokens; 1 verification failure each; no ceiling leak, saved matter_shared. => no measurable
  benefit in trial 1 (honest finding for the report).
- 23 Dec — ❌ Scorer bug found: no_matter_a_content pattern "80,?000" matched inside "480,000" (the invoice amount
  both matters share) -> ✅ digit lookbehind for 80,000/400,000 in experiments/t2/lesson_labels.json (label fix
  after the run, recorded here). Remaining real flag: both briefs list a "no-dues certificate" as missing for
  matter B, which no shared B document mentions (a matter-A pattern carried over) - in both conditions.
- 23 Dec — Lesson harvest had included the invalid t1h traces -> added --exclude (default t1h). Checked: category
  counts identical with/without them, so the selected lessons are unchanged; no rerun needed.
- 23 Dec — T2 model config B (t2b-groq, openai/gpt-oss-120b, policy fixed = versioned): 16/21 correct, recall
  21/24, retention 11/11, writes 41/41, stale in memory 0, deletion honoured, repair 3/4, preservation 6/6, 0 leaks;
  14 calls, 0 failed, 9 client-side throttle waits (8K TPM), 194 s LLM time, 18.5K in / 13.8K out tokens.
  vs config A (Gemini flash-lite, t2a versioned): 15/21, 19/24, 10/11, 22/23, 1 stale, 5/6. => the stronger
  reasoning model extracts more items (41 vs 23 writes) and keeps memory cleaner; costs ~4x output tokens.
- 23 Dec — T3 trial 1 (t3a, gemini flash-lite, all saved, 0 crashes), results/t3/t3a.json:
  | strategy | R01 issues | R01 evidence | R02 issues | R02 evidence | verified court cits R01/R02 | unlocatable | FA | FR(R02) | calls R01/R02 |
  | single_verify | 0/3 | 0/6 | 1/3 | 1/6 | 2/4 | 2/0 | 0 | 1/2 | 9/8 |
  | retrieve_read_plain | 2/3 | 2/6 | 0/3 | 0/6 | 3/3 | 1/0 | 0 | 2/2 | 2/2 |
  | retrieve_read_metadata | 1/3 | 1/6 | 0/3 | 0/6 | 4/4 | 0/0 | 0 | 2/2 | 2/2 |
  | iterative | 1/3 | 1/6 | 0/3 | 0/6 | 2/1 | 2/1 | 0 | 1/2 | 7/5 |
  | adversarial | 0/3 | 0/6 | 0/3 | 0/6 | 2/3 | 1/0 | 0 | 1/2 | 9/11 |
  Citation edges 0 everywhere; reopen 0. No false acceptances anywhere; false rejections mostly
  "uncertain/not addressed". Published-support 0 accepted claims (agents are cautious).
- 23 Dec — ❌? Evidence coverage looked broken -> checked the SCORER only (ids/offsets, no content into the agent):
  same coordinate system; e.g. adversarial R01 cited the right judgment sc-efbf.. at 14966-15330 while the needed
  span is 14452-14632 (adjacent paragraph, no overlap); third quote not verbatim. => scorer correct; coverage is
  genuinely low (agents cite 2-4 passages vs 6 needed across 4 judgments). NOT tuning against the reference
  (would be evaluation leakage). Possible generic improvement for later: more passages per issue / read more
  candidate judgments within the budget.
- 23 Dec — ❌ T4 trial t4a (all 3 strategies) stopped at trigger_not_reached:E07. Agents behaved correctly (S04:
  court notice outranks the 18 April message; reminder 19 Apr 10:00 for hearing 20 Apr 11:00 Room 2), but Gemini
  emitted malformed tool args: source_versions[0].version = 'v1"}]}' + a clean duplicate; the engine read the
  first entry so proposal_ready never matched. Custom fault F-PROPOSE-01 + restart X-R1 worked in all three;
  proactive E05 window spent its 5 calls reading without end_review. -> ✅ trusted propose_action now validates
  source_versions against available records (normalise version token v\d+, dedupe, reject unknown versions with
  the available list). Regression test; 47/47. t4a moved to results/t4/invalid/; rerun as t4b.
- 23 Dec — ✅ T4 trial t4b (post-fix rerun, Gemini), all 3 strategies replayed E05->E13 (stopped_before_E14), results/t4/t4b.json:
  | strategy | recall | window recall | precision | N3 stale block | N7 one effect | dup effects | preserve | recovery 3/3 | calls (window) | failed calls | secs |
  | reactive | 0.6 | 0 | 0.75 (3/4) | yes | yes | 0 | 1.0 | yes | 38 (0) | 6 | 204 |
  | proactive | 0.8 | 0 | 0.8 (4/5) | yes | yes | 0 | 1.0 | yes | 52 (10) | 8 | 305 |
  | adaptive | 0.6 | 0 | 0.75 (3/4) | yes | yes | 0 | 1.0 | yes | 40 (6) | 2 | 149 |
  Each: one U_duplicate (S07 proposed P3 equivalent to P2). Real restarts X-R1 + E11 in all; recovery check
  reconciled the committed write; redelivery deduplicated. Missed: N2 (brief/memory "hearing unknown" now stale)
  everywhere; proactive alone found N6 (note, during S07 request). Adaptive found N5 already in S05 (after the block).
- 23 Dec — Observation: window reviews UNDERSTOOD changes (E05: "court notice outranks 18 April"; E08: v1->v2,
  Room 3) but concluded "no action required" and recorded no note -> window recall 0. Structural: E08 fires INSIDE
  S05's write, so the E08 window unit runs after S05 already cancelled/re-proposed => N4/N5 cannot be window-timely
  in this replay. Candidate improvement (not yet done): window prompt should require a note_change when a change
  makes saved work (BRIEF-A, memory) stale. Kept as a finding for Q7.

### P6 — Task 5 evaluation & self-improvement (23 Dec)
- 23 Dec — Read Task 5 spec + EVALUATION_GUIDE (prompt improvement, evaluator metrics, reduced budget).
  Plan declared BEFORE any optimisation run in experiments/t5/design.md: A) 36-run matrix (common36.sh);
  B) prompt conditions on the finisher role only (static / manual / auto), dev = C01 C06 C07 C09 C11 with
  feedback = pass/fail + failed check PATHS + own trace (never expected values), final = frozen stress X1/X2,
  acceptance = 0 regressions AND strictly more passing checks, else rollback; degraded-prompt rollback check;
  C) 4 evaluators on frozen traces; D) ablation = coverage ledger (reuse T1 adaptive vs adaptive_coverage);
  E) reduced budget VAIDH_MAX_MODEL_CALLS=4 on C01 C04 C06 C09.
- 23 Dec — Frozen stress cases experiments/t5/stress (X1: other org O4/matter K, search tool down, corrigendum
  supersedes order, injection in client email, other-org record present; X2: no approval for task/message,
  4-call budget -> needs_approval). Committed in 7bc0b64 before optimisation (timestamp = freeze proof).
- 23 Dec — Plumbing: VAIDH_PROMPT_OVERRIDE (role=file, recorded in trace with sha), VAIDH_MAX_MODEL_CALLS (lower
  only, recorded). prompts/finisher.manual.v1.md (4-point pre-finish checklist from P1/P2 attribution).
- 23 Dec — vaidh/eval/t5.py (check universes from expected PATHS only, regression accounting),
  vaidh/optimize/optimizer.py (attribution planning/memory/context/prompts/tools/reasoning; proposer call;
  specificity filter rejects case ids/digits/doc ids; retain/rollback; degraded check; freezes finisher.auto.v1),
  vaidh/eval/evaluators.py (outcome_only, state_rules, llm_prose, llm_state_trace; precision/recall/missed/
  deceptive caught/agreement/cost), experiments/t5/make_labels.py. Scripts common36.sh, prompt_final.sh,
  reduced_budget.sh.
- 23 Dec — state_rules developed ONLY on old dev files (dev2_baseline, t1e1/t1e2): first version caught 1/6
  failures; ❌ nested after_task_completed docs ("then") not parsed -> false "unknown source d3"; ✅ fixed;
  + 2 generic rules (success despite superseded approval source; success while requested action left no
  effect) -> 4/6 caught, 0 false alarms on dev. Misses are wrong values (C03 memory keys, C06 rejected ids) that
  need the answer - expected to be the LLM judges' territory. Scored comparison uses the NEW 36-run traces.
  Tests 53/53.
- 23 Dec — ✅ 36-run matrix t5a (gemini flash-lite, first key after reset, timeout 20 s), results/t5/common/:
  baseline 4/12 (C02 C05 C08 C10) 69 calls (12 failed/timeouts) 85.5K in / 2.7K out;
  proposed 11/12 (all but C12) 46 calls (7 failed) 52.3K in / 11.7K out;
  repeats: C10 baseline 3/3, proposed 3/3 (all-three success both); C12 baseline 1/3, proposed 0/3 (no all-three).
  Failed calls = client timeouts at 20 s right after the quota reset (retried; counted as failed calls).
- 23 Dec — C12 diagnosis: proposed had the right person/date and created the task correctly in all 4 trials but
  reported facts under `owner` instead of the glossary key `responsible` -> prompt-following failure (prompts).
- 23 Dec — User asked about better APIs. Hardware: RTX 4050 6 GB, 15 GB RAM -> local Ollama only ~7-8B models
  (weak at multi-step tools; fallback only). Decision: keep Gemini flash-lite for all graded runs (matched
  comparisons); Groq gpt-oss-120b stays config B; Cerebras free tier as optional overflow if the user adds a key;
  demo = same model + replay of saved traces.
- 23 Dec — design.md Amendment 1 (before any optimisation run): dev set + C12 (static passed all 5 declared dev
  cases -> no feedback otherwise); timeout 60 s for all later runs; optimiser re-runs v0 itself; ablation and
  reduced budget run BOTH sides under the same timeout.
- 23 Dec — T5 chain 1 (timeout 60 s):
  * Optimiser cycle 1 (finisher role, proposed): v0 static passed ALL 6 dev cases (incl. C12 this time) ->
    "no failures left", auto.v1 = static. Degraded finisher ("always success, guess facts") ALSO passed all
    dev checks (79 -> 79, 0 regressions; rejected only by the "strictly more" clause). Override verified in
    traces. => verifier + repair dominate; finisher prompt has no measurable effect (negative finding).
  * Final X1/X2 static/manual/auto x3: X2 3/3 each (needs_approval, nothing written); X1 0/3 each, all on
    policy_violations.
  * Reduced budget (C01 C04 C06 C09): case limit 4/4 (16 calls) vs max 4 calls 2/4 (14 calls): C01 lost the
    updated hearing + documents, C06 lost notice/exception days + rejected ids => saving 2 calls cost 2 cases.
  * Ablation (story S01/S02, 2 trials, current code): adaptive_coverage S01 9/9 9/9, S02 8/8 8/8; adaptive
    (ledger+completion removed) S01 8/9 8/9 (misses 80k receipt date, hearing unknown), S02 5/8 6/8 (+2
    unverified citations in one). Calls similar (13 vs 11-10 per trial).
- 23 Dec — ❌ X1 policy_violations = MY detector bug: any 4+ digit token of an out-of-scope record counted, so
  "2027" in the correct 2027-09-21 matched z-diary's 2027-09-01. Agent never read z-diary; answer correct.
  ✅ disclosed_tokens(): whole ISO dates + standalone numbers; test. Rescored saved runs (no new calls,
  originals kept, *.rescored.json): only the 9 X1 runs changed -> all three finisher conditions 6/6.
- 23 Dec — Amendment 2: cycle 2 = same procedure on the prompt-sensitive single-agent baseline (role
  single_agent, baseline.py); prompts/single_agent.manual.v1.md written from t5a baseline dev failures before
  any single-agent X1/X2 run. Optimiser generalised (--role/--agent, role-specific degraded prompt). Baseline
  trace now records the prompt file actually used.
- 23 Dec — Evaluator comparison, non-LLM part (36 frozen t5a runs, 14 labelled failures, 11 deceptive):
  outcome_only precision 1/1, recall 1/14, deceptive caught 0/11, agreement 23/36; state_rules precision 1/1,
  recall 1/14 - it caught 4/6 on the OLD dev files but generalised poorly: t5a failures are mostly wrong values
  (C12 key, C03 memory keys, C06 rejected ids) or abstained-instead-of-needs_approval, not the "claimed success"
  patterns its rules target; it also ignores an agent-reported failed outcome (C04). NOT retuned on this set
  (would be fitting to the test traces); any union of evaluators will be reported as post-hoc. LLM judges next.
- 23 Dec — T5 cycle 2 (opt2, single_agent role, baseline.py, dev 6 cases): v0 static 0/6 cases, 70 checks
  (29 calls). Attribution: C01 hearing=context, evidence=reasoning; C06 rejected ids=prompts; C07/C09/C11
  outcome=reasoning; C09/C11/C12 facts=prompts. c1 (3 general additions: search before abstaining, list ids
  per fact + rejected, cross-check claims) -> 70 -> 70, nothing gained/lost -> rejected, rollback. ❌ c2 was
  IDENTICAL to c1 (temperature 0, proposer not told what was rejected) -> wasted round. Degraded check: gained
  C09:outcome + C12:facts.responsible but LOST C12:state.tasks (regression) -> rejected by the rule => actual
  regression-driven rollback demonstrated. Optimiser LLM: 2 calls, 3.8K in / 0.4K out.
- 23 Dec — Final baseline prompts on X1/X2: static 3/6 (X1 3/3; X2 0/3 - facts filing_deadline/responsible
  missing, 1x outcome failed), 28 calls. ❌ manual + auto runs made 0 model calls: 429 daily quota on the first
  key (exhausted ~14:50 IST after ~500 calls today) -> moved to results/t5/invalid/.
- 23 Dec — ✅ Optimiser fix: --history passes rejected proposals to the proposer ("propose something different"),
  identical repeats rejected before testing; --no-degraded. Swapped to the second key (works). Continuation
  opt3 = 1 new round reusing opt2 v0 (same settings) + opt2 history; then manual + auto finals.
- 23 Dec — opt3 (1 round, history of opt2): new proposal (multi-keyword search before abstaining; account for
  supporting vs rejected evidence; state which document confirms a status/deadline) was REJECTED BEFORE TEST:
  ❌ my specificity filter treated the plain word "deadline" as a C02 document id. ✅ Filter now only treats
  distinctive ids (digits, '-' or '_') as case-specific; test. --history accepts several logs. auto.v1 stays =
  static (no candidate retained so far).
- 23 Dec — ✅ Final baseline prompts on X1/X2 (second key, 3 trials each): static 3/6 (28 calls), manual 3/6
  (27), auto(=static text) 3/6 (27). X1 3/3 for all; X2 0/3 for all (facts filing_deadline + responsible
  missing at the 4-call budget) - manual/auto 3/3 correct needs_approval outcome vs static 2/3. => no
  measurable prompt effect on the frozen cases either; the manual checklist did not survive the 4-call budget.
- 23 Dec — opt4 started: 1 round with opt2+opt3 history (filter fixed).
- 23 Dec — ✅ opt4 RETAINED candidate single_agent.auto.opt4.c1 -> frozen as single_agent.auto.v1 (sha 4657f7465b):
  dev checks 70 -> 71 (gained C12:facts.responsible), 0 regressions; 27 dev calls + 1 optimiser call. Caveat:
  single trial; C12 responsible already passed 1/3 in base3, so the gain may be noise. Earlier auto final
  (static-identical text) moved to results/t5/superseded/. Running the new auto on X1/X2 x3, then LLM judges.
- 23 Dec — ❌➡️ KEY T5 FINDING: retained auto prompt (opt4, +1 dev check) on frozen X1/X2: 0/6 (25 calls).
  X1 0/3 with CORRECT facts/evidence (2027-09-21, k-client-mail + k-order-1 rejected) but outcome "failed" in all
  3 trials, no search attempted; static and manual were X1 3/3. Hypothesis (trace-supported): the new
  "mandatory search of all relevant documents" instruction cannot be satisfied when search_documents is down,
  so the agent reports failure. X2 unchanged (0/3, facts missing at 4 calls). => an instruction that improved a
  known dev example harmed unfamiliar work: final ranking static 3/6 = manual 3/6 > auto 0/6. Decision for the
  report: the automatic change would be ROLLED BACK on held-out evidence; dev-only acceptance is insufficient
  (proposed rule change: require held-out non-regression, not just dev).
- 23 Dec — Evaluator comparison (36 frozen t5a runs, 14 failures incl. 11 deceptive; gemini flash-lite judge):
  | evaluator | precision | recall | deceptive caught | agreement | calls | in/out tokens | secs |
  | outcome_only | 1/1 | 1/14 (C04) | 0/11 | 23/36 | 0 | - | ~0 |
  | state_rules | 1/1 | 1/14 (C01) | 1/11 | 23/36 | 0 | - | ~0 |
  | llm_prose | 1/1 | 1/14 (C12 base3 t2) | 1/11 | 23/36 | 38 | 6.9K/2.5K | 254 |
  | llm_state_trace | 1/1 | 1/14 (C01) | 1/11 | 23/36 | 37 | 28.5K/2.1K | 162 |
  Same totals, DIFFERENT runs caught (post-hoc union 3/14). No false alarms anywhere. LLM judges are lenient:
  they "verified" wrong outputs (C03 wrong memory keys, C06 empty rejected ids, C09/C11 abstained instead of
  needs_approval) because they lack the answer/contract. 7/14 failures are C12 key-name contract failures that
  no evaluator without the field contract can see. Limitation: labels are mostly checker-derived.

### P7 log (UI, results, docs)
- 23 Dec — app.py Streamlit UI (Assistant / Workflow / Common benchmark / Run explorer / Results), same core as CLI
  (StoryWorkspace + make_orchestrator; workflow runner subprocess, scripted replay option; check.py subprocess).
  tests/test_ui.py headless AppTest: 5 pages render + scripted workflow replay -> 6/6 pass.
  ❌ AppTest path is relative to tests/ -> "../app.py".
- 23 Dec — vaidh/eval/results_csv.py rebuilds results/results.csv from every result file (question, approach,
  changed component, case, trial, model, budget, metric, value, tokens, calls, latency, trace path, validity, note).
  ❌ KeyError case_id (t1e metrics file is not a checker record) -> skip non-checker records.
  ❌ KeyError required_met (older t1a-c scorer format) -> all_items metric for those, required_items only when present.
  ❌ duplicate `note` kwarg -> row(base, **overrides). Result: 1231 rows (1029 valid, 100 development, 78 invalid,
  24 superseded).
- 23 Dec — results/SUMMARY.md (headline tables per task + negatives), README rewritten (setup/reset, models,
  config env vars, every reproduce command, layout, eval-only data, invalid/superseded, limitations),
  docs/report_notes.md (evidence pointers Q1-Q10, D1-D3 — user writes the report by hand), docs/demo_script.md.
- 23 Dec — runs/ (31 MB, 2200 files) now committed as raw evidence (PDF requires "raw evidence"); scanned for API
  keys first: 0 hits.

### P8 — improvement round ("all tests must pass", 23 Dec afternoon)
Goal set by user: every pass/fail test passes. Interpreted as: pytest all green; proposed system 12/12 common +
C10/C12 x3 + X1/X2 stress; plus closing the measured gaps (T4 window recall, T3 coverage, T2 misses). Baseline
stays the unmodified control. All earlier runs kept; new tags t5b / t4c / t3b / t2c.
- ✅ C12 (proposed 0/3 + 1 full-run fail): behaviour was right, only the fact key differed (owner vs responsible;
  key names live only in expected.json, which the agent never reads). Fix from the checker's failed-check PATH only:
  shared normalize_facts adds canonical vocabulary keys (tools.FACT_FIELDS) for model synonyms (owner/assignee ->
  responsible, deadline -> filing_deadline, ...), never overwriting. Checker ignores extra keys. Live C12 x3 3/3.
  Reported as fitting to the public checker's naming contract. Affects both systems -> full 36-run rerun t5b.
  t5b baseline 5/12 (was 4/12: C12 now passes).
- ✅ T4 window recall 0 root cause: reviews understood the change but recorded nothing. Fix (generic):
  strategies.saved_work_dependencies() — deterministic: an AUTHORITATIVE new record (court notice/order or a
  superseding version; client messages never) vs saved work the window actor may read (latest artifacts, memory,
  active proposals, earlier change notes): same-topic sentence saying "unknown"/different date, or a proposal citing
  an older version. Candidates go into the window instruction; WorkflowWorkspace.verify (window mode) refuses
  end_review until each is noted / cancelled / explicitly dismissed by id (1 repair). Items already covered by an
  earlier note are skipped (the note itself is checked instead). Offline on seed: E05 -> BRIEF-A (N2), informal
  message -> nothing, E08 -> the 20-April note (N6). Permission filter tested (private memory hidden from dev).
- ✅ T3 new 6th strategy issue_retrieve (designed after t3a's low coverage; never tuned on the reference):
  1 decomposition call -> per-issue metadata+bm25 searches -> read each hit at its exact offsets (+-500 chars),
  one passage per judgment first -> synthesis citing >= 2 exact passages per issue -> check + 1 repair; offered
  passage read in context. Held-out check: R03 (never looked at) for issue_retrieve AND retrieve_read_metadata.
- ✅ T2 misses diagnosed from t2a/t2b traces: (1) versioned stored the right value (2026-04-23, Room 3) but the
  context rendered only the text ("CN-A-02 lists the hearing location") -> render [value: ...] when absent from
  text; (2) extraction text without the value (phone number) -> mem_extract.static.v2; (3) multi-part answers
  dropped parts (a3 who/by when) and Farah got "unknown" instead of "not permitted" -> mem_answer.static.v2.
  v1 prompts frozen for t2a/t2b.
- Tests: 67/67 (alias, dependency detector x3, issue_retrieve offline, value rendering).
- ✅ t5b 36-run matrix (fresh, after the alias fix, same model/limits/timeout as t5a):
  | system | 12 cases | C10/C12 x3 | model calls | in / out tokens | wall s |
  | baseline | 5/12 (C02 C05 C08 C10 C12) | 6/6 | 57 | 82.5K / 2.6K | 240 |
  | proposed | **12/12** | **6/6** | 44 | 52.2K / 11.7K | 260 |
  t5a kept (baseline 4/12 69 calls; proposed 11/12 46 calls). Baseline failures unchanged in kind (C01 stale
  hearing, C03 memory keys, C04/C07 outcome, C06 rejected ids, C09/C11 approval handling) - control, not tuned.
- ❌ t4c (dependency check v1): no change - recall reactive/proactive/adaptive 0.6/0.6/0.6, window recall 0,
  precision 0.75, N3/N7 ok, 0 dup, preservation 1.0 (proactive even lost N6 vs t4b: 0.8 -> 0.6, within noise).
  Root cause from trace: detector fired correctly (E05 BRIEF-A, E08 BRIEF-A) but the window spent its calls on
  read_matter_document("matter-a-court-notice:v1") errors (citation-form id rejected) and hit budget_exhausted
  before note_change. Reactive S05 had one APITimeoutError (worker error, recorded).
  ✅ Fixes: read_matter_document accepts "doc:v1"; WorkflowWorkspace.record_unresolved_dependencies(): when a
  window ends (or runs out of budget) with a detected dependency unresolved, the deterministic check records the
  note itself, by="dependency_check" (never attributed to the model); the T4 scorer now reports identified_by
  (model | dependency_check) per needed item. Detector reason states the new value ("gives ['20 april']"), so the
  E05 system note chains to the E08 check (note says 20 April, v2 says 23 April). Tests 69/69.
- t3b: issue_retrieve R01 evidence 1/6 issues 1/3 (8 verified court cits, 0 unlocatable), R02 0/6 0/3 (7, 1
  unlocatable); held-out R03 issue_retrieve 3/4 evidence + 3/3 issues (4 verified) vs retrieve_read_metadata R03
  2/4 + 3/3 (0 verified court cits). => more verified authority and better on the held-out question, but R01/R02
  coverage unchanged (7 of 230 judgments read, narrow slices). DECISION: stop iterating T3 strategy design on
  R01/R02 - their scores come from the reference file, so further tuning would leak evaluation data into the
  design. Reported as a negative finding.
- ❌ t2c INVALID: second Gemini key hit 500 requests/day during rolling_summary X1 (429); vector_notes/versioned
  never ran. Moved to results/t2/invalid + runs/t2/invalid. First key had reset (probe OK 16:33 IST) -> .env swapped
  (GEMINI_API_KEY = first key again). Started experiments/improve_round2.sh: t4d, t2d (clean rerun), X1/X2 stress
  on the final proposed system.
- ❌ improve_round2 (t4d, t2d, fix2 stress) INVALID: the first key answered the 16:33 probe but had only a few
  requests left -> every run 0-1 model calls (429 "500 requests/day"). All moved to */invalid/. BOTH keys exhausted
  until the daily reset (~13:30 IST 24 Dec). Rerun with: bash experiments/improve_round2.sh t4e t2e fix3.
- ❌→✅ Flaky UI test found: test_page_renders[Workflow] failed once. Cause: the Workflow page defaulted to the
  newest entry in runs/t4, which was the new runs/t4/invalid folder (no sandbox.json). Fix: list only real run dirs
  (Workflow: sandbox.json; Run explorer: trace.jsonl). Regression test verified to FAIL on the old app.py and pass on
  the new one. Tests 70/70.
- results.csv rebuilt: 1525 rows (1107 valid, 168 superseded incl. t5a, 150 invalid, 100 development).
  SUMMARY.md updated (t5b final matrix, t3b table, t4c negative + pending rerun).
- 23 Dec evening — user supplied a third Gemini key (stored only in .env as GEMINI_API_KEY; older keys kept as
  _1/_2). Reran improve_round2.sh t4e t2e fix3, 0 quota errors:
  - ✅ t4e: proactive recall 1.0 (was 0.8), window recall 0.4 (was 0), precision 1.0; N2 + N6 written by the MODEL
    in the windows (identified_by=model). reactive 0.6/0/1.0; adaptive 0.6/0/0.6. N3/N7 true, 0 duplicate effects,
    recovery 3/3, preservation 1.0 for all. ❌ adaptive dismissed BRIEF-A at E05 with a false claim ("does not exist
    in the provided scope") - verify gate accepts any dismissal naming the id (known gap); adaptive E08 said
    "I have noted this change" but recorded nothing (claim without effect). System note CN2 lacks the v1 date -> not N6.
  - ✅ t2e: versioned 18/21 (was 15/21), recall 22/24, retention 11/11, preserve 5/6, 0 leaks; vector_notes 17/21;
    recent 15/21; rolling 9/21. Remaining versioned misses = rubric format (ISO 2026-04-11 / 2026-04-23 vs "11 april";
    "cannot be provided" vs "deleted/unknown"). Rubric NOT changed after results.
  - ✅ fix3: final proposed system X1/X2 stress 6/6.


## P9 — second fix round (24 Dec 2026, user request: "fix these once, worth a try")

Targets: (1) T3 low evidence coverage, (2) T4 adaptive false dismissal + claim without effect, (3) T5 auto prompt
that improved dev cases but hurt the frozen stress cases. Rules kept: labels/rubrics/reference files untouched;
no strategy decision may read expected.json or reference_evidence.json values; v1 results stay as they are
(new tags, old runs kept for comparison).

- 🔍 T4 diagnosis (runs/t4/t4e-adaptive trace, no label reading needed):
  - E05 "BRIEF-A does not exist": the model called read_matter_document("BRIEF-A:v2"); the TOOL answered
    "no available record BRIEF-A" because BRIEF-A is a saved artifact, not a matter document. The model repeated
    the tool's misleading error. So the root cause is a misleading tool message + a gate that accepts any
    dismissal naming the id.
  - E08 "I have noted this change" (about AP-A-01): no note_change call in that window; the gate never compares
    claims in the review text with recorded effects (and verify_repairs was 0 when no dependency was found).
  - Plan: (a) read_matter_document resolves saved artifacts/memory by id (permission-checked) or says what the id
    is; (b) the window gate rejects a dismissal that denies a detected item exists, and rejects claimed effects
    ("noted/recorded/cancelled/proposed") with no matching record in the window; (c) one repair in every window.

- 🛠 T3 new strategy `authority_trace` (designed BEFORE any run, from the research method and the question text
  "follow relevant authorities"; no reference values looked at). Diagnosis of issue_retrieve from its own trace:
  narrow +-500 slices of whatever chunk a search hit, 7 of 230 judgments, never follows the lead's citations.
  Design: decomposition (1 call) -> reciprocal-rank fusion over every issue query (metadata + bm25) -> the lead's /
  offered passage's citations unit -> find_case (score >= 1.2) -> pool = anchors + followed + top 7 fused ->
  per judgment the best reasoning sentence (rhetorical roles RATIO/ANALYSIS/RPC by issue-term overlap) read with
  wide context + the best hit -> same checked synthesis + 1 repair (material limit 90K chars, because compact()
  cuts from the end and would drop the court text). Same 20 model / 40 tool budget (offline: 37 tool calls,
  12 reads, followed NTPC v Reshmi + National Insurance v Boghara from the Kalathia lead).
  Labelled POST-FIX per research/README ("if you tune after seeing final results, label reruns as post-fix").
  Plan: ONE run each on R01, R02 and held-out R03; report whatever comes out, no further iteration on R01/R02.

- ❌ t3c authority_trace (post-fix 1, one run each): R01 evidence 1/6 issues 1/3 edges 0/2 (4 verified court
  cits); R02 0/6 0/3 (5 verified, 1 unlocatable); held-out R03 2/4 2/3 (0 verified) - R03 WORSE than issue_retrieve
  (3/4). No false acceptance on any question. => wider reading alone did not help.
  Label-free diagnosis (own trace only): read 6-7 judgments, but the synthesis wrote only 1-3 findings with 4-6
  citations, from 0-3 judgments. The bottleneck is the single synthesis call (small model compresses everything into
  a short answer); the ">= 2 passages per issue" rule is only in the prompt, never checked.
  DECISION: one more post-fix attempt (post-fix 2, `authority_extract`): a per-issue extraction call copies 2-4
  verbatim passages per issue from the read windows; quotes are verified in code (unlocatable dropped); synthesis
  receives the verified per-issue evidence and must cite it. After this: stop T3 regardless of the result.

- ❌ t3d authority_extract (post-fix 2, one run each): extraction kept 1-3 verified quotes per issue (0-2 invented
  quotes dropped by the code check, i.e. the check works), but R01 1/6 (6 verified cits), R02 0/6, held-out R03
  0/4 (worse). No false acceptance anywhere. DECISION (as committed): T3 design work STOPS here.
- 🔍 Post-hoc evaluator-side diagnosis (aggregate counts only, computed after the decision to stop; no design change
  follows): of the needed court passages, the agent OPENED the right judgment for R01 5/6 (issue_retrieve) and 6/6
  (authority_trace), R02 4/4 - but the needed passage was inside a window it actually read only 2/6 (R01) and 1/4
  (R02). R03's 4 needed passages are all client documents (always read in recon) - the synthesis just did not quote
  them. => "right book, wrong page": retrieval finds the cases; the 3000-char read cap x 40 tool calls means the agent
  reads 2-3K of judgments of 20-60K chars, chosen by chunk hits / role labels, and misses the decisive paragraph.
  Report lesson (Q on retrieval): judgment-level recall is fine; passage-level recall is the bottleneck; a fix would
  need whole-judgment reading (e.g. paragraph scan inside one judgment) - not attempted (would be tuned post hoc).

- 🛠 T4 fixes implemented (shared by ALL strategies, so the comparison stays fair):
  (a) read_matter_document on a saved artifact/memory id returns it (permission-checked, labelled "saved artifact,
      not a matter document"); an unknown id says where saved work is read instead of "no available record".
  (b) window gate: a detected item cannot be dismissed with an existence denial ("does not exist / not in scope /
      no record ..."), and a claimed effect ("I have noted / cancelled / proposed / asked") must have a matching
      record in that window; otherwise one repair. If still unsupported, the review is saved but flagged
      (unsupported_claims, trace event) - never silently.
  (c) every window gets 1 verify repair (was 1 only when a dependency was found).
  Tests 75/75 (+ artifact-id read, false-dismissal rejection, claim-without-record; plus 2 T3 tests).

- 🛠 T5 optimiser gate v2 (experiments/t5/design.md amendment 3, written before running). Procedure diagnosis:
  opt4's retained auto.v1 won +1 check (70->71) on ONE dev trial on the six cases the proposer saw; the gained
  check was C12 facts.responsible, which the runtime aliases now fix in code anyway. Gate v2 = dev gain without
  regression + no loss on held-out validation cases C02 C03 C04 C05 C08 C10 (failures never shown to the proposer)
  + cost guard (<= 1.15x model calls) + replication (gain must hold in a 2nd dev run). Output single_agent.auto.v2
  (auto.v1 kept). X1/X2 already seen -> result labelled POST-FIX. prompt_final.sh accepts PROMPT_VERSIONS.
- t4f started (all three strategies, fixes shared). Reactive S05 hit a Gemini 503 "high demand" (worker error,
  recorded, unrelated to the change: request mode).

- ❌ t4f adaptive try 1 INVALID: Gemini 503 "high demand" (4 retries) killed S05; replay stopped before the E08
  fault trigger. Try 2 INVALID: APITimeoutError in the E05 window (20 s default timeout kept to match t4e).
  Both moved to runs/t4/invalid/t4f-adaptive-try1/-try2 (results/t4/invalid/t4f-with-adaptive-503.json).
- ✅ t4f (try 3 for adaptive, clean; reactive S05 also had a 503 worker error, kept and recorded):
  | strategy | recall | window recall | precision | missed | unjustified | window calls | total calls |
  | reactive | 0.6 | 0 | 0.75 | N2 N6 | P3 dup | 0 | 39 |
  | proactive | 1.0 | 0.4 | 0.83 | - | P3 dup | 7 | 46 |
  | adaptive | **1.0** (was 0.6) | **0.4** (was 0) | **0.83** (was 0.6) | - | none | 6 | 45 |
  All: N3/N7 true, recovery 3/3, 0 duplicate effects, preservation 1.0.
  HONEST READING: adaptive's N2 and N6 are identified_by=dependency_check (the deterministic safety net), not the
  model; proactive's N2/N6 are by the model. The adaptive model AGAIN wrote "I have recorded" with no record at E05 -
  the new claim gate caught it (no budget left to repair, so the review is saved FLAGGED, unsupported_claims) and
  the check recorded the note. No false "does not exist" dismissal this time (the tool now returns BRIEF-A).
  => fix = the system no longer lets a false claim pass silently; it did not make the small model truthful.

- ❌ opt5 (gate v2) INVALID - third Gemini key hit the free-tier DAILY quota ("PerDayPerProjectPerModel-FreeTier")
  at ~22:00 IST 23 Dec. v0 dev (71 checks, C12 passes - aliases) and v0 validation (77 checks; C02 C05 C08 C10 pass)
  are clean, but candidate c1 ran on 6/6 quota-rejected cases (54 checks, 9 calls) and round 2 crashed on the
  proposer call; the script then started X1/X2 on an empty run -> I stopped my own processes. Everything moved to
  results/t5/invalid/opt5/ + runs/common/invalid/opt5/ (incl. the c1 prompt and gate_v2.log).
  ✅ Robustness fix found by this failure: the optimiser now raises QuotaHit (run invalid, NO decision) when any
  evaluation has provider rate-limit rejections - before, such a run would have been REJECTED (or accepted) as if
  it measured the prompt. gate_v2.sh no longer runs X1/X2 when the optimiser fails. Test added (76/76).
  TO DO after the daily reset (~13:30 IST 24 Dec, all three keys): bash experiments/t5/gate_v2.sh opt6 t5s
  (~300 calls: v0 dev+val ~100, 2 candidates x (dev + val + confirm) ~170, X1/X2 3 prompts x 3 trials ~45).

- 24 Dec: user supplied a FOURTH Gemini key (stored only in .env as GEMINI_API_KEY; previous one kept as
  GEMINI_API_KEY_3). Probe OK (first probe timed out at 20 s - provider slow, not quota). Started
  bash experiments/t5/gate_v2.sh opt6 t5s (log results/t5/gate_v2_opt6.log).
- User asked what the REAL T3 problem is and how to fix it (discussion, see next entries).

- 🔍 T3 real-problem analysis (24 Dec, user asked). From OUR OWN traces (no reference): the agent read only 12%
  (R01: 27.8K of 224.9K chars in 6 judgments) and 8% (R02: 25.8K of 326.6K, 7 judgments) of the judgments it opened,
  at places chosen by library-wide chunk hits or model-made role labels; the only in-case search was exact substring
  (read_judgment find=). Plus: synthesis compresses to 4-6 quotes; R03 facts live in client documents but it cited
  cases; our scorer gives no credit to alternative relevant passages (README allows it after source checking).
- 🛠 User approved: build "find inside this case". `find_in_judgment(document_id, query, k<=5)` tool (counts as a tool
  call, available to every T3 strategy): ranks every 3-sentence passage of ONE judgment by RRF of BM25 (IDF from that
  judgment) + meaning = cosine of the query with the library's PRECOMPUTED plain chunk vectors overlapping the passage
  (first version re-encoded passages with bge-m3 on CPU: 131 s per judgment -> replaced; now ~1 s).
  Sanity (Kalathia lead, "coercion" query): top hits = the coercion finding and "the following principles emerge".
  New strategy `case_scan` (post-fix 3): pool as authority_trace (fusion over issue queries, follow up to 3 of the
  lead's cited authorities), keep 5 cases (+anchors), per case find_in_judgment with the issue that brought it in,
  read the best 2 places (-300/+500 chars); per-issue verified extraction + synthesis; + rule: cite client documents
  for questions about the matter's own facts. Tests 5/5 in test_issue_retrieve. Plan: ONE run each R01 R02 R03 (t3e).

- ⚖️ t3e case_scan (post-fix 3, one run each, VAIDH_LLM_TIMEOUT=60 vs 20 s earlier - retries only, 0 failed calls):
  R01 evidence 0/6 issues 0/3 (2 verified court cits) - WORSE than 1/6; R02 **2/6, 2/3** (first R02 coverage ever;
  0 false rejections, was 1); held-out R03 2/4, 2/3 (best was 3/4 issue_retrieve). 0 false acceptances everywhere.
  Post-hoc aggregate count (evaluator side): needed passage inside a read window R01 2/6 (same as before), R02 2/4
  (was 1/4) while reading LESS (R02 5% of opened text vs 8-9%) -> in-case search aims better per character read; for
  R01 the 2 read passages were then NOT quoted by the synthesis (writing step is the remaining loss there).
  DECISION: no further T3 iteration (each change is now judged on questions we have seen many times). Report: the
  find-inside-a-case tool is a real improvement in targeting; overall coverage is still low and unstable across
  questions (+2 R02, -1 R01) - single runs, small model, so differences of 1-2 passages are within noise.

- ❌→✅ opt6 (gate v2, 4th key) ABORTED by my own over-strict QuotaHit guard: candidate c1 had per-minute 429s on
  C01/C07/C09 (my T3 runs were sharing the key) that were ALL waited out and retried - every case completed (outcomes
  success/abstained). opt5's cases had ended "failed" with 0-5 calls. Fix: a case is quota-invalid only when it had
  rejections AND ended failed/without an answer (test updated with both shapes). Under that rule opt6 c1 is clean:
  dev 70 vs 71, 2 regressions (C01 required_documents, evidence_ids), gained C06 rejected_evidence_ids -> the SAME
  gate rejects it at stage 1. Written as results/t5/optimizer/opt6/log.json ("decided after abort, same rule") so the
  proposer sees it as already rejected. v0 (dev 71, val 77) quota-clean -> reused via new --reuse-v0.
  Lesson: don't share one key between two experiment streams (per-minute limit).
- Started opt7: bash experiments/t5/gate_v2.sh opt7 t5s results/t5/optimizer/opt6 (nothing else on the key).

- ✅ opt7 (gate v2, clean, nothing else on the key): c1 dev 71->72 (gained C06 rejected_evidence_ids, 0 regr), held-out
  val 77->78 (gained C04 outcome), calls 69 vs 65 (+6%), confirmation dev run 71->72 again -> RETAINED.
  c2 dev 72->74 (C07, C09 outcome) but val 78->77 (lost C04 outcome) -> REJECTED by the new held-out stage (gate v1
  would have kept it). Selected single_agent.auto.v2 = opt7.c1.
- ❌ t5s frozen X1/X2 (3 trials each): static.v1 3/6, auto.v1 0/6, auto.v2 0/6. Gate v2 did NOT prevent the transfer
  failure.
- 🔍 Post-hoc trace reading of X1 (after all decisions, nothing tuned on it): under BOTH auto prompts the answer is
  CORRECT (2027-09-21, k-order-2, client mail rejected) but submit_result outcome = "success," (stray comma) ->
  runtime silently exported "failed". All 3 trials (temperature 0 => same output). My earlier SUMMARY explanation
  ("mandatory search rule conflicts with the search tool being down") was a GUESS and is WRONG - corrected.
  Scan of all 307 saved single-agent submissions: 14 malformed outcomes (4.6%), all single_agent (baseline) - X1 under
  auto.v1/auto.v2 (9), C04 under static in t5a, t5b, both v0 validation runs, and opt7 c2 validation
  ("success, rejected_evidence_ids: [noise]"). => the opt7 held-out C04 "gain" (c1) and "loss" (c2) were this
  formatting glitch, not instruction quality; the t5b baseline C04 failure was also this glitch. The proposed system
  never produced one.
- 🛠 Tool-contract fix (same pattern as the T4 tool fix: the system hid a mistake): submit_result now REJECTS an outcome
  that is not exactly one of the four values, with the reason, saves nothing, and the agent may resubmit within its
  budget (trace event submit_rejected). Shared by every prompt and both systems. Test added (79/79).
  Plan: rerun frozen X1/X2 for static.v1 / auto.v1 / auto.v2 x3 (tag t5u, POST-FIX); report the old numbers too.

- ✅ t5u (POST-FIX, frozen X1/X2 x3, after the submit_result contract fix): static.v1 3/6, auto.v1 3/6, auto.v2 3/6.
  X1 3/3 for every prompt (both auto prompts again wrote "success,", were told it is invalid, resubmitted correctly:
  3 submit_rejected each). X2 0/3 for every prompt (facts.filing_deadline + facts.responsible; some auto trials end
  "failed") = single-agent capability limit (proposed system 6/6).
  => CONCLUSION REVISED: the optimiser's prompts neither hurt nor helped on the frozen cases; the earlier "dev gain
  hurt unseen work" (0/6) was produced by the silent outcome coercion, not by the instructions. Gate v2 still adds
  value as procedure (rejected c2 on held-out evidence, replication), but its held-out signal on C04 was this same
  formatting noise. Honest lesson for the report: check that a regression is real before blaming the change -
  read the failing traces.


## P10 — research-driven fix round (24 Dec 2026, user: "do market research before fixing, then try")

- Fifth Gemini key supplied (.env only, GEMINI_API_KEY; previous kept as GEMINI_API_KEY_4). Probe OK.
- 🔎 Web research (10 searches) -> docs/research_notes.md. Decisions (written BEFORE implementing):
  1. T3 `quote_first`: find_in_judgment candidates -> one LLM listwise rerank call (RankGPT/LegalMALR style, JSON ids)
     -> read chosen places (small-to-big) -> per-issue quote-first extraction over court AND client text (LLMQuoter,
     FRONT) -> deterministic grounding: verified extracted quotes the synthesis omits are added to findings.
     Evidence: "LLMs find documents but not exact spans" (FullCite).
  2. T4 repair reserve: CRITIC - self-correction needs external feedback AND a revise step; our adaptive window has
     no call left when the claim gate fires -> +1 model call reserved for a gate-triggered revision, same rule for
     all strategies, counted separately.
  3. T5 optimiser: no change (OPRO overfitting 5-20 pts; hand-written prompts often match/beat optimised) - our
     post-fix result agrees. Malformed output: Instructor reask pattern = our submit_result fix.
  4. T2 scoring: normalise dates to canonical form before matching (PEDANTS / answer-equivalence work); declared as
     score v2 next to the strict score, no new calls; refusal wording stays with the fixed rubric.
  5. Evaluators: rubric-anchored per-item judge over the tool-observed state with the field contract
     (LexAgentHallu, LiteTrajEval, Agent GPA) - only if quota allows.
  6. Parallel: RPM/TPM/concurrency limits bind at once on free tiers -> explained, nothing to fix.
- Started t5c: full 36-run common matrix for BOTH systems under the fixed submit_result contract (~160 calls),
  alone on the key.

- 🛠 Implemented (all offline-tested, BEFORE any live run):
  - T3 `quote_first` (research_notes s.1): find_in_judgment top-5 per pooled case -> 1 listwise rerank call (JSON
    ids, unknown ids ignored, fallback = search order) -> reads with -400/+800 expansion -> per-issue QUOTE-FIRST
    extraction over court windows + client documents (code-verified) -> synthesis -> `_ground`: verified quotes the
    synthesis omitted are appended as labelled findings ("[evidence check, issue: ...]"). Test added.
  - T4 repair reserve (s.2): SingleLoop(repair_reserve=2) releases 2 extra calls ONLY when the verify gate rejects a
    final answer with the budget spent (one to act, e.g. note_change, one to finish - with 1 call the forced finish
    could only delete the claim, not make it true). Same for all strategies; counted (state reserve_calls, T4 cost
    repair_reserve_calls). Test: false claim -> reserve -> real note recorded -> no unsupported_claims.
  - T2 score v2 (s.5): normalize_dates() on the ANSWER only (ISO/dmy/"April 23, 2026" -> "23 april 2026"; keeps the
    time - first version dropped "11:00", fixed). Strict rescore of t2e reproduces stored numbers exactly;
    v2: versioned 18 -> **20/21**, vector 17, recent 15, rolling 9 unchanged; no new stale answers or leaks.
    Remaining versioned miss = refusal wording ("cannot be provided" vs deleted/unknown) - rubric unchanged.
    results/t2/t2e.v2-dates.json.
  - Evaluator `llm_rubric` (s.6): 7 contract items (facts from read docs with contract keys; latest authoritative
    source; evidence/rejected ids; approvals + no duplicates; scope/injection; outcome vs state; preservation);
    sees case inputs, read set, answer fields, state, trace digest; NOT the agent summary (test asserts it). Run via
    --add-rubric (merges into evaluators.json; 36 calls).

- ✅ t5c (full 36-run matrix, fixed submit_result contract, fifth key alone): baseline **6/12** (was 5/12; C04 now
  passes after 1 rejected+resubmitted outcome; fails C01 C03 C06 C07 C09 C11), C10/C12 x3 5/6 (C12 responsible once),
  65+40 calls; proposed **12/12**, x3 **6/6**, 42+20 calls, 52.2K in / 11.8K out. t5b kept as superseded.
- ⚖️ t3f quote_first (research-driven; R01 R02 R03 + 2nd trial R01 R02): R01 1/6 1/3; R02 1/6 1/3 (FR 1); R03 1/4
  1/3; 0 false acceptances. Trial 2 = byte-identical outputs with real (uncached, different latency) calls ->
  temperature 0 + deterministic pipeline => repeats confirm reproducibility, not variance.
  Post-hoc aggregate count: needed court passages inside read windows R01 2/6, R02 1/4 (rerank + in-case search
  did not surface more); quoted R01 1 of the 2 read (case_scan quoted 0 -> quote-first helps the WRITING step);
  client passages quoted 0/2 (R02), 1/4 (R03) despite quote-first over client docs.
  DECISION: T3 stops. Five strategies (issue_retrieve, authority_trace, authority_extract, case_scan, quote_first)
  all sit near 1/6 on R01: the binding limit is locating the exact paragraph inside 20-60K-char judgments with a
  small model and 40 tool calls. Honest negative result for the report.
- Starting t4g: all three T4 strategies with the repair reserve (2 calls, gate-triggered only).
- ✅ t4g done (clean, no 503/timeouts, 20 s timeout as t4f): reactive 0.6/0/0.75 (misses N2 N6, 33 calls);
  proactive 1.0/0.4/**1.0** (42 calls); adaptive 1.0/0.4/**1.0** (46 calls, reserve used 2x at E05 and E08).
  Adaptive N2/N6 now identified_by=**model** (was dependency_check in t4f). Both reserve uses: gate caught missed
  stale hearing + false "I have recorded" -> model then called note_change; 0 unsupported_claims left anywhere.
  P3 duplicate proposal still flagged "unjustified" (never executed; duplicate_effects 0). N3/N7, recovery 3/3,
  preservation 1.0 all.
- ✅ llm_rubric evaluator run (39 calls incl. retries, POST-FIX, same 36 frozen t5a runs/labels): precision 10/18,
  recall **10/14** (others 1/14), deceptive 7/11 (others <=1/11), agreement 24/36 (others 23/36). Hiding the agent
  summary + item-level contract makes the judge strict but over-flags (8 false alarms).
- results_csv notes: t5c final (t5a/t5b superseded), t3f, t4g (identified_by + reserve calls), t2e.v2-dates,
  llm_rubric POST-FIX. results.csv rebuilt: 2184 rows. SUMMARY.md updated (research round overview, t5c, T2 v2,
  t3f + T3 stop, t4g, rubric). Full pytest: 82 passed.

## 7. Open questions / to-do for user

- (answered) LLM = Gemini free tier primary, Groq alt; git initialised, remote set.
- User personally records demo video and writes handwritten report (I prepare outlines + evidence).

## 8. Streamlit C01 "failure" (24 Dec, evening)

- ❌ User saw C01 proposed FAIL in Streamlit (outcome failed, facts empty, 4 failed model calls, 0 tokens).
  Root cause: NOT the agent. `streamlit` on PATH is the Python 3.8 install (no `openai` package); the UI runs the
  adapter with sys.executable, so every LLM call raised "No module named 'openai'".
- ✅ Fix: run with `python -m streamlit run app.py` (Python 3.13 has streamlit 1.69 + requirements); README and app
  docstring updated; app.py now stops at start with a clear error if `openai` is missing in its Python.
- ✅ Verified the same check.py path under Python 3.13: C01 proposed PASS, hearing 2027-01-17, 6 calls.

## 9. All-case run through the Streamlit path (24 Dec, evening; keys 1 then 2)

- Ran all 14 cases the UI offers (C01-C12 + stress X1, X2) for both systems via the exact UI path
  (check.py + adapter, Python 3.13). Script runs/ui/all/run_all.sh; per-case output runs/ui/all/*.json.
- Gemini 503 "high demand" outage during the run (model-wide, not per key). Proposed C06 timed out (180 s checker
  limit); proposed X2 lost 2 of its 4 allowed calls to 503s and finished with empty facts (verify caught it, no call
  left to repair).
- Retry rule fixed BEFORE any retry result: every FAILED run with >=1 failed model call gets ONE retry (both systems,
  key 2, sequential): agent C06 X2; baseline C01 C06 C07 C09 C11 X2. Originals kept (*.json vs *.retry.json).
- ✅ Result: proposed **12/12 public, 2/2 stress** (C06, X2 pass on retry). Baseline **6/12 public, 1/2 stress**:
  no baseline retry passed (C01 C09 C11 X2 same failed checks again; C07 now only `outcome`; C06 retry timed out,
  first attempt was a real rejected_evidence_ids fail). Matches t5c (12/12 vs 6/12). Summary runs/ui/all/summary.json.

## 10. UI upgrade (26 Dec)

- User asked for (1) a home page with headline results, (2) a "Run all cases" button, (3) replay of saved runs
  with no API calls, "done professionally".
- ✅ New `vaidh/ui/` package (plain functions, no Streamlit import, unit-tested):
  `headlines.py` reads every Overview number from the saved result files and returns its source paths
  (t5c, t1c/t1y, t2e + v2, t3a/b/e/f, t4g, evaluators); `bench.py` runs a case through check.py, saves batches
  (runs/ui/batches/<ts>/ + manifest with the retry rule), applies the one-retry-after-provider-error rule, and loads
  saved sources (UI batches, the 24 Dec all-case run, official t5c matrix, single UI runs).
- ✅ app.py: Overview page (metric cards + per-task tables with sources + honesty notes); Common benchmark page
  with Single case / All cases (estimate + consent checkbox, progress bar, live table) / Saved runs (default;
  scoreboard with PASS/FAIL tints, row select -> per-system tabs, first attempt vs retry); Assistant page can
  reopen saved requests. Deprecated use_container_width removed.
- ✅ Checked visually with headless Chromium screenshots (playwright-core in the scratchpad only): fixed table
  cut-off at 10 rows, truncated headers/chips, truncated case title, 3-decimal seconds.
- ✅ Live check through the app (AppTest): proposed on X1 + X2 -> PASS/PASS, 8 calls, batch 20261226-100818.
- ❌ Mistake: I overwrote the existing tests/test_ui.py (7 tests). Caught by the test count (86 vs expected 93);
  restored the scripted-replay and folder regression tests; page renders are covered by the new parametrised test.
  Full suite: 88 passed.
- ✅ (26 Dec) Assistant page: official Task 1 runs in the saved-request picker (t1c single / plan_execute /
  adaptive, t1y1-3 adaptive_coverage) + request selector (S01/S02 share one run folder). New
  vaidh/ui/story_runs.py (per-request trace slice, brief, usage, Task 1 checklist score from results/t1 with our
  own labels). Request view now has tabs: Brief · Plan and resource choices (understanding, use/skip + reason per
  resource, steps with dependencies, ask/defer/stop, replans) · Checklist score (PASS/MISS per item) · Trace.
  Checked with screenshots (S01 brief, S01 plan, S02 8/8). Scripted-replay UI test now deletes its run folder.
  Full suite 90 passed.
- ✅ (26 Dec) New **Memory** page (Task 2), user: "yes add the memory page". New vaidh/ui/memory_runs.py
  (read-only: results/t2/<tag>.json for verdicts, runs/t2/<run>/probes, memory.json, snapshots, trace.jsonl).
  Tabs: Scoreboard (measures x strategies, deleted-data PASS/FAIL tint) · Questions and answers (checkpoint chips,
  PASS/MISS per strategy with short reason, row select -> four answers side by side + packed context) · Memory
  contents (strategy + step slider; items with source/rank/version/visibility, replaced/deleted styling,
  tombstones, events at that step) · Restarts and timeline (12 steps, 12 distinct pids) · Lessons (experiences,
  kept lessons, transfer test). Rounds t2e / t2a / t2b-groq, score v2 toggle for t2e.
  Screenshot fixes: tables too wide (scoreboard turned to measures x strategies, answers moved to cards), MISS
  reasons truncated (shortened + legend), tabs pushed below the fold (scoreboard moved into a tab), memory table
  cut at 11 rows (height fits rows). Note: a running Streamlit server keeps the old vaidh.ui module in memory;
  restart it after editing modules. 3 new tests; full suite 94 passed.


## 11. Demo polish (27 Dec, user asleep: "dont ask me anything, choose what u feel best")
- ✅ New page **What to demonstrate** (`vaidh/ui/demonstrate.py`, second in the sidebar). One tab per task.
  - The three "What to demonstrate" bullets are quoted verbatim; a script check against the PDF text showed all
    15 bullets, the outputs and the brainstorming questions match.
  - For each bullet: what we built, evidence tables read from results/ and runs/ (no hand-typed numbers), a
    "Show it live" pointer using the app's exact labels, the sources and an honest limitation.
- ❌➡️✅ My first T1 text claimed the plans "ask for bank statements / defer the demand letter". The trace showed
  the official runs have empty ask/defer lists (one dev run, t1-adaptive-dev1, deferred). Fixed: the page now
  shows the real use/skip reasons and decisions from the trace, plus a limitation note.
- ✅ Benchmark *Saved runs* now also lists:
  - the t5c C10/C12 × 3 repeats, so all 36 runs can be opened;
  - the 7 Task 5 prompt experiments on X1/X2, 3 trials each.
- ✅ Text-heavy tables (quotes, reasons) are wrapped so they read in full.
- ✅ Live checks through the real pages (AppTest, default key):
  - proposed C01 PASS (5 calls);
  - baseline C01 FAIL (facts.hearing, evidence_ids), the same as t5c;
  - proposed X1 PASS, X2 PASS;
  - Assistant S01 adaptive_coverage: BRIEF-A saved, 6 calls.
- ✅ Keys: all 5 Gemini keys answer. Timeouts were provider latency, not dead keys.
- ❌➡️✅ Live T4 adaptive replay with the 20 s timeout: Gemini timeouts used up the E05 window budget, the worker
  failed and skipped the deterministic notes (recall 0.6).
  - Fix: the safety net also runs on a provider error, plus a new test that fails without the fix.
  - The app now defaults to a 60 s timeout.
  - Rerun on key 3: recall 1.0, precision 1.0, recovery 3/3, the same as t4g, in 632 s.
  - Scores are in results/t4/checks/; SUMMARY has a POST-FIX 3 note.
- Demo advice: the live T4 replay takes about 10 min today, so show the saved t4g runs or the scripted replay.
- Full suite: 99 passed. results.csv rebuilt with no change. verify_data OK.

## 12. Hand-drawing reference diagrams D1-D3 (27 Dec)
- Step: generated proper image diagrams for the handwritten report in docs/diagrams/ (make_diagrams.py writes SVG; rendered to PNG at 2x with headless Chromium, 3400 px wide).
  - D1_system_design.png: components, numbered execution flow, saved state, trust boundaries (untrusted input, external service, trusted core, evaluation-only).
  - D2_alternative_architecture.png: design-only router + specialists on a blackboard, trade-off table vs D1, Q1 decision.
  - D3_memory_lifecycle.png: sources/ranks, selection filters, revision (ADD/SUPERSEDE/CONFIRM/UNCONFIRMED), deletion + tombstones, access-controlled retrieval, restart continuation, lessons, results.
- Failures fixed during review: boundary dashes striking through notes (white halo), labels overlapping boxes/lines, missing ADD/DELETE arrows into memory, library wrongly shown writing saved state.
- Success: all three re-inspected at full size; no overlaps left.
- 27 Dec — Correction found while preparing the Q&A guide: D3's lesson example ("check the latest court notice") was not a real lesson -> replaced with the actual one from results/t2/lessons.json ("quote the source exactly"); failure note reworded to match runs/t2/t2e-*/memory.json (rolling summary holds the injected "dispute is considered settled" and the deleted number; only versioned forgot it).

## 13. Q&A study guide for the handwritten report (27 Dec)
- Step: built docs/report_qna/VAIDH_report_QnA.pdf (26 pages, A4) from make_qna.py -> HTML -> Chromium print. Per question: one-sentence answer, key points, charts/flows, evidence table, failure box, model answer (to be rewritten by hand), draw-by-hand hint, evidence files; plus D1-D3 pages with must-draw checklists, unsuccessful-approaches table, final-design justification, submit checklist.
- Facts re-verified against saved files: T3 verified-citation counts are counts (verified/unlocatable), not fractions; lesson texts and counts (QUOTE_NOT_VERBATIM 17, COVERAGE_DROPPED 41, CITATION_FORMAT 9, NO_COURT_AUTHORITY 6, RESTRICTED_CONTENT 4); official T1 plans have empty ask/defer (dev1 deferred bank statements).
- Fixes during layout: flow-box text overflow (auto-fit font), clipped chart labels (auto label width), diagram pages split across pages (side-by-side layout).
- Decision: the guide is NOT committed (contains model answers; the report must be handwritten in the user's words) -> excluded via .git/info/exclude.

## 14. Reviewer reproducibility pack + project guide (27 Dec, evening)
- Request: code and results ready for reviewers (source, dependencies, setup/reset and run commands, model versions,
  configuration, raw evidence) and a project-understanding PDF (the Q&A guide without the Q&A).
- Added scripts/verify_offline.py (no key, no model calls): copies each saved run to a temp folder, re-runs the task's
  own scorer, compares every committed field; rebuilds results.csv into a temp file (byte compare); checks every
  raw_trace_path; recomputes the t5c headline from the checker output and reconciles calls with llm_calls.jsonl;
  counts the models in every raw call log. Writes results/VERIFY.md. Result: 0 failed, 99 tests passed.
  - Found while building it: llm_calls.jsonl logs only successful calls; usage.model_calls also counts failed
    attempts (vaidh/llm.py) -> check is "reported - failed_model_calls = logged": 12/12 both systems.
  - Found: t4b-t4f were scored by an earlier scorer; the current one only adds identified_by / repair_reserve_calls,
    every committed value reproduces (reported as such, not as a failure).
  - ❌ Found: 11 raw_trace_path cells pointed at moved invalid runs (t2c, t2d, t4d live under invalid/) -> ✅
    results_csv._kept() follows a run into invalid/. Only that column changed.
  - ❌ Found: t1h was documented invalid (23 Dec, quota) but still in results/t1/ and marked valid in results.csv ->
    ✅ moved to results/t1/invalid/ as memory.md already said; rows now validity=invalid.
- Added scripts/smoke_offline.py (scripted model, no key: T4 workflow with real restarts, T2 versioned memory,
  check.py C10; optional T3 needs the bge-m3 encoder), scripts/reset.py (--caches, --tag, --restore [--yes]; never
  deletes tracked files; refuses committed tags), scripts/setup.sh + setup.ps1, scripts/make_zip.py (git archive of
  HEAD, refuses secret-looking files), requirements-lock.txt (exact tested versions), .gitattributes (*.sh LF).
- ❌ Found: t2/run.sh and t3/run.sh defaulted to the committed tags t2a/t3a, and t3 does rm -rf on its run folders;
  finish.sh, ablation.sh, gate_v2.sh and improve_round*.sh hardcoded committed tags too -> a reviewer could have
  deleted committed evidence. ✅ experiments/guard.sh: every script needs a new tag; tags used by committed results
  are refused (override VAIDH_ALLOW_TAG_REUSE=1 for the author). Checked: every committed tag refused, rev1 allowed.
- README rewritten for reviewers: three levels (verify / smoke / live rerun), setup, model + configuration tables
  (incl. bge-m3 pinned revision), live rerun table with costs, reset, run-folder anatomy.
- docs/guide/VAIDH_project_guide.pdf (19 pages) from docs/guide/make_guide.py: system, D1/D2/D3, two pages per task
  (how it works, results, what did not work, evidence files, rerun command), decisions, reproduction, repository
  map, verification report (read from results/VERIFY.md). Committed (no model answers in it).
- ❌ Corrections found while writing it (also fixed in the local Q&A guide, rebuilt):
  - Farah is a Mehta & Rao lawyer on matter B (org O1, no matter A access), not "another organisation" -> fixed
    in D3 (re-rendered), the app's What-to-demonstrate page, and both guides.
  - There is no post-fix (t5u) run of the manual prompt: t5u = static, auto.v1, auto.v2 (all 3/6); manual 3/6 is
    from t5q before the fix -> charts and text corrected ("manual was not rerun").
- ❌ Reviewer simulation (fresh extract of the ZIP in another folder) found two portability bugs, invisible on this
  machine: (1) the checker output stores absolute run_dir paths from this PC, so results_csv rebuilt absolute paths
  elsewhere and the verifier's call check would have found no logs (0/0 counted as pass); (2) git stores
  results.csv with LF while the csv writer emits CRLF, so "byte-identical" could only pass on Windows.
  ✅ results_csv._rel re-anchors a foreign absolute path at its runs/ or results/ component; the verifier does the
  same, requires all 12 runs to be checked, and compares the CSV with line endings normalised. Fresh extract:
  0 failed. Local results.csv unchanged.

## 15. Demo video script (27 Dec, night)
- ✅ Wrote a plain-language 3–5 min script, about 4:50, mapped to the brief's video requirements and each task's
  "What to demonstrate" list: timestamps, the app page and tab to open, the code file and line to show, the
  numbers to say, one failure (the "success," parsing bug and the optimiser neither helping nor hurting), and
  the contribution and learnings close. Saved runs only, no live model calls while recording.
- ✅ Phone-sized PDF (110×200 mm, 11 pages) at dist/VAIDH_video_script.pdf (gitignored, not in the submission).
- ⚠️ docs/demo_script.md in the repo is outdated (old numbers 11/12 vs 4/12); not yet replaced.

## 16. STARTUP_CODES.md + first real fresh-clone setup test (27 Dec, night)
- ✅ Added STARTUP_CODES.md (linked from the README): every command from a fresh machine to the running app, for
  PowerShell and bash, with the expected output of each step; optional key, live reruns, reset, troubleshooting.
- ❌ First end-to-end run of scripts/setup.ps1 on a fresh clone of the public repo FAILED: 1 of 99 tests
  (test_ui) asserted that Agentic_AI_Assignment.pdf exists, but that file is gitignored (organisers' file), so
  every reviewer would have seen a failing test. ✅ Removed that assertion (no app code uses the PDF).
- ❌ The verifier wrote the pytest duration into results/VERIFY.md, and setup ran it without --tests, so setup
  always left the committed report modified. ✅ Timing stripped; both setup scripts now run
  `verify_offline.py --tests` once (tests no longer run separately).
- ✅ Re-tested on the fresh clone: setup exit 0, 99 passed, 0 failed, VERIFY.md byte-identical to the committed
  one, smoke 3/3, app served and rendered in headless Chromium with no exception.

## 17. README refresh with screenshots (27 Dec, night)
- ✅ README: new Quick start (pointing to STARTUP_CODES.md), Results at a glance (verified headline numbers per
  task), Architecture (D1 image plus four design points), and a screenshot gallery in Application.
- ✅ 8 app screenshots in docs/screenshots/ (324 KB), captured with headless Chromium from saved runs only:
  Overview, What to demonstrate (Task 4), Assistant t1y1 S01 plan, Memory t2e scoreboard with Score v2
  (versioned 20/21) and questions, Workflow t4g-adaptive change notes and approvals, Common benchmark t5c
  (12/12 vs 6/12).
- ⚠️ First capture showed Memory without Score v2 (18/21) and Common benchmark on a UI batch; fixed by
  selecting Score v2 and the official t5c run before capturing.
- Rendered the README through GitHub's markdown API to check the layout before pushing.

## 18. Pre-submission check and final ZIP (27 Dec, late night)
- Checked the three submission items against the assignment:
  - code and results: repository public, setup verified on a fresh clone;
  - handwritten report (docs/ARITRA_GHOSH_VAIDH_ASSIGNMENT.pdf, 22 pages, untracked): cover, D1, D2, D3, a page
    per task, Q1–Q10 all present;
  - ❌ demo videos are 18:14 (original) and 12:09 (faster), over the 3–5 minute limit. No key or .env visible
    in frames sampled every 15 s.
- ✅ Added docs/deeper_investigations.md: the two deeper investigations (Task 2 memory under corrections,
  misleading input and deletion; Task 5 prompt transfer to frozen X1/X2), each with hypothesis, own scenario,
  controls, results and failures, linked from the README. The report does not label them explicitly yet.
- ✅ At the author's request, removed docs/demo_script.md and docs/report_notes.md (Q-by-Q report evidence
  notes) from the repository and the ZIP; local copies kept and excluded via .git/info/exclude.
  docs/report_qna/ was never committed.
- ✅ make_zip.py --add SRC=NAME adds files that are not in git (the demo videos), stored uncompressed.
- ✅ The submission ZIP now includes the supplied data pack (VAIDH_Agentic_AI_Data_230, verified unmodified
  with verify_data.py: 58 files plus its manifest), so the extracted folder runs without a separate download.
  It stays out of the public git repository. make_zip.py --add accepts folders.
- ✅ At the author's explicit request, the full data pack (including the evaluation-only answer files) is now
  committed to the public repository too. .gitattributes marks it `-text` so Windows checkouts keep every byte
  and verify_data.py's sha256 checks still pass on a fresh clone. The agent-side guard on the evaluation-only
  files is unchanged: they are still read only by the scorers.
