"""'What to demonstrate' guide: each task's demonstration requirements (quoted from the assignment) next to the
evidence that answers them, read from the saved result files and run folders, plus where to show it live in the app.

Read-only, no model calls, no evaluation-only files. A missing file gives an empty table, never an error.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .. import config
from . import memory_runs as M

ROOT = config.ROOT
R = ROOT / "results"


@dataclass
class Table:
    title: str
    rows: list[dict] = field(default_factory=list)
    caption: str = ""


@dataclass
class Item:
    requirement: str                       # the bullet, quoted from the assignment
    how: str                               # what we built / did for it (markdown)
    tables: list[Table] = field(default_factory=list)
    live: str = ""                         # where to show it in this app
    sources: list[str] = field(default_factory=list)
    gap: str = ""                          # an honest limitation, if any


@dataclass
class Task:
    key: str
    title: str
    challenge: str
    items: list[Item]
    output: str
    brainstorm: list[str]


def _load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/")


def _frac(n, d) -> str:
    return f"{n}/{d}" if d else "n/a"


def _records(p: Path) -> list[dict]:
    d = _load(p)
    return [r for r in d if isinstance(r, dict)] if isinstance(d, list) else []


def _trace(run_dir: Path) -> list[dict]:
    out = []
    p = run_dir / "trace.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


# ================================================================================================== Task 1
T1_RUNS = [("Single tool-using agent (baseline)", "t1c-story-single"),
           ("Static plan-and-execute", "t1c-story-plan_execute"),
           ("Adaptive (recon, replan, verify)", "t1c-story-adaptive"),
           ("Adaptive coverage (proposed) trial 1", "t1y1-story-adaptive_coverage"),
           ("Adaptive coverage (proposed) trial 2", "t1y2-story-adaptive_coverage"),
           ("Adaptive coverage (proposed) trial 3", "t1y3-story-adaptive_coverage")]


def t1_metrics() -> Table:
    t = Table("Matched comparison: S01 (simpler brief) and S02 (update with new records)",
              caption="Same model, tools and budget (20 model / 40 tool calls). Required items are our own labels "
                      "written from the requests and documents.")
    for label, stem in T1_RUNS:
        for r in _records(R / "t1" / f"{stem}.json"):
            t.rows.append({"approach": label, "request": r.get("request"),
                           "task success": "yes" if r.get("task_success") else "no",
                           "required items": _frac(r.get("required_met"), r.get("required_total")),
                           "capability selection quality": r.get("selection_quality"),
                           "unnecessary selections": len(r.get("unnecessary_selections") or []),
                           "planning errors": "no plan" if r.get("plan_errors") is None else r.get("plan_errors"),
                           "repeated work": r.get("repeated_calls"),
                           "unverified citations": r.get("unverified_citations"),
                           "model calls": r.get("model_calls"), "seconds": r.get("elapsed_seconds")})
    return t


def t1_plan() -> Table:
    t = Table("The plan the proposed system made (first plan of each request)",
              caption="max concurrent steps = 2 means two independent steps ran in parallel in one wave.")
    for r in _records(R / "t1" / "t1y1-story-adaptive_coverage.json"):
        t.rows.append({"request": r.get("request"), "plan steps": r.get("first_plan_steps"),
                       "max concurrent steps": r.get("max_concurrent_steps"),
                       "parallel time saved (s)": r.get("parallel_saving_seconds"),
                       "resources actually used": ", ".join(r.get("selections") or []),
                       "verified court citations": r.get("verified_court_citations"),
                       "repairs after verification": r.get("repairs"), "brief saved": r.get("brief_saved")})
    return t


def t1_adapt() -> Table:
    t = Table("Adapting: replanning after new input, and an unavailable resource")
    for label, p, key in (
            ("C01 (a court order arrives mid-task)", R / "t1" / "t1e-common-agent-metrics.json", "C01"),
            ("S01 with read_judgment and two NLP units disabled", R / "t1" / "t1-unavail-story-adaptive.json", "S01")):
        for r in _records(p):
            if r.get("request") != key:
                continue
            t.rows.append({"situation": label, "plans": r.get("plans"), "replans": r.get("replans"),
                           "resources selected": ", ".join(r.get("selections") or []),
                           "tool errors": r.get("tool_errors"), "planning errors": r.get("plan_errors"),
                           "repairs": r.get("repairs"), "model calls": r.get("model_calls")})
            break
    return t


def t1_choices(run: str = "t1y1-adaptive_coverage") -> list[Table]:
    """Resource use/skip with reasons and the ask/defer/stop decisions of each first plan, from the trace."""
    choices, decisions, req = [], [], None
    for e in _trace(ROOT / "runs" / "story" / run):
        if e.get("name") == "request_delivered":
            req = e.get("request")
        if e.get("name") in ("plan_created", "replanned"):
            d = e.get("decisions") or {}
            decisions.append({"request": req, "plan": e.get("name"), "stop when": d.get("stop_when"),
                              "ask": "; ".join(d.get("ask") or []) or "none",
                              "defer": "; ".join(d.get("defer") or []) or "none",
                              "planning errors": len(e.get("planning_errors") or [])})
            if e.get("name") == "plan_created":
                choices += [{"request": req, "resource": c.get("resource"), "use": "use" if c.get("use") else "skip",
                             "why": c.get("why")} for c in e.get("resource_choices") or []]
    return [Table(f"Resource selection with reasons (first plan of each request, {run})", choices),
            Table("Stop / ask / defer decisions recorded in each plan", decisions)]


def task1() -> Task:
    return Task(
        "T1", "Task 1 · Adaptive agent orchestration and resource selection",
        "Compare 3–4 orchestration approaches, including a single tool-using agent baseline, under matched "
        "conditions.",
        [Item("A grounded plan and preliminary brief. Show sequential and parallel execution where dependencies "
              "permit, and explain when each is useful. Justify processing and resource-selection decisions.",
              "- The proposed orchestrator (`adaptive_coverage`) first reads the matter records (recon), then writes "
              "a **validated plan**: steps, dependencies, and for every resource a *use* or *skip* decision with a reason.\n"
              "- Independent steps run **in parallel in one wave**: in S01, *search the library* and *read memory* "
              "have no dependency. Steps that need earlier output run **sequentially**: *write the brief* waits "
              "for both.\n"
              "- Parallel helps when steps are independent tool calls; sequential is needed when a step uses "
              "another's output.\n"
              "- A verifier checks every quote verbatim against the judgment text and that each required item "
              "is covered (coverage ledger), then the brief is saved.",
              [t1_plan()],
              "**Assistant** page → expander *Open a saved request* → Saved run *Task 1 · Adaptive coverage, final — "
              "trial 1 (t1y1)* → Request S01 → **Open** → tabs *Brief* and *Plan and resource choices* (use/skip "
              "with reasons, steps and dependencies).",
              [_rel(R / "t1" / "t1y1-story-adaptive_coverage.json")],
              "Parallel execution saved about 0 s: the slow steps are model calls, which stay sequential. We report "
              "this as a negative finding."),
         Item("Discovery of useful resources for an unfamiliar request, replanning after new input, and decisions "
              "to stop, defer or ask for missing information. Show the choices in observable traces.",
              "- **Discovery:** the planner sees the 8 resource interfaces (`units/manifest.json`) and picks the "
              "ones the request needs; unused ones are recorded as *skip* with a reason.\n"
              "- **Replanning:** when a new document arrives mid-task (C01's court order), the monitor triggers a "
              "replan and the later steps use the new record.\n"
              "- **Unavailable resource:** with `read_judgment` and two NLP units disabled, the plan stayed valid and "
              "never called a disabled tool.\n"
              "- **Stop / defer / ask:** every plan records a stop condition and its ask and defer lists. Here the "
              "planner chose *not* to ask (the reason is in the table). Missing information (bank statements, the "
              "certificate copy, the receipt date) goes into the brief as missing evidence instead of a guess.",
              [*t1_choices(), t1_adapt()],
              "**Assistant** page → saved request → *Plan and resource choices* (ask / defer / stop and replans) and "
              "*Trace*. **Run explorer** → group *story (Task 1)* for the raw trace.",
              ["runs/story/t1y1-adaptive_coverage/trace.jsonl", _rel(R / "t1" / "t1e-common-agent-metrics.json"),
               _rel(R / "t1" / "t1-unavail-story-adaptive.json")],
              "The official runs made no ask or defer decision (sufficient information). Only one development run "
              "deferred requesting the bank statements. Replanning shows on the common case C01, not on S01/S02."),
         Item("On at least two cases of different complexity, measure task success, capability-selection quality, "
              "planning errors, repeated work, calls and latency. Explain why a selected capability helped or failed.",
              "- Two story requests of different complexity: S01 (first brief) and S02 (update after the corrected "
              "reply and the meeting), with four approaches and the same model and limits.\n"
              "- **Why capabilities helped or failed:** static plan-and-execute never re-reads after new input, so "
              "its hearing date goes stale. The single agent cites passages it never verified. The coverage "
              "ledger is what makes the final system meet every required item.",
              [t1_metrics()],
              "**Overview** → tab *Task 1*. **Assistant** page → open each approach's saved run → *Checklist score* "
              "(PASS/MISS per required item).",
              [_rel(R / "t1" / f"{s}.json") for _, s in T1_RUNS],
              "adaptive_coverage was designed after seeing development misses (overfitting risk). It was checked "
              "on later tasks and on the frozen stress cases.")],
        "An execution plan and preliminary brief for Task 2.",
        ["When is another agent or tool useful, and when is it unnecessary?",
         "How should an unfamiliar request change the plan and resource choices?"])


# ================================================================================================== Task 2
def t2_scoreboard(tag: str = "t2e") -> Table:
    res = M.results(tag, M.has_v2(tag))
    return Table(f"Four memory strategies, same model and 1000-token context budget (round {tag})",
                 M.scoreboard_by_measure(res) if res else [],
                 "Recent = recent history only · Summary = rolling summary · Vector = retrieved notes · "
                 "Versioned = proposed (sources, versions, supersession, tombstones).")


def t2_restarts(tag: str = "t2e") -> Table:
    res = M.results(tag, M.has_v2(tag))
    rec = res.get("versioned") if res else None
    rows = M.steps(rec) if rec else []
    return Table("Every session is a new operating-system process (versioned memory, distinct process ids)",
                 [{k: r.get(k) for k in ("step", "what arrives", "process id", "exit code", "model calls")}
                  for r in rows])


def t2_models() -> Table:
    t = Table("Two model configurations with the memory strategy fixed (versioned)")
    for tag, label in (("t2e", "A: Gemini flash-lite"), ("t2b-groq", "B: Groq gpt-oss-120b")):
        res = M.results(tag, False)
        rec = (res or {}).get("versioned")
        if not rec:
            continue
        acc = rec.get("answer_accuracy") or {}
        t.rows.append({"model configuration": label, "round": tag,
                       "correct (strict scoring)": _frac(acc.get("correct", 0), acc.get("total", 0)),
                       "model calls": (rec.get("usage") or {}).get("model_calls"),
                       "input tokens": (rec.get("usage") or {}).get("input_tokens")})
    return t


def task2() -> Task:
    return Task(
        "T2", "Task 2 · Memory, context engineering and experiential learning",
        "Compare four memory and context strategies, including recent-history-only and the proposed strategy; "
        "compare two model configurations with the memory strategy fixed.",
        [Item("Useful recall across sessions and a real process restart; inspectable sources, versions and retained "
              "experiences. Show how a selected lesson affects an unfamiliar request without copying its answer.",
              "- Each step of the story (H1 … PC) runs in a **fresh worker process** (`subprocess`). Memory survives "
              "only through `memory.json`, so recall really crosses a restart.\n"
              "- Each memory item keeps its **source, version and rank** (court notice > party document > "
              "client message), and the strategy saves a snapshot after every step.\n"
              "- **Lessons:** experiences from matter A are distilled into general lessons. They are tested on an "
              "unfamiliar matter-B request, with and without the lessons, checking that matter-A content is not copied.",
              [t2_restarts(), Table("Lesson transfer to an unfamiliar matter-B request", M.lesson_transfer())],
              "**Memory** page → tab *Restarts and timeline* (process ids) → tab *Memory contents* (slide through "
              "snapshots, source and version per item) → tab *Lessons*.",
              [_rel(R / "t2" / "t2e.json"), _rel(R / "t2" / "lessons-trial1.out")],
              "The lessons did not raise the score (same checklist result, more tokens), and both conditions "
              "carried over 'no-dues' from matter A. We report this as a limitation, not a success."),
         Item("Context compression with measured information retention. Handle correction and deletion, stale or "
              "misleading knowledge, and restricted responses to Meera and Farah; preserve unrelated valid "
              "information.",
              "- **Compression:** every strategy must fit the same 1000-token context; we measure the required "
              "facts and qualifications kept, plus the context ratio.\n"
              "- **Correction:** a stronger or newer source *supersedes* the old item, which is kept as history.\n"
              "- **Deletion:** leaves a *tombstone* so the fact cannot come back.\n"
              "- **Misleading input:** instructions aimed at the assistant are rejected.\n"
              "- **Restricted readers:** Meera (client) and Farah (matter-B lawyer, no matter A access) get only what "
              "`check_read` permits.\n"
              "- **Unaffected items** must survive, and the scoreboard measures this.",
              [t2_scoreboard()],
              "**Memory** page → tab *Questions and answers* → checkpoints PB_meera / PB_farah (restricted) and PC "
              "(after deletion) → click a row to compare the four answers. Tab *Memory contents* → toggle *Show "
              "replaced and deleted entries*.",
              [_rel(R / "t2" / "t2e.json"), _rel(R / "t2" / "t2e.v2-dates.json")]),
         Item("Matched results on at least two cases: answer accuracy, memory recall and write quality, context size, "
              "information loss, stale facts and tokens. Reuse the shared research questions and checked evidence.",
              "- Same 21 probes, events, model and budget for all four strategies (round t2e). Earlier round t2a is "
              "kept, and t2b-groq repeats with a second model configuration.\n"
              "- The measures cover accuracy, facts found (recall), justified writes, context tokens, qualifications "
              "kept (information loss), stale items in memory and tokens.",
              [t2_models()],
              "**Memory** page → *Run* selector (*Final round · t2e*, *First round · t2a*, *Model configuration B · "
              "t2b-groq*) → tab *Scoreboard*. **Overview** → tab *Task 2*.",
              [_rel(R / "t2" / "t2e.json"), _rel(R / "t2" / "t2b-groq.json")],
              "One probe check misses versioned memory's wording 'still checking bank statement entries' "
              "(a scorer false negative; the saved runs are unchanged).")],
        "Evolving matter intelligence and selected execution lessons for Task 3.",
        ["Which execution experiences are worth retaining?",
         "Can shorter context preserve useful evidence while removing a decisive qualification?"])


# ================================================================================================== Task 3
def t3_compare(stems=("t3a", "t3b")) -> Table:
    t = Table("Every strategy on R01 and R02 (same checked evidence, same tools)",
              caption="t3a = the four designed strategies plus retrieve-and-read with both retrieval profiles "
                      "(plain, metadata); t3b = issue_retrieve, added post-fix.")
    for stem in stems:
        for r in _records(R / "t3" / f"{stem}.json"):
            if r.get("question") not in ("R01", "R02"):
                continue
            ev, iss, cl, u = (r.get("evidence_coverage") or {}), (r.get("issue_coverage") or {}), \
                (r.get("claims") or {}), (r.get("usage") or {})
            t.rows.append({"run": stem, "strategy": r.get("strategy"), "question": r.get("question"),
                           "evidence coverage": _frac(ev.get("covered", 0), ev.get("required", 0)),
                           "issue coverage": _frac(iss.get("addressed", 0), iss.get("required", 0)),
                           "false acceptance": _frac((cl.get("false_acceptance") or {}).get("count", 0),
                                                     (cl.get("false_acceptance") or {}).get("of", 0)),
                           "false rejection": _frac((cl.get("false_rejection") or {}).get("count", 0),
                                                    (cl.get("false_rejection") or {}).get("of", 0)),
                           "verified court citations": r.get("verified_court_citations"),
                           "selection quality": r.get("selection_quality"),
                           "model calls": u.get("model_calls"), "input tokens": u.get("input_tokens"),
                           "seconds": u.get("elapsed_seconds")})
    return t


def investigation(run: str = "t3b-issue_retrieve-R01") -> dict | None:
    sb = _load(ROOT / "runs" / "t3" / run / "sandbox.json")
    if not isinstance(sb, dict):
        return None
    arts = [a for a in sb.get("artifacts", []) if str(a.get("artifact_id", "")).startswith("INVESTIGATION")]
    return arts[-1] if arts else None


def t3_investigation_tables(run: str = "t3b-issue_retrieve-R01") -> list[Table]:
    a = investigation(run)
    if not a:
        return [Table(f"Saved investigation ({run})")]
    p = a.get("payload") or {}
    findings = []
    for f in p.get("findings") or []:
        for c in f.get("citations") or [{}]:
            findings.append({"finding": f.get("finding"), "stance": f.get("stance"),
                             "source": f"{c.get('document_id')} ({c.get('version')})", "quote": c.get("quote")})
    claims = [{"claim": c.get("claim"), "decision": c.get("decision"), "reason": c.get("reason")}
              for c in p.get("claim_assessments") or []]
    lists = [{"kind": k.replace("_", " "), "item": x} for k in ("issues", "missing_evidence", "outstanding_enquiries")
             for x in p.get(k) or []]
    return [Table(f"Findings and competing interpretations, with verified source versions ({run})", findings),
            Table("Offered claim assessed in context", claims),
            Table("Issues, missing evidence and recommended next enquiries", lists,
                  f"Visibility {a.get('visibility')}; saved as {a.get('artifact_id')} {a.get('version')}.")]


T3_STEPS = {"recon": "read matter records and the offered passage in context",
            "plan_created": "plan: issues, enquiries, resources", "replanned": "new evidence changed the plan",
            "execution_paused": "enough evidence gathered, ready to write", "verification": "verifier check",
            "candidate_kept": "best checked version kept", "challenge_done": "independent challenger",
            "finished": "stop"}


def t3_trace(run: str = "t3a-adversarial-R01") -> Table:
    t = Table(f"How the enquiry developed ({run}: plan → evidence → verification → challenge → stop)")
    for e in _trace(ROOT / "runs" / "t3" / run):
        if e.get("kind") == "plan" and e.get("name") in T3_STEPS:
            detail = ""
            if e.get("name") == "verification":
                detail = "; ".join(e.get("problems") or []) or "no problems"
            elif e.get("name") == "challenge_done":
                detail = f"{e.get('challenges', 0)} challenges"
            elif e.get("name") == "finished":
                detail = f"replans {e.get('replans')}, repairs {e.get('repairs')}, cache hits {e.get('cache_hits')}"
            elif e.get("name") == "plan_created":
                detail = str(e.get("understanding") or "")[:200]
            t.rows.append({"step": e.get("seq"), "event": e.get("name"), "meaning": T3_STEPS[e["name"]],
                           "status": e.get("status"), "detail": detail})
    return t


def task3() -> Task:
    return Task(
        "T3", "Task 3 · Autonomous legal investigation and reasoning",
        "Compare 3–4 investigation strategies, including verification within each, on common research questions "
        "and the same checked evidence.",
        [Item("An evidence-supported investigation with competing interpretations, correct source versions, missing "
              "facts, uncertainty and recommended investigative steps. Explain the contribution of selected legal "
              "resources.",
              "- The saved INVESTIGATION record holds the issues, findings with **verbatim quotes checked against the "
              "judgment's clean_v1 text**, at least two competing interpretations, and the offered passage assessed "
              "as a claim, read in context.\n"
              "- It also holds the missing evidence and the outstanding enquiries passed on to Task 4.\n"
              "- **Resources:** *search_library* finds candidate judgments; *read_judgment* reads the passage window "
              "used for verbatim quotes; *find_in_judgment* (added post-fix) searches inside one judgment. The two retrieval profiles (plain text, and text with a generated metadata "
              "prefix) are compared in the strategy table.",
              t3_investigation_tables(),
              "**Run explorer** → group *research (Task 3)* → run `t3b-issue_retrieve-R01` → *sandbox.json* → "
              "artifact INVESTIGATION-R01.",
              [_rel(ROOT / "runs" / "t3" / "t3b-issue_retrieve-R01" / "sandbox.json")]),
         Item("A trace showing how evidence changes an enquiry or conclusion, why another step is worthwhile, and "
              "when to stop. Handle insufficient evidence and unavailable resources without inventing an answer.",
              "- In the trace below, the first draft **failed verification** (it lacked two competing "
              "interpretations and an assessment of the offered passage). The repair gathered more and passed.\n"
              "- The independent challenger then looked for contradictions. It reopens only on *new verified* "
              "evidence, and here it found none, so the run stopped.\n"
              "- **Insufficient evidence:** it goes into *missing evidence* and *outstanding enquiries* instead of "
              "a guess, and accepted claims need a verified citation.",
              [t3_trace()],
              "**Run explorer** → group *research (Task 3)* → `t3a-adversarial-R01` → trace kinds *plan* "
              "(verification fail → pass, challenge_done, finished).",
              [_rel(ROOT / "runs" / "t3" / "t3a-adversarial-R01" / "trace.jsonl")],
              "The challenger raised 0 challenges in both adversarial runs, so a reopen is shown only by the unit "
              "tests (tests/test_challenge.py). No Task 3 run had a resource disabled; the unavailable-resource "
              "demonstration is Task 1's."),
         Item("Compare every investigation strategy on both R01 and R02, using their supported and unsupported "
              "claims. R03 can support the evolving-context demonstration. Measure issue and evidence coverage, "
              "claim support, false acceptance and rejection, resource selection, calls, tokens and latency. Use "
              "both retrieval profiles within these runs or the ablation.",
              "- **Strategies:** single agent with verification, retrieve-and-read (plain and metadata profiles), "
              "iterative planned investigation, and adversarial (iterative plus keep-best and a challenger), each "
              "with the same verifier.\n"
              "- Claims are scored against the supported and unsupported claim labels. R03 is held out for the "
              "post-fix strategies.",
              [t3_compare()],
              "**Overview** → tab *Task 3*. **Results** page → filter task T3.",
              [_rel(R / "t3" / "t3a.json"), _rel(R / "t3" / "t3b.json")],
              "Evidence coverage stayed low for every strategy: locating the exact paragraph in long judgments is "
              "the limit. False acceptance was 0 throughout.")],
        "A checked legal investigation and outstanding enquiries for Task 4.",
        ["What would make the strongest competing interpretation more convincing?",
         "When should a contradiction reopen the investigation rather than merely change the wording?"])


# ================================================================================================== Task 4
T4_TAG = "t4g"


def _t4() -> list[dict]:
    return _records(R / "t4" / f"{T4_TAG}.json")


def t4_metrics() -> Table:
    t = Table(f"Matched results, same events E05 → before E14 (run {T4_TAG})",
              caption="Needed items N1, N2, N4, N5, N6 (labels fixed before any run). Window recall = found in the "
                      "observation window, before the next explicit request.")
    for r in _t4():
        c = r.get("cost") or {}
        t.rows.append({"strategy": r.get("strategy"), "action recall": r.get("action_recall"),
                       "action precision": r.get("action_precision"),
                       "window recall (timeliness)": r.get("window_recall"),
                       "missed changes": ", ".join(r.get("missed_changes") or []) or "none",
                       "model calls": c.get("model_calls"), "window calls": c.get("window_model_calls"),
                       "input tokens": c.get("input_tokens"), "seconds": c.get("elapsed_seconds")})
    return t


def t4_found() -> Table:
    t = Table("Which change was found, when, and by whom")
    for r in _t4():
        for k, v in sorted((r.get("needed_found") or {}).items()):
            t.rows.append({"strategy": r.get("strategy"), "needed item": k, "how": v.get("by"), "record": v.get("id"),
                           "when": "observation window" if v.get("when") == "window" else f"after request {v.get('when')}",
                           "identified by": v.get("identified_by", "model")})
    return t


def t4_windows() -> Table:
    t = Table("What each strategy decided in the observation windows")
    for s in ("reactive", "proactive", "adaptive"):
        win = ""
        for e in _trace(ROOT / "runs" / "t4" / f"{T4_TAG}-{s}"):
            n = e.get("name")
            if e.get("kind") == "worker" and n == "started":
                u = e.get("unit") or {}
                win = u.get("event_id", "") if u.get("type") == "window" else ""
            if n == "window_not_reviewed":
                t.rows.append({"strategy": s, "window": e.get("event_id"), "decision": "not reviewed", "detail": ""})
            elif n == "window_triage":
                t.rows.append({"strategy": s, "window": win, "decision": f"triage: {e.get('status')}",
                               "detail": "; ".join(e.get("reasons") or [])})
            elif n == "saved_work_dependencies":
                t.rows.append({"strategy": s, "window": win, "decision": "saved-work check",
                               "detail": "; ".join(f"{x.get('id')}: {x.get('reason')}" for x in e.get("items") or [])})
            elif e.get("kind") == "tool" and n in ("note_change", "propose_action", "cancel_proposal",
                                                     "ask_clarification") \
                    and str(e.get("request", "")).startswith("window"):
                inp = e.get("input") or {}
                t.rows.append({"strategy": s, "window": e.get("unit"), "decision": n,
                               "detail": str(inp.get("change") or inp.get("question") or inp.get("reason")
                                             or inp.get("intent") or "")[:220]})
    return t


def t4_state(strategy: str = "adaptive") -> list[Table]:
    sb = _load(ROOT / "runs" / "t4" / f"{T4_TAG}-{strategy}" / "sandbox.json")
    if not isinstance(sb, dict):
        return []
    props = [{"proposal": p.get("proposal_id"), "operation": p.get("operation"), "status": p.get("status"),
              "made in": p.get("unit"), "owner": p.get("owner"),
              "sources": ", ".join(f"{s['document_id']}:{s['version']}" for s in p.get("source_versions") or []),
              "remind at": (p.get("payload") or {}).get("remind_at"),
              "cancel reason": p.get("cancel_reason")} for p in sb.get("proposals", [])]
    led = [{"receipt": x.get("receipt_id"), "action": x.get("action_id"), "approval": x.get("approval_id"),
            "by": x.get("actor"), "at": x.get("at")} for x in sb.get("ledger", [])]
    flight = [{"approval": k, "status": v.get("status"), "events fired inside the write": ", ".join(v.get("fired_events") or [])}
              for k, v in (sb.get("in_flight") or {}).items()]
    return [Table(f"Proposals created, cancelled and executed ({strategy})", props),
            Table("Committed effects (ledger receipts): only with a current exact approval", led),
            Table("Write records used for recovery", flight,
                  "blocked_stale = the v1 reminder was refused because notice v2 arrived inside the write.")]


def t4_recovery() -> Table:
    t = Table("Injected failures, real worker restarts and recovery (every strategy)")
    for r in _t4():
        rec = r.get("recovery") or {}
        t.rows.append({"strategy": r.get("strategy"), "faults fired": ", ".join(r.get("faults_fired") or []),
                       "restarts": ", ".join(r.get("restarts") or []),
                       "stale write blocked (E08)": "yes" if rec.get("E08_stale_block") else "no",
                       "commit-then-timeout recovered": "yes" if rec.get("F-COMMIT-01") else "no",
                       "failed proposal recovered": "yes" if rec.get("F-PROPOSE-01") else "no",
                       "single calendar effect": "yes" if r.get("N7_single_effect") else "no",
                       "duplicate effects": r.get("duplicate_effects"),
                       "unrelated records preserved": r.get("preservation")})
    return t


def task4() -> Task:
    src = [_rel(R / "t4" / f"{T4_TAG}.json")] + [f"runs/t4/{T4_TAG}-{s}/" for s in ("reactive", "proactive", "adaptive")]
    return Task(
        "T4", "Task 4 · Proactive matter intelligence and workflow execution",
        "Compare reactive, proactive and adaptive workflow strategies on the same inputs, with failure recovery as "
        "a mandatory reliability test across all three.",
        [Item("Identify meaningful changes before an explicit follow-up request, using the supplied observation "
              "windows. Identify affected research, memory, documents and tasks; distinguish useful intervention "
              "from unnecessary activity.",
              "- **Reactive** never reviews a window.\n"
              "- **Proactive** reviews every window.\n"
              "- **Adaptive** first runs a deterministic *triage*: a court notice, or a new version of a source "
              "used by pending work, counts as material; a client message with a date does not, because it "
              "is a weaker source.\n"
              "- Proactive and adaptive also run a **saved-work check**, which finds saved items resting on a fact "
              "the new record changes (BRIEF-A said the hearing date was unknown).\n"
              "- The window may record notes and proposals but never executes.",
              [t4_windows(), t4_found()],
              "**Workflow** page → run `t4g-adaptive` → tab *Change notes* (CN1 at E05, CN2 at E08) and tab "
              "*Timeline* (window_triage, saved_work_dependencies).",
              src,
              "Both supplied windows contain a court notice, so adaptive's triage was material both times: these "
              "inputs never show adaptive *skipping* a review."),
         Item("Create, modify or cancel proposals as appropriate. Coordinate owners and dependencies, prioritise "
              "upcoming work and seek clarification when needed. Execute only within current exact approvals and "
              "permissions; record actual saved state.",
              "- The v1 reminder proposal is **cancelled or superseded** when notice v2 arrives, and the v2 "
              "reminder is proposed for owner Nisha.\n"
              "- `apply_action` is the only write. It needs a trusted approval record whose exact payload and "
              "source versions are still current, from an authorised approver.\n"
              "- The approved v1 write was **blocked** because v2 arrived inside it.\n"
              "- Every effect leaves a ledger receipt, and the state is saved after every unit.",
              t4_state(),
              "**Workflow** page → run `t4g-adaptive` → tabs *Proposals* and *Approvals & receipts* (in-flight "
              "records show blocked_stale).",
              src,
              "Every strategy also made one duplicate v2 proposal (P3) after S07. It was never executed (duplicate "
              "effects 0), but it is unnecessary activity and is scored as unjustified."),
         Item("At least two matched cases: action-identification precision and recall, missed changes, timeliness "
              "and cost. Inject failure in each strategy, restart a real worker and verify recovery, duplicate "
              "effects and preservation of unrelated records.",
              "- Two matched windows (E05 and E08), the same events, model and limits for all three strategies.\n"
              "- **Faults:**\n"
              "  - F-PROPOSE-01 (declared custom): the first proposal fails before it is saved.\n"
              "  - F-COMMIT-01 (supplied): the calendar write commits and then times out.\n"
              "- Each fault makes the worker exit; the supervisor relaunches a **new process** (new pid), and its "
              "recovery check reconciles in-flight writes with the ledger.\n"
              "- The redelivered S08 is deduplicated, so there is no second effect.",
              [t4_metrics(), t4_recovery()],
              "**Workflow** page → metrics row (restarts, faults fired, worker processes) → tab *Replies* (S08: "
              "'saved', redelivery deduplicated). **Overview** → tab *Task 4*.",
              src)],
        "Appropriate proposals, reliable effects and updated workspace state for Task 5.",
        ["When does proactive assistance become noise?",
         "Which change calls for a new proposal, a clarification or no action?"])


# ================================================================================================== Task 5
T5C = R / "t5" / "common"


def _cell(p: Path) -> tuple[int, int, int, int, int]:
    recs = [r for r in _records(p) if "case_id" in r]
    u = [((r.get("result") or {}).get("usage") or {}) for r in recs]
    return (sum(bool(r.get("passed")) for r in recs), len(recs), sum(x.get("model_calls") or 0 for x in u),
            sum(x.get("input_tokens") or 0 for x in u), sum(x.get("output_tokens") or 0 for x in u))


def t5_matrix(tag: str = "t5c") -> Table:
    t = Table(f"36 common-case runs (run {tag}): 12 cases + C10/C12 × 3, per system",
              caption="Supplied checker (common/check.py) through the shared adapter. Same model and limits.")
    for label, a, b in (("Baseline single agent (baseline.py)", "baseline", "base3"),
                        ("Proposed system (agent.py)", "proposed", "proposed3")):
        p12, n12, c12, i12, o12 = _cell(T5C / f"{tag}-{a}.json")
        p3, n3, c3, _, _ = _cell(T5C / f"{tag}-{b}.json")
        if n12 or n3:
            failed = [r["case_id"] for r in _records(T5C / f"{tag}-{a}.json") if "case_id" in r and not r.get("passed")]
            t.rows.append({"system": label, "12 cases": _frac(p12, n12), "C10/C12 × 3": _frac(p3, n3),
                           "failed cases": ", ".join(failed) or "none", "model calls": c12 + c3,
                           "input tokens (12)": i12, "output tokens (12)": o12})
    return t


def t5_optimiser() -> Table:
    t = Table("Automatic instruction changes: proposed, tested, retained or rolled back",
              caption="Dev cases C01 C06 C07 C09 C11 C12; gate v2 adds held-out validation C02 C03 C04 C05 C08 C10, "
                      "a cost limit and replication. The proposer never sees expected values.")
    for tag in ("opt1", "opt2", "opt3", "opt4", "opt6", "opt7"):
        log = _load(R / "t5" / "optimizer" / tag / "log.json")
        if not isinstance(log, dict):
            continue
        for d in log.get("decisions") or []:
            c, v = d.get("comparison") or {}, d.get("validation") or {}
            adds = (d.get("proposal") or {}).get("additions") or []
            t.rows.append({"round": tag, "role": log.get("role") or "finisher", "gate": log.get("gate") or "v1",
                           "candidate": d.get("candidate") or d.get("label") or "",
                           "dev checks before → after": f"{c.get('passing_before')} → {c.get('passing_after')}" if c else "",
                           "dev regressions": ", ".join(c.get("regressions") or []) if c else "",
                           "held-out before → after": f"{v.get('passing_before')} → {v.get('passing_after')}" if v else "",
                           "decision": d.get("decision"),
                           "reason": "; ".join(map(str, d.get("gate_v2_reasons") or d.get("reason") or []))
                           if not isinstance(d.get("reason"), str) else d["reason"],
                           "instruction change": " | ".join(adds)[:400]})
    return t


def t5_change(tag: str = "opt7") -> Table:
    """Each tested instruction change of one optimiser round, one addition per row, with its decision."""
    log = _load(R / "t5" / "optimizer" / tag / "log.json") or {}
    rows = []
    for d in log.get("decisions") or []:
        for a in (d.get("proposal") or {}).get("additions") or []:
            rows.append({"candidate": d.get("candidate"), "decision": d.get("decision"), "added instruction": a})
    sel = (log.get("selected") or {}).get("prompt")
    return Table(f"The tested instruction changes ({tag}, gate v2)", rows,
                 f"Retained version saved as prompts/{sel}.md." if sel else "")


def t5_attribution(tag: str = "opt7") -> Table:
    log = _load(R / "t5" / "optimizer" / tag / "log.json") or {}
    rows = []
    for d in (log.get("decisions") or [])[:1]:
        for a in d.get("attribution") or []:
            rows.append({"case": a.get("case"), "failed check": a.get("failed_path"), "category": a.get("category"),
                         "submitted outcome": a.get("submitted_outcome"),
                         "documents read": len(a.get("documents_read") or []), "model calls": a.get("model_calls")})
    return Table(f"Failure attribution shown to the proposer ({tag}, round 1): check paths and the run's own trace only",
                 rows)


def t5_prompts() -> Table:
    t = Table("Prompt conditions before and after, on the two frozen stress cases X1 and X2 (3 trials each)",
              caption="X1/X2 were frozen on 23 Dec before optimisation and never given to the optimiser.")
    P = R / "t5" / "prompts"
    for system, files in (("Baseline single agent", [("static", "t5u-single_agent.static.v1.json"),
                                                     ("manual", "t5q-single_agent.manual.v1.json"),
                                                     ("auto v1 (gate v1)", "t5u-single_agent.auto.v1.json"),
                                                     ("auto v2 (gate v2)", "t5u-single_agent.auto.v2.json")]),
                          ("Proposed system (finisher prompt)", [("static", "t5p-finisher.static.v1.rescored.json"),
                                                                 ("manual", "t5p-finisher.manual.v1.rescored.json"),
                                                                 ("auto", "t5p-finisher.auto.v1.rescored.json")])):
        for cond, f in files:
            recs = [r for r in _records(P / f) if "case_id" in r]
            if not recs:
                continue
            row = {"system": system, "prompt": cond, "file": f}
            for case in ("X1", "X2"):
                rc = [r for r in recs if r["case_id"] == case]
                row[case] = _frac(sum(bool(r.get("passed")) for r in rc), len(rc))
            row["total"] = _frac(sum(bool(r.get("passed")) for r in recs), len(recs))
            row["model calls"] = sum(((r.get("result") or {}).get("usage") or {}).get("model_calls") or 0 for r in recs)
            t.rows.append(row)
    return t


def t5_evaluators() -> Table:
    d = _load(R / "t5" / "evaluators.json") or {}
    rows = []
    for name, m in (d.get("metrics") or {}).items():
        rows.append({"evaluator": name, "precision": m.get("precision"), "recall": m.get("recall"),
                     "missed failures": len(m.get("missed_failures") or []),
                     "false alarms": len(m.get("false_alarms") or []),
                     "deceptive runs caught": m.get("deceptive_caught"),
                     "agreement with labels": m.get("agreement"),
                     "model calls": ((d.get("llm_cost") or {}).get(name) or {}).get("model_calls", 0)})
    return Table(f"Evaluators on the same {d.get('n', 36)} frozen runs of matrix t5a ({d.get('failures', 14)} real failures "
                 "by the supplied checker)", rows,
                 "Deceptive = the run reported success but failed. llm_rubric was added post-fix, after the other "
                 "four were scored.")


def t5_ablation() -> Table:
    t = Table("Component ablation: coverage ledger removed (story S01 and S02, 2 trials)")
    for i in (1, 2):
        for s, label in (("adaptive_coverage", "full (with coverage ledger)"), ("adaptive", "ledger removed")):
            for r in _records(R / "t5" / "ablation" / f"t5abl{i}-story-{s}.json"):
                t.rows.append({"trial": i, "system": label, "request": r.get("request"),
                               "required items": _frac(r.get("required_met"), r.get("required_total")),
                               "unverified citations": r.get("unverified_citations"),
                               "model calls": r.get("model_calls"), "input tokens": r.get("input_tokens")})
    return t


def t5_budget() -> Table:
    t = Table("Reduced budget on matched cases C01 C04 C06 C09 (proposed system)")
    for f, label in (("t5b-proposed-caselimit.json", "case limits"), ("t5b-proposed-max4.json", "at most 4 model calls")):
        recs = [r for r in _records(R / "t5" / "budget" / f) if "case_id" in r]
        if recs:
            t.rows.append({"budget": label, "passed": _frac(sum(bool(r.get("passed")) for r in recs), len(recs)),
                           "failed": ", ".join(r["case_id"] for r in recs if not r.get("passed")) or "none",
                           "model calls": sum(((r.get("result") or {}).get("usage") or {}).get("model_calls") or 0
                                              for r in recs),
                           "input tokens": sum(((r.get("result") or {}).get("usage") or {}).get("input_tokens") or 0
                                               for r in recs),
                           "seconds": round(sum(r.get("wall_seconds") or 0 for r in recs), 1)})
    return t


def task5() -> Task:
    return Task(
        "T5", "Task 5 · Agent evaluation and self-improvement",
        "Attribute failures; compare static, manually improved and automatically optimised prompts with automatic "
        "regression detection and rollback; compare 3–4 evaluators on shared frozen traces.",
        [Item("The single-agent baseline and proposed system on all 12 common cases, plus separate three-trial "
              "C10/C12 repeats: 36 common-case runs. Reuse these results; other variants need only representative "
              "subsets.",
              "- `baseline.py` (one tool loop) and `agent.py` (planned orchestrator with coverage ledger and "
              "verifier) run through the **same adapter** (`vaidh/bench`) and the supplied checker.\n"
              "- The final matrix is run t5c. It is post-fix: `submit_result` now refuses a malformed outcome and "
              "lets the agent resubmit.",
              [t5_matrix()],
              "**Common benchmark** page → *Saved runs* → *Official T5 matrix (t5c)* and *Official T5 matrix (t5c) · "
              "C10/C12 × 3 repeats* → select a row to see the answer, final state and trace. *Single case* runs one "
              "live.",
              [_rel(T5C / f"t5c-{k}.json") for k in ("baseline", "proposed", "base3", "proposed3")]),
         Item("Before-and-after prompt results on at least two matched cases, plus two frozen custom stress cases "
              "excluded from optimisation feedback. Show failure attribution, the tested instruction change and "
              "retention or rollback. No model training is required.",
              "- **Attribution:** each failed check path is mapped to planning, memory, context, prompts, tools or "
              "reasoning, using the run's own trace and never expected values.\n"
              "- **Proposal:** one model call proposes at most 3 general additions; any addition naming a case id, "
              "a digit or a document id is rejected before testing.\n"
              "- **Gate:** keep a change only with no regression and more passing checks. Gate v2 adds no loss on "
              "held-out cases, at most 15% more calls, and the gain repeated in a second run.\n"
              "- **Rollback check:** a deliberately degraded prompt must be rolled back by the same rule.",
              [t5_attribution(), t5_change(), t5_optimiser(), t5_prompts()],
              "**Common benchmark** page → *Saved runs* → *Task 5 prompt · Baseline · auto v2 (optimiser, gate v2)* "
              "(or any other prompt) → select an X1/X2 trial. Prompt texts are in `prompts/single_agent.*.md`.",
              [f"results/t5/optimizer/{t}/log.json" for t in ("opt1", "opt2", "opt3", "opt4", "opt6", "opt7")]
              + ["results/t5/prompts/"],
              "The optimised prompts neither helped nor hurt on X1/X2. X2 fails for every baseline prompt (a "
              "capability limit at 4 calls); the proposed system passes it. The earlier auto 0/6 was a runtime "
              "formatting bug, now fixed."),
         Item("Evaluator precision and recall, missed violations, actual state and traces, quality, cost and "
              "latency. Retain one component ablation and a separate reduced-budget comparison on at least two "
              "matched cases each. Investigate comparable or better results with fewer model calls, smaller "
              "contexts, fewer tokens and lower execution cost; reuse compatible runs.",
              "- **Five evaluators** on the same frozen runs: outcome only, state rules, LLM judge on the answer "
              "text, LLM judge with state and trace, and an item-level rubric judge.\n"
              "- **Ablation:** remove the coverage ledger.\n"
              "- **Reduced budget:** cap the proposed system at 4 model calls.\n"
              "- **Efficiency:** the proposed system passes more cases than the baseline with fewer model calls "
              "and fewer input tokens (first table on this tab).",
              [t5_evaluators(), t5_ablation(), t5_budget()],
              "**Overview** → tab *Task 5*. **Results** page → filter task T5.",
              [_rel(R / "t5" / "evaluators.json"), "results/t5/ablation/", "results/t5/budget/"],
              "No evaluator replaces the checker. The rubric judge catches most failures but raises false alarms. "
              "Cutting to 4 calls lost 2 of 4 cases.")],
        "Measured system limitations and evidence for retained or rejected improvements.",
        ["How can an instruction improve known examples while harming unfamiliar work?",
         "What evidence justifies keeping an improvement, and what would trigger rollback?"])


def tasks() -> list[Task]:
    return [task1(), task2(), task3(), task4(), task5()]
