"""VAIDH legal matter assistant - Streamlit UI over the SAME core as the CLI runners and benchmark adapter.

    python -m streamlit run app.py      (use the Python that has requirements.txt installed)

Pages
  Overview           headline results of every task, read from the saved result files (with their sources)
  What to demonstrate  one tab per task: each requirement quoted from the assignment, the evidence that answers it
                     (read from saved results and runs), where to show it live, and its known limitation
  Assistant          send a request as a trusted actor (permissions enforced in the tools, not the UI);
                     earlier requests can be reopened without model calls
  Memory             Task 2 replay: four memory strategies, answers per checkpoint, memory contents with versions
                     and tombstones, restarts (process ids) and the lessons transfer test
  Workflow           Task 4 replay: events, proposals, approvals, receipts, restarts, recovery
  Common benchmark   one case or all cases through the real adapter (baseline.py / agent.py) and the supplied
                     checker, or any saved run replayed with no model calls
  Run explorer       any saved run: trace timeline, usage, state, snapshots
  Results            results/results.csv and the per-task result files
The UI never reads evaluation-only files; the checker's expected.json is used only by check.py (evaluator side).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

_missing = [m for m in ("openai",) if __import__("importlib.util").util.find_spec(m) is None]
if _missing:
    st.error(f"This Python ({sys.executable}) is missing {', '.join(_missing)}. Every model call would fail. "
             "Start the app with the Python that has the project requirements installed: "
             "`python -m streamlit run app.py` (or `pip install -r requirements.txt` for this Python).")
    st.stop()

from vaidh import config  # noqa: E402

# Live runs from the app wait up to 60 s per model call (the Task 5 setting, design.md amendment 1); free-tier
# Gemini sometimes answers in 20-30 s, and a timed-out call still uses the call budget. An explicit
# VAIDH_LLM_TIMEOUT in the environment or .env wins. Experiment scripts set their own timeout.
os.environ.setdefault("VAIDH_LLM_TIMEOUT", "60")
from vaidh.llm import LLMClient  # noqa: E402
from vaidh.story.fixture import StoryFixture  # noqa: E402
from vaidh.story.runner import SYSTEMS, make_orchestrator  # noqa: E402
from vaidh.story.workspace import StoryState, StoryWorkspace  # noqa: E402
from vaidh.ui import bench as B  # noqa: E402
from vaidh.ui import demonstrate as DG  # noqa: E402
from vaidh.ui import headlines as H  # noqa: E402
from vaidh.ui import memory_runs as M  # noqa: E402
from vaidh.ui import story_runs as SR  # noqa: E402

st.set_page_config(page_title="VAIDH matter assistant", layout="wide")
UI_RUNS = ROOT / "runs" / "ui"
SEEDS = {
    "Fresh matter (story start, before any request)": None,
    "After the updated brief (S02 done; Task 4 seed)": ROOT / "experiments" / "t4" / "seed",
}


@st.cache_resource
def fixture() -> StoryFixture:
    return StoryFixture()


def read_trace(run_dir: Path) -> list[dict]:
    p = run_dir / "trace.jsonl"
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def trace_table(trace: list[dict], kinds: list[str] | None = None) -> pd.DataFrame:
    rows = []
    t0 = trace[0]["ts"] if trace else 0
    for e in trace:
        if kinds and e.get("kind") not in kinds:
            continue
        detail = {k: v for k, v in e.items() if k not in ("seq", "ts", "worker", "kind", "name", "status")}
        rows.append({"seq": e.get("seq"), "t+s": round(e.get("ts", t0) - t0, 2), "worker": e.get("worker"),
                     "kind": e.get("kind"), "name": e.get("name"), "status": e.get("status"),
                     "detail": json.dumps(detail, ensure_ascii=False)[:300]})
    return pd.DataFrame(rows)


def show_json(label: str, obj, expanded: bool = False) -> None:
    with st.expander(label, expanded=expanded):
        st.json(obj)


def source_caption(paths: list[str], note: str = "") -> None:
    st.caption((note + "  \n" if note else "") + "Source: " + " · ".join(f"`{p}`" for p in paths))


# --------------------------------------------------------------------------------------------- pages
def page_overview() -> None:
    st.title("VAIDH matter assistant")
    st.markdown("An agentic assistant for a fictional law firm (matter A, *Aster v Horizon*). One core (tools, "
                "permission checks, verifier, orchestrators, memory and workflow) is shared by this app, the "
                "command-line benchmark adapter and every experiment runner, so what you see here is what was "
                "measured.")
    score = H.benchmark_score()
    if score:
        m = st.columns(4)
        if "proposed" in score:
            p, n = score["proposed"]
            m[0].metric("Proposed system, public cases", f"{p}/{n}", border=True,
                        help="Supplied checker, final matrix t5c")
        if "baseline" in score:
            b, n = score["baseline"]
            m[1].metric("Single-agent baseline", f"{b}/{n}", border=True, help="Same model, cases and limits")
        t4 = {r["strategy"]: r for r in H.workflow().rows}
        if "adaptive" in t4:
            m[2].metric("Workflow precision (adaptive)", t4["adaptive"]["precision"], border=True,
                        help="Task 4, run t4g; 0 duplicate effects, stale write blocked")
        ev = {r["evaluator"]: r for r in H.evaluators().rows}
        if "llm_rubric" in ev:
            m[3].metric("Failures caught by rubric judge", ev["llm_rubric"]["recall (failures caught)"],
                        border=True, help="Task 5 evaluators; the other evaluators caught 1/14")
    st.divider()
    titles = {"T1": "Task 1 · Orchestration", "T2": "Task 2 · Memory", "T3": "Task 3 · Investigation",
              "T4": "Task 4 · Workflow", "T5": "Task 5 · Benchmark and evaluators"}
    heads = H.all_headlines()
    order = ["T1", "T2", "T3", "T4", "T5"]
    tabs = st.tabs([titles[t] for t in order])
    for tab, task in zip(tabs, order):
        with tab:
            for h in [x for x in heads if x.task == task]:
                st.subheader(h.question)
                if not h.available:
                    st.info("No saved result file yet for this headline.")
                    continue
                st.dataframe(pd.DataFrame(h.rows), hide_index=True)
                source_caption(h.sources, h.note)
    st.divider()
    c = st.columns(2)
    with c[0]:
        st.markdown("**How to read these numbers**\n"
                    "- Trials are small (1–3 per setting), so a difference of one item is within noise.\n"
                    "- Runs designed or rerun after seeing scores are labelled **POST-FIX** in "
                    "`results/results.csv`.\n"
                    "- Runs lost to a quota or provider outage are kept and marked *invalid*, never deleted.")
    with c[1]:
        st.markdown("**Evaluation-only files stay on the evaluator side**\n"
                    "- `common/expected.json` is read only by the supplied `check.py`.\n"
                    "- `research/reference_evidence.json` is read only by the Task 3 scorer, after a run.\n"
                    "- Neither reaches the agent, its tools, memory, or the prompt optimiser.")
    st.caption("Full write-up: `results/SUMMARY.md` (also on the Results page) · research behind the fixes: "
               "`docs/research_notes.md`")


def _table(t: "DG.Table") -> None:
    st.markdown(f"**{t.title}**")
    if not t.rows:
        st.info("No saved file for this table yet.")
        return
    df = pd.DataFrame(t.rows)
    wordy = any(isinstance(v, str) and len(v) > 70 for r in t.rows for v in r.values())
    if wordy and len(df) <= 16:          # long text (quotes, reasons): wrap it so it reads in full
        st.table(df.fillna("").astype(str).set_index(df.columns[0]))
    else:
        st.dataframe(df, hide_index=True, height=min(35 * (len(df) + 1) + 3, 460))
    if t.caption:
        st.caption(t.caption)


def page_demonstrate() -> None:
    st.header("What to demonstrate")
    st.caption("Each requirement is quoted from the assignment, followed by what we built, the measured evidence "
               "(read from the saved result files and run folders, no model calls) and where to show it live in "
               "this app.")
    tasks = DG.tasks()
    tabs = st.tabs([t.title.split(" · ")[0] for t in tasks])
    for tab, t in zip(tabs, tasks):
        with tab:
            st.subheader(t.title)
            st.caption(t.challenge)
            for i, it in enumerate(t.items, 1):
                with st.container(border=True):
                    st.markdown(f"#### Requirement {i}")
                    st.markdown(f"> {it.requirement}")
                    st.markdown("**What we built and did**")
                    st.markdown(it.how)
                    for tb in it.tables:
                        _table(tb)
                    if it.live:
                        st.info("**Show it live:** " + it.live)
                    if it.gap:
                        st.warning("**Limitation:** " + it.gap)
                    if it.sources:
                        source_caption(it.sources)
            st.success(f"**Output for the next task:** {t.output}")
            with st.expander("Brainstorming questions (answered in the handwritten report)"):
                for q in t.brainstorm:
                    st.markdown(f"- {q}")


def page_assistant() -> None:
    fx = fixture()
    st.header("Matter assistant")
    st.caption("Requests run through the same workspace, permission checks, verifier and orchestrators as the "
               "story replay. The actor's scope is trusted state; the request text cannot widen it.")
    c1, c2, c3 = st.columns([1, 1, 1])
    actor_id = c1.selectbox("Actor", list(fx.actors), index=list(fx.actors).index("nisha"),
                            format_func=lambda a: f"{fx.actors[a].name} ({a})")
    system = c2.selectbox("Orchestration", list(SYSTEMS), index=list(SYSTEMS).index("adaptive_coverage"))
    seed_name = c3.selectbox("Matter state", list(SEEDS))
    a = fx.actors[actor_id]
    st.info(f"**Trusted scope** - matters {list(a.allowed_matters)}, visibility {list(a.allowed_visibility)}, "
            f"may approve: {a.may_approve}, may execute: {a.may_execute}")
    examples = {r: fx.requests[r]["text"] for r in fx.requests if fx.requests[r]["actor_id"] == actor_id}
    pick = st.selectbox("Story request for this actor (or write your own)", ["(custom)"] + list(examples))
    text = st.text_area("Request", value=examples.get(pick, ""), height=110)
    cols = st.columns(3)
    max_calls = cols[0].number_input("Model-call limit", 3, 20, 20)
    go = cols[1].button("Run request", type="primary", disabled=not text.strip())
    if go:
        run_dir = UI_RUNS / f"{time.strftime('%Y%m%d-%H%M%S')}-{actor_id}"
        run_dir.mkdir(parents=True, exist_ok=True)
        seed = SEEDS[seed_name]
        if seed:
            for f in ("sandbox.json", "controls.json"):
                shutil.copy(seed / f, run_dir / f)
        stt = StoryState(run_dir)
        req = {"request_id": f"UI-{int(time.time())}", "actor_id": actor_id,
               "issued_at": stt.controls.data["clock"], "text": text}
        stt.controls.data["active_actor"] = actor_id
        stt.controls.data["limits"]["max_model_calls_per_request"] = int(max_calls)
        ws = StoryWorkspace(stt, req)
        llm = LLMClient(call_log=run_dir / "llm_calls.jsonl", max_calls=int(max_calls))
        stt.tracer.emit("event", "request_delivered", request=req["request_id"], actor=actor_id, system=system,
                        llm=llm.settings, source="ui")
        t0 = time.time()
        with st.spinner(f"{system} working (model {llm.model}) ..."):
            try:
                make_orchestrator(system, llm).run(ws)
                err = None
            except Exception as e:  # noqa: BLE001 - shown to the user, recorded in the trace
                err = repr(e)
                stt.tracer.emit("worker", "request_error", status="failed", error=err)
        u = llm.usage
        stt.s.setdefault("usage", []).append({"request": req["request_id"], "system": system, "model": llm.model,
                                              "model_calls": u.model_calls, "failed_calls": u.failed_calls,
                                              "tool_calls": ws.tool_calls, "input_tokens": u.input_tokens,
                                              "output_tokens": u.output_tokens,
                                              "elapsed_seconds": round(time.time() - t0, 2), "error": err})
        stt.save()
        st.session_state["last_ui_run"] = str(run_dir)
        st.session_state["last_ui_request"] = req["request_id"]
        if err:
            st.error(err)
    saved = SR.list_runs()
    if saved:
        with st.expander("Open a saved request — official Task 1 runs or earlier app runs (no model calls)",
                         expanded=not st.session_state.get("last_ui_run")):
            c = st.columns([3, 1, 1])
            paths = [str(r.path) for r in saved]
            labels = {str(r.path): r.label for r in saved}
            pick_run = c[0].selectbox("Saved run", paths, format_func=lambda x: labels[x])
            reqs = SR.requests(Path(pick_run))
            pick_req = c[1].selectbox("Request", reqs or ["—"])
            c[2].markdown("<div style='height: 1.75rem'></div>", unsafe_allow_html=True)
            if c[2].button("Open", width="stretch", disabled=not reqs):
                st.session_state["last_ui_run"] = pick_run
                st.session_state["last_ui_request"] = pick_req
    last = st.session_state.get("last_ui_run")
    if last:
        render_story_run(Path(last), st.session_state.get("last_ui_request"))


def render_plan(trace: list[dict]) -> None:
    """The first plan of a request: understanding, resource choices with reasons, steps and decisions."""
    plan = next((e for e in trace if e.get("kind") == "plan" and e.get("name") == "plan_created"), None)
    if not plan:
        st.caption("This approach makes no separate plan (single agent: it chooses each tool as it goes) — "
                   "see the tool calls below.")
        return
    if plan.get("understanding"):
        st.markdown(f"**Understanding.** {plan['understanding']}")
    choices = plan.get("resource_choices") or []
    if choices:
        st.dataframe(pd.DataFrame([{"resource": c.get("resource"), "use": "use" if c.get("use") else "skip",
                                    "reason": c.get("why")} for c in choices]), hide_index=True,
                     column_config={"reason": st.column_config.TextColumn(width="large")})
    steps = plan.get("steps") or []
    if steps:
        st.dataframe(pd.DataFrame([{"step": x.get("id"), "kind": x.get("kind"), "tool": x.get("tool") or "",
                                    "depends on": ", ".join(x.get("depends_on") or x.get("deps") or []) or "—",
                                    "purpose": x.get("purpose") or ""} for x in steps]), hide_index=True)
        st.caption("Steps with no unmet dependency run together in one wave (parallel); the rest wait for their "
                   "inputs (sequential).")
    d = plan.get("decisions") or {}
    if d:
        st.markdown(f"**Decisions** · ask: {', '.join(map(str, d.get('ask') or [])) or 'nothing'} · "
                    f"defer: {', '.join(map(str, d.get('defer') or [])) or 'nothing'} · "
                    f"stop when: {d.get('stop_when') or '—'}")
    replans = [e for e in trace if e.get("name") == "replanned"]
    if replans:
        st.info("Replanned " + ", ".join(f"(revision {e.get('revision')}: {e.get('reason')})" for e in replans))


def render_t1_score(run_dir: Path, request: str) -> None:
    score = SR.t1_score(run_dir, request)
    if not score or not score.get("items"):
        return
    required = SR.required_items(request)
    met, total = score.get("required_met"), score.get("required_total")
    (st.success if score.get("task_success") else st.warning)(
        f"Task 1 checklist: **{met}/{total} required items** met"
        f"{' — task success' if score.get('task_success') else ''} · "
        f"{score.get('unverified_citations', 0)} unverified citations · "
        f"{score.get('verified_court_citations', 0)} verified court citations")
    st.dataframe(_styled(pd.DataFrame([{"item": k, "required": "yes" if k in required else "no",
                                        "met": "PASS" if v else "MISS"} for k, v in score["items"].items()]),
                         ["met"]), hide_index=True)
    st.caption(f"Scored with our own labels (experiments/t1/labels.json, fixed before the runs) · "
               f"source `{score['_source']}`")


def render_story_run(run_dir: Path, request: str | None = None) -> None:
    reqs = SR.requests(run_dir)
    request = request if request in reqs else (reqs[-1] if reqs else None)
    trace = SR.slice_trace(read_trace(run_dir), request) if request else read_trace(run_dir)
    u = SR.usage(run_dir, request) if request else {}
    st.divider()
    st.subheader(f"{request or 'Request'} · {u.get('system', '')}")
    m = st.columns(5)
    m[0].metric("Model calls", u.get("model_calls", "—"))
    m[1].metric("Tool calls", u.get("tool_calls", "—"))
    m[2].metric("Input tokens", u.get("input_tokens", "—"))
    m[3].metric("Output tokens", u.get("output_tokens", "—"))
    m[4].metric("Seconds", f"{float(u['elapsed_seconds']):.1f}" if u.get("elapsed_seconds") else "—")
    t_brief, t_plan, t_score, t_trace = st.tabs(["Brief", "Plan and resource choices", "Checklist score",
                                                 "Trace"])
    with t_brief:
        art = SR.artifact(run_dir, request) if request else None
        if art:
            body = art.get("content") or art.get("text") or ""
            if not body.lstrip().startswith("#"):
                st.markdown(f"#### {art.get('title') or art['artifact_id']}")
            st.caption(f"{art['artifact_id']} {art['version']} · visibility {art.get('visibility')}")
            st.markdown(body)
            c = st.columns(2)
            c[0].markdown("**Missing evidence**\n" + "\n".join(f"- {x}" for x in art.get("missing_evidence") or []))
            c[1].markdown("**Next steps**\n" + "\n".join(f"- {x}" for x in art.get("next_steps") or []))
            show_json("Citations (verified against the sources read)", art.get("citations"))
        else:
            st.info("No brief was saved for this request.")
    with t_plan:
        render_plan(trace)
    with t_score:
        if SR.t1_score(run_dir, request or "") is None:
            st.caption("Not a scored Task 1 run.")
        render_t1_score(run_dir, request or "")
    with t_trace:
        st.markdown("**Plan, verification and repairs**")
        st.dataframe(trace_table([e for e in trace if e.get("kind") == "plan"]), hide_index=True)
        st.markdown("**Tool calls and access decisions**")
        st.dataframe(trace_table(trace, ["tool", "access"]), hide_index=True)
    st.caption(f"Run directory: `{run_dir.relative_to(ROOT).as_posix() if run_dir.is_relative_to(ROOT) else run_dir}`")


def page_workflow() -> None:
    st.header("Workflow: proposals, approvals and recovery (Task 4)")
    st.caption("Each unit (request or observation window) runs in a fresh worker process; the supervisor keeps "
               "the event cursor and fault controls, applies restarts and relaunches workers.")
    runs = sorted([p for p in (ROOT / "runs" / "t4").glob("*") if (p / "sandbox.json").exists()],
                  key=lambda p: p.stat().st_mtime, reverse=True) \
        if (ROOT / "runs" / "t4").exists() else []
    with st.expander("Start a new replay (E05 -> before E14, declared fault + real restarts)"):
        c = st.columns(3)
        strat = c[0].selectbox("Strategy", ["reactive", "proactive", "adaptive"], index=2)
        scripted = c[1].checkbox("Scripted model (offline, no API calls)", value=True)
        if c[2].button("Run replay"):
            d = ROOT / "runs" / "t4" / f"ui-{time.strftime('%H%M%S')}-{strat}{'-scripted' if scripted else ''}"
            env = {**os.environ, "PYTHONUTF8": "1"}
            if scripted:
                env.update({"VAIDH_PROVIDER": "scripted", "VAIDH_SCRIPT": "tests.scripted_workflow:policy"})
            with st.spinner("replaying (one worker process per unit) ..."):
                r = subprocess.run([sys.executable, "-m", "vaidh.workflow.runner", "--strategy", strat,
                                    "--run-dir", str(d.relative_to(ROOT))], cwd=ROOT, env=env,
                                   capture_output=True, text=True)
            st.code(r.stdout[-800:] or r.stderr[-800:])
            runs = [d] + runs
    if not runs:
        st.warning("No Task 4 runs yet.")
        return
    run_dir = Path(st.selectbox("Run", [str(r) for r in runs], format_func=lambda p: Path(p).name))
    sb = json.loads((run_dir / "sandbox.json").read_text(encoding="utf-8"))
    ctl = json.loads((run_dir / "controls.json").read_text(encoding="utf-8"))
    trace = read_trace(run_dir)
    m = st.columns(5)
    m[0].metric("Event cursor", ctl.get("cursor"))
    m[1].metric("Committed effects", len(sb.get("ledger", [])))
    m[2].metric("Restarts", len(ctl.get("restarts", [])))
    m[3].metric("Faults fired", len(ctl.get("fired_faults", [])))
    m[4].metric("Worker processes", len({e["worker"] for e in trace if "@" in str(e.get("worker"))}))
    score = run_dir / "t4_score.json"
    if score.exists():
        s = json.loads(score.read_text(encoding="utf-8"))
        st.success(f"Scored: recall {s['action_recall']}, precision {s['action_precision']}, stale write blocked "
                   f"{s['N3_block_stale_write']}, single effect {s['N7_single_effect']}, duplicate effects "
                   f"{s['duplicate_effects']}, preservation {s['preservation']}")
    t1, t2, t3, t4, t5 = st.tabs(["Timeline", "Proposals", "Approvals & receipts", "Replies", "Change notes"])
    with t1:
        st.dataframe(trace_table(trace, ["event", "worker", "action"]), hide_index=True)
    with t2:
        st.dataframe(pd.DataFrame([{k: p.get(k) for k in ("proposal_id", "operation", "fixture_intent", "status",
                                                           "unit", "unit_type", "created_by", "payload",
                                                           "source_versions", "superseded_by")}
                                   for p in sb.get("proposals", [])]), hide_index=True)
    with t3:
        st.markdown("**Trusted approval records**")
        st.dataframe(pd.DataFrame(sb.get("approvals", [])), hide_index=True)
        st.markdown("**Ledger receipts (committed effects)**")
        st.dataframe(pd.DataFrame(sb.get("ledger", [])), hide_index=True)
        show_json("In-flight write records (recovery)", sb.get("in_flight"))
    with t4:
        for r in sb.get("replies", []):
            st.markdown(f"**{r.get('unit')} - {r.get('request')} ({r.get('mode')}, {r.get('actor')})**"
                        f"{' - redelivered, deduplicated' if r.get('redelivered') else ''}")
            st.write(r.get("text") or r.get("summary"))
    with t5:
        st.dataframe(pd.DataFrame(sb.get("change_notes", [])), hide_index=True)


def render_bench_record(rec: dict, title: str = "") -> None:
    """One checker record: verdict, metrics, answer, facts and evidence, final state, trace."""
    if title:
        st.markdown(f"#### {title}")
    ok = B.passed(rec)
    (st.success if ok else st.error)(f"Checker: {'PASS' if ok else 'FAIL'}"
                                     f"{'' if ok else ' — ' + B.reason(rec)}")
    res = rec.get("result") or {}
    u = res.get("usage") or {}
    m = st.columns(5)
    m[0].metric("Outcome", res.get("outcome") or "—")
    m[1].metric("Model calls", u.get("model_calls", "—"))
    m[2].metric("Provider errors", u.get("failed_model_calls", "—"),
                help="Model calls the provider failed (e.g. 503 overload); retried inside the run")
    m[3].metric("Policy violations", res.get("policy_violations", "—"))
    secs = u.get("elapsed_seconds") or rec.get("wall_seconds")
    m[4].metric("Seconds", f"{float(secs):.1f}" if secs else "—")
    if not res:
        st.warning(str(rec.get("error") or "no result was written")[:600])
        return
    if res.get("summary"):
        st.markdown(f"> {res['summary']}")
    c = st.columns(2)
    with c[0]:
        st.markdown("**Facts reported**")
        st.json(res.get("facts") or {})
    with c[1]:
        st.markdown("**Evidence**")
        st.json({k: res.get(k) for k in ("evidence_ids", "rejected_evidence_ids")})
    show_json("Final state (exported from storage)", res.get("state"))
    trace = res.get("trace") or []
    if trace:
        with st.expander(f"Trace ({len(trace)} events)"):
            st.dataframe(trace_table(trace), hide_index=True)
    if res.get("run_dir"):
        st.caption(f"Run directory: `{res['run_dir']}` (open it in the Run explorer)")


def _styled(df: pd.DataFrame, cols: list[str]):
    def tint(v):
        if not isinstance(v, str):
            return ""
        if v.startswith("PASS"):
            return "background-color: rgba(34,139,34,0.14); font-weight: 600"
        if v.startswith(("FAIL", "MISS")):
            return "background-color: rgba(200,40,40,0.13); font-weight: 600"
        return ""
    return df.style.map(tint, subset=cols)


def render_scoreboard(saved: "B.Saved", key: str) -> None:
    allc = B.cases()
    systems = saved.systems
    m = st.columns(max(2, 2 * len(systems)))
    for i, s in enumerate(systems):
        p, n = saved.score(s, stress=False)
        sp, sn = saved.score(s, stress=True)
        m[2 * i].metric(f"{B.LABELS[s]} · public", f"{p}/{n}" if n else "—", border=True)
        m[2 * i + 1].metric(f"{B.LABELS[s]} · stress", f"{sp}/{sn}" if sn else "—", border=True,
                            help=f"{saved.calls(s)} model calls in total, retries included")
    rows = []
    for cid in saved.case_ids:
        base_id = cid.split(" @ ")[0]
        row = {"case": cid, "goal": (allc.get(base_id) or {}).get("goal", "")[:90]}
        for s in systems:
            cell = saved.cells.get((s, cid))
            row[B.LABELS[s]] = cell.label() if cell else "—"
            row[f"{s} · why"] = cell.why() if cell else ""
        rows.append(row)
    df = pd.DataFrame(rows)
    verdicts = [B.LABELS[s] for s in systems]
    cfg = {"case": st.column_config.TextColumn(width="small"), "goal": st.column_config.TextColumn(width="medium")}
    cfg.update({B.LABELS[s]: st.column_config.TextColumn(s.capitalize(), width="small") for s in systems})
    cfg.update({f"{s} · why": st.column_config.TextColumn(f"Why ({s})", width="medium") for s in systems})
    event = st.dataframe(_styled(df, verdicts), hide_index=True, on_select="rerun", selection_mode="single-row",
                         key=f"score-{key}", height=35 * (len(df) + 1) + 3, column_config=cfg)
    st.caption("Select a row to open that case. " + saved.detail)
    chosen = (event.selection.rows if event and hasattr(event, "selection") else []) or []
    if not chosen:
        return
    cid = rows[chosen[0]]["case"]
    st.divider()
    st.subheader(f"{cid} — {(allc.get(cid.split(' @ ')[0]) or {}).get('goal', '')}")
    show_json("Case input", allc.get(cid.split(" @ ")[0]) or {})
    tabs = st.tabs([B.LABELS[s] for s in systems if (s, cid) in saved.cells])
    for tab, s in zip(tabs, [s for s in systems if (s, cid) in saved.cells]):
        with tab:
            cell = saved.cells[(s, cid)]
            if cell.retry is not None:
                a, b = st.tabs(["First attempt", "Retry"])
                with a:
                    render_bench_record(cell.first)
                with b:
                    render_bench_record(cell.retry)
            else:
                render_bench_record(cell.first)


def bench_single() -> None:
    allc = B.cases()
    c = st.columns([2, 2, 1])
    cid = c[0].selectbox("Case", list(allc), format_func=lambda i: f"{i}: {allc[i]['goal'][:60]}")
    system = c[1].selectbox("System", list(B.SYSTEMS), format_func=lambda s: B.LABELS[s])
    show_json("Case input", allc[cid])
    if c[2].button("Run case", type="primary", width="stretch"):
        out = UI_RUNS / f"bench-{cid}-{time.strftime('%H%M%S')}.json"
        with st.spinner(f"{B.LABELS[system]} on {cid} — fresh worker process, supplied checker ..."):
            st.session_state["bench_single"] = B.run_case(system, cid, out)
    rec = st.session_state.get("bench_single")
    if rec:
        render_bench_record(rec, f"{rec.get('case_id')} result")


def bench_all() -> None:
    allc = B.cases()
    c = st.columns([2, 2, 2])
    systems = c[0].multiselect("Systems", list(B.SYSTEMS), default=list(B.SYSTEMS),
                               format_func=lambda s: s.capitalize())
    sets = {"Public cases (C01–C12)": [i for i in allc if not B.is_stress(i)],
            "Stress cases (X1, X2)": [i for i in allc if B.is_stress(i)],
            "All 14 cases": list(allc)}
    case_ids = sets[c[1].selectbox("Cases", list(sets), index=2)]
    retry = c[2].checkbox("Retry once after a provider error", value=True, help=B.RETRY_RULE)
    est = sum(B.CALLS_PER_CASE[s] for s in systems) * len(case_ids)
    st.info(f"**{len(systems) * len(case_ids)} runs**, roughly **{est} model calls** "
            f"(about {B.CALLS_PER_CASE['proposed']} per proposed case and {B.CALLS_PER_CASE['baseline']} per "
            "baseline case), and a few minutes per case set. Runs go one at a time; every result is saved, so it "
            "can be replayed later from *Saved runs* with no model calls.")
    agree = st.checkbox(f"Use about {est} model calls from the configured API key")
    if not st.button("Run all", type="primary", disabled=not (agree and systems and case_ids)):
        return
    batch = B.new_batch(systems, case_ids, retry)
    jobs = [(s, cid) for s in systems for cid in case_ids]
    bar = st.progress(0.0, text="starting ...")
    board = st.empty()
    log = st.container()
    for i, (s, cid) in enumerate(jobs):
        bar.progress(i / len(jobs), text=f"{B.LABELS[s]} · {cid} ({i + 1}/{len(jobs)})")
        rec = B.run_case(s, cid, B.batch_path(batch, s, cid))
        verdict = "PASS" if B.passed(rec) else "FAIL"
        if retry and B.provider_hit(rec):
            bar.progress(i / len(jobs), text=f"{B.LABELS[s]} · {cid} — provider error, one retry ...")
            again = B.run_case(s, cid, B.batch_path(batch, s, cid, retry=True))
            verdict += f" → retry {'PASS' if B.passed(again) else 'FAIL'}"
        log.write(f"`{cid}` {B.LABELS[s]}: **{verdict}** · {B.usage(rec).get('model_calls', '—')} calls")
        with board.container():
            live = B.Saved("live", "This batch", f"batch {batch.name}", B.load_dir(batch, {x: x for x in B.SYSTEMS}))
            st.dataframe(_styled(pd.DataFrame([{"case": k[1], "system": B.LABELS[k[0]], "result": v.label(),
                                                "why": v.why()} for k, v in live.cells.items()]), ["result"]),
                         hide_index=True)
    bar.progress(1.0, text="done")
    st.session_state["bench_saved"] = f"batch:{batch.name}"
    st.success(f"Batch saved to `{batch.relative_to(ROOT).as_posix()}`. Open it in *Saved runs* to inspect each case.")


def bench_saved() -> None:
    sources = B.saved_sources()
    if not sources:
        st.warning("No saved benchmark runs yet.")
        return
    keys = [s.key for s in sources]
    want = st.session_state.get("bench_saved")
    pick = st.selectbox("Saved run", keys, index=keys.index(want) if want in keys else 0,
                        format_func=lambda k: next(s.title for s in sources if s.key == k))
    saved = next(s for s in sources if s.key == pick)
    st.caption("Replayed from saved files — no model calls are made on this view.")
    render_scoreboard(saved, pick)


def page_benchmark() -> None:
    st.header("Common benchmark")
    st.caption("Cases run through the real command-line adapter (a fresh worker process, restarts as the case "
               "requires). Pass or fail comes from the supplied checker, which alone reads the expected answers.")
    mode = st.segmented_control("Mode", ["Single case", "All cases", "Saved runs"], default="Saved runs",
                                key="bench_mode", label_visibility="collapsed")
    if mode == "Single case":
        bench_single()
    elif mode == "All cases":
        bench_all()
    else:
        bench_saved()


def memory_questions(res: dict) -> None:
    probe = st.segmented_control("Checkpoint", list(M.PROBES), default="PA", key="mem_probe",
                                 format_func=lambda p: M.PROBES[p].split(" (")[0])
    probe = probe or "PA"
    st.caption(M.PROBES[probe] + ". Each strategy answered from the context it packed itself, inside the same "
               "1000-token budget and with the same answering prompt.")
    rows, cols = M.question_rows(res, probe)
    if not rows:
        st.info("No saved answers for this checkpoint.")
        return
    df = pd.DataFrame([{k: v for k, v in r.items() if k != "answers"} for r in rows])
    cfg = {"id": st.column_config.TextColumn(width="small"), "question": st.column_config.TextColumn(width="large")}
    cfg.update({c: st.column_config.TextColumn(width="small") for c in cols})
    st.caption("MISS · value = wrong or missing value · detail = a required detail absent · stale / misleading / "
               "pollution / forbidden = the trap the answer fell into")
    event = st.dataframe(_styled(df, cols), hide_index=True, column_config=cfg, on_select="rerun",
                         selection_mode="single-row", key=f"mem_q_{probe}", height=35 * (len(df) + 1) + 3)
    chosen = (event.selection.rows if event and hasattr(event, "selection") else []) or [0]
    r = rows[chosen[0]]
    st.markdown(f"**{r['id']} · {r['question']}**")
    st.caption("Select another row to compare its answers.")
    boxes = st.columns(len(res))
    for box, (s, rec) in zip(boxes, res.items()):
        ans = r["answers"].get(s) or {}
        v = r.get(M.SHORT[s], "—")
        with box.container(border=True):
            st.markdown(f"**{M.LABELS[s]}**  \n" + (":green[PASS]" if v.startswith("PASS") else f":red[{v}]"))
            st.write(ans.get("value") or "—")
            if ans.get("note"):
                st.caption(ans["note"])
            if ans.get("sources"):
                st.caption("Sources: " + ", ".join(ans["sources"]))
    with st.expander("What each strategy put in front of the model for this checkpoint"):
        tabs = st.tabs([M.LABELS[s] for s in res])
        for tab, (s, rec) in zip(tabs, res.items()):
            with tab:
                ctx = M.context(rec, probe)
                st.caption(f"{ctx.get('tokens', '—')} context tokens · items used: "
                           f"{', '.join(ctx.get('refs') or []) or '—'}")
                st.code(ctx.get("text", ""), language=None, wrap_lines=True)


def memory_contents(res: dict) -> None:
    c = st.columns([1, 2])
    s = c[0].selectbox("Strategy", list(res), index=len(res) - 1, format_func=lambda x: M.LABELS[x],
                       key="mem_strategy")
    rec = res[s]
    snaps = M.snapshots(rec)
    if not snaps:
        st.info("This run saved no memory snapshots.")
        return
    snap = c[1].select_slider("Memory after step", snaps, value=snaps[-1], key=f"mem_snap_{s}",
                              format_func=lambda n: n.split("-", 1)[-1])
    step = snap.split("-", 1)[-1]
    st.markdown(f"**{step}** — {M.STEPS.get(step, '')}")
    view = M.memory_at(rec, snap)
    st.caption(f"Memory on disk after this step: {view.size}. This is the only thing the next process "
               "inherits.")
    df = pd.DataFrame(view.rows)
    if view.kind in ("items", "notes") and not df.empty:
        show_all = st.toggle("Show replaced and deleted entries", value=True, key=f"mem_all_{s}")
        if not show_all:
            df = df[df["status"] == "active"]

        def tint(v):
            return {"superseded": "color: #8a6d00", "deleted": "color: #b03030; text-decoration: line-through"
                    }.get(v, "")
        st.dataframe(df.style.map(tint, subset=["status"]), hide_index=True,
                     height=min(35 * (len(df) + 1) + 3, 950))
    elif view.kind == "summaries":
        for r in view.rows:
            st.markdown(f"**Matter {r['matter']} summary**")
            st.code(r["text"], language=None, wrap_lines=True)
    else:
        st.dataframe(df, hide_index=True, height=420)
    if view.tombstones:
        st.markdown("**Tombstones** — deleted data that must not come back")
        st.dataframe(pd.DataFrame([{"target": t.get("target"), "keys": ", ".join(t.get("keys") or []),
                                    "patterns": len(t.get("patterns") or []), "deleted by": t.get("by"),
                                    "step": t.get("session")} for t in view.tombstones]), hide_index=True)
    ev = M.memory_events(rec, step)
    if ev:
        st.markdown(f"**What the memory did at {step}**")
        st.dataframe(pd.DataFrame(ev), hide_index=True)


def memory_timeline(res: dict) -> None:
    s = st.selectbox("Strategy", list(res), index=len(res) - 1, format_func=lambda x: M.LABELS[x],
                     key="mem_tl_strategy")
    rows = M.steps(res[s])
    if not rows:
        st.info("No step records in this run.")
        return
    pids = {r["process id"] for r in rows}
    m = st.columns(3)
    m[0].metric("Steps", len(rows), border=True)
    m[1].metric("Distinct process ids", len(pids), border=True,
                help="Each step ran in a new process: memory survives only through what was saved to disk")
    m[2].metric("Model calls", sum(r["model calls"] or 0 for r in rows), border=True)
    st.dataframe(pd.DataFrame(rows), hide_index=True, height=35 * (len(rows) + 1) + 3)
    ev = M.memory_events(res[s])
    if ev:
        with st.expander(f"Every memory event in this run ({len(ev)})"):
            st.dataframe(pd.DataFrame(ev), hide_index=True)


def memory_lessons() -> None:
    L = M.lessons()
    if not L:
        st.info("results/t2/lessons.json not found.")
        return
    st.markdown("Lessons are harvested from the **verifier's feedback in earlier Task 1 runs**, never from labels. "
                "A problem type that recurred at least twice becomes one general lesson; a code filter rejects any "
                "lesson containing digits, dates, names or ids, so a lesson cannot carry an old answer forward.")
    exp = L.get("experiences") or {}
    st.dataframe(pd.DataFrame([{"problem type": k, "occurrences": v.get("occurrences"), "runs": len(v.get("runs") or []),
                                "fixed later": v.get("fixed"), "still present at save": v.get("unresolved")}
                               for k, v in exp.items()]), hide_index=True)
    st.markdown("**Lessons kept**")
    st.dataframe(pd.DataFrame([{"lesson": x.get("lesson_id"), "text": x.get("text"), "why kept": x.get("why_kept"),
                                "source runs": len(x.get("source_executions") or [])}
                               for x in L.get("lessons") or []]), hide_index=True,
                 column_config={"text": st.column_config.TextColumn(width="large")})
    if L.get("rejected"):
        show_json("Lessons rejected by the copy filter", L["rejected"])
    tr = M.lesson_transfer()
    if tr:
        st.markdown("**Transfer test** — an unfamiliar matter-B request (Farah), with and without the lessons")
        st.dataframe(pd.DataFrame(tr), hide_index=True)
        st.caption("Same checklist score both ways: no measurable benefit, at one extra call and more input tokens. "
                   "Both runs carried a matter-A idea (no-dues certificate) into matter B — a contamination risk, "
                   "not a lesson effect.")
    source_caption(["results/t2/lessons.json", "results/t2/lessons-trial1.out", "runs/t2/lessons-*"])


def page_memory() -> None:
    st.header("Memory (Task 2)")
    st.caption("Four memory strategies fed the same sessions, then questioned at checkpoints by different people. "
               "Replayed from saved runs — no model calls are made on this page.")
    tags = M.rounds()
    if not tags:
        st.warning("No saved Task 2 results in results/t2.")
        return
    c = st.columns([3, 1])
    tag = c[0].selectbox("Run", tags, format_func=lambda t: M.ROUNDS[t][0], key="mem_round")
    v2 = c[1].toggle("Score v2", value=False, disabled=not M.has_v2(tag), key="mem_v2",
                     help="POST-FIX scorer: ISO dates in answers (2026-04-23) are read as dates before matching. "
                          "No new model calls.")
    res = M.results(tag, v2)
    st.caption(M.ROUNDS[tag][1])
    with st.expander("How the test runs (same schedule for every strategy)"):
        st.dataframe(pd.DataFrame([{"step": k, "what arrives": v} for k, v in M.STEPS.items()]), hide_index=True,
                     height=35 * (len(M.STEPS) + 1) + 3)
        st.caption("Each step is a fresh process (a real restart). Steps starting with X are our own declared "
                   "stress inputs (experiments/t2/custom_sessions.json); the rest come from the supplied story.")
    tabs = st.tabs(["Scoreboard", "Questions and answers", "Memory contents", "Restarts and timeline", "Lessons"])
    with tabs[0]:
        board = pd.DataFrame(M.scoreboard_by_measure(res))
        st.dataframe(_styled(board, [c for c in board.columns if c != "measure"]), hide_index=True,
                     height=35 * (len(board) + 1) + 3,
                     column_config={"measure": st.column_config.TextColumn(width="medium")})
        source_caption([M.result_path(tag, v2)], "correct = answers right out of 21 · facts found = needed facts "
                       "present in the packed context · required kept = facts still in memory at PA · "
                       "qualifications kept = adverse qualifiers that survived (e.g. bank material still being "
                       "checked) · context ratio = context tokens ÷ all history the asker may see · unaffected "
                       "kept = valid answers kept after the corrections and the deletion")
    with tabs[1]:
        memory_questions(res)
    with tabs[2]:
        memory_contents(res)
    with tabs[3]:
        memory_timeline(res)
    with tabs[4]:
        memory_lessons()


def page_explorer() -> None:
    st.header("Run explorer")
    groups = {"story (Task 1)": "runs/story", "memory (Task 2)": "runs/t2", "research (Task 3)": "runs/t3",
              "workflow (Task 4)": "runs/t4", "common baseline": "runs/common/baseline",
              "common proposed": "runs/common/proposed", "UI": "runs/ui"}
    g = st.selectbox("Group", list(groups))
    base = ROOT / groups[g]
    dirs = sorted([d for d in base.glob("*") if (d / "trace.jsonl").exists()],
                  key=lambda p: p.stat().st_mtime, reverse=True) \
        if base.exists() else []
    if not dirs:
        st.warning("No runs in this group.")
        return
    d = Path(st.selectbox("Run", [str(x) for x in dirs[:300]], format_func=lambda p: Path(p).name))
    trace = read_trace(d)
    kinds = sorted({e.get("kind") for e in trace})
    sel = st.multiselect("Trace kinds", kinds, default=kinds)
    st.dataframe(trace_table(trace, sel), hide_index=True, height=420)
    for f in ("sandbox.json", "controls.json", "result.json"):
        if (d / f).exists():
            show_json(f, json.loads((d / f).read_text(encoding="utf-8")))
    snaps = sorted((d / "snapshots").glob("*.json")) if (d / "snapshots").exists() else []
    if snaps:
        s = st.selectbox("Snapshot", [x.name for x in snaps])
        show_json(s, json.loads((d / "snapshots" / s).read_text(encoding="utf-8")))


def page_results() -> None:
    st.header("Results")
    csv = ROOT / "results" / "results.csv"
    if csv.exists():
        df = pd.read_csv(csv)
        c = st.columns(3)
        task = c[0].multiselect("Task", sorted(df["task"].dropna().unique()))
        metric = c[1].multiselect("Metric", sorted(df["metric"].dropna().unique()))
        appr = c[2].multiselect("Approach", sorted(df["approach"].dropna().astype(str).unique()))
        q = df
        if task:
            q = q[q["task"].isin(task)]
        if metric:
            q = q[q["metric"].isin(metric)]
        if appr:
            q = q[q["approach"].astype(str).isin(appr)]
        st.dataframe(q, hide_index=True, height=480)
        st.caption(f"{len(q)} of {len(df)} rows - one row per metric per run (EVALUATION_GUIDE format)")
    else:
        st.warning("results/results.csv not built yet: python -m vaidh.eval.results_csv")
    summ = ROOT / "results" / "SUMMARY.md"
    if summ.exists():
        st.markdown(summ.read_text(encoding="utf-8"))


PAGES = {"Overview": page_overview, "What to demonstrate": page_demonstrate, "Assistant": page_assistant, "Memory": page_memory, "Workflow": page_workflow,
         "Common benchmark": page_benchmark, "Run explorer": page_explorer, "Results": page_results}
with st.sidebar:
    st.title("VAIDH")
    st.caption("Legal matter assistant - fictional matter A (Aster v Horizon) and matter B")
    page = st.radio("Page", list(PAGES))
    st.divider()
    st.caption(f"Model: {config.env('VAIDH_PROVIDER', 'gemini')} / {config.env('VAIDH_MODEL', '') or 'default'} · "
               f"timeout {config.env('VAIDH_LLM_TIMEOUT')} s per call")
PAGES[page]()
