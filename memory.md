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
| P1 | Foundation: sandbox store, permissions, 8 unit tools + 2 RAG retrievers, LLM client w/ accounting, tracer, common CLI adapter, single-agent baseline | 🟡 code done + tested offline (13/13); real-LLM baseline run waits for API key |
| P2 | Task 1: 3–4 orchestration modes, story replay to first brief, metrics | ⏳ |
| P3 | Task 2: memory store + 4 strategies, restart/correction/deletion/confidentiality, 2 model configs | ⏳ |
| P4 | Task 3: 3–4 investigation strategies on R01/R02, both RAG profiles, evaluator scoring | ⏳ |
| P5 | Task 4: reactive/proactive/adaptive over event stream + windows, approvals, fault + real restart | ⏳ |
| P6 | Task 5: 36 common runs, prompt optimiser w/ rollback, evaluator comparison, ablation, reduced budget, 2 stress cases | ⏳ |
| P7 | Streamlit UI, results.csv, README/repro commands, report notes (Q1–Q10, D1–D3), demo script | ⏳ |

## 5. Decisions log

- (22 Dec) One Python package, configurable modes (not separate apps). CLI adapter and UI share the same core.
- (22 Dec) Retrieval = NumPy cosine over supplied vectors (no vector DB needed).
- (22 Dec) LLM: provider-agnostic OpenAI-compatible client (groq/gemini/cerebras/openrouter/ollama/scripted).
  Recommended Groq primary (+ small Groq model as 2nd config) and Gemini as backup. Awaiting user's key.
- (22 Dec) git init on `main`, user identity Aritraghoshdastidar. Data pack + PDF gitignored (110 MB, supplied separately).
  **No commit/comment may mention Claude** (user rule).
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

## 7. Open questions / to-do for user

- Which LLM: free-tier API (which provider/key?) vs local model on the RTX 4050?
- OK to `git init` the project for versioned history?
- User personally records demo video and writes handwritten report (I prepare outlines + evidence).
