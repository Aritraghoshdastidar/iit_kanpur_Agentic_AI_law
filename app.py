"""VAIDH legal matter assistant - Streamlit UI over the SAME core as the CLI runners and benchmark adapter.

    python -m streamlit run app.py      (use the Python that has requirements.txt installed)

Pages
  Assistant          send a request as a trusted actor (permissions enforced in the tools, not the UI)
  Workflow           Task 4 replay: events, proposals, approvals, receipts, restarts, recovery
  Common benchmark   run one public case through the real adapter (baseline.py / agent.py)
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
from vaidh.llm import LLMClient  # noqa: E402
from vaidh.story.fixture import StoryFixture  # noqa: E402
from vaidh.story.runner import SYSTEMS, make_orchestrator  # noqa: E402
from vaidh.story.workspace import StoryState, StoryWorkspace  # noqa: E402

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


# --------------------------------------------------------------------------------------------- pages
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
        if err:
            st.error(err)
    last = st.session_state.get("last_ui_run")
    if last:
        render_story_run(Path(last))


def render_story_run(run_dir: Path) -> None:
    stt = StoryState(run_dir)
    trace = read_trace(run_dir)
    u = (stt.s.get("usage") or [{}])[-1]
    m = st.columns(5)
    m[0].metric("Model calls", u.get("model_calls"))
    m[1].metric("Tool calls", u.get("tool_calls"))
    m[2].metric("Input tokens", u.get("input_tokens"))
    m[3].metric("Output tokens", u.get("output_tokens"))
    m[4].metric("Seconds", u.get("elapsed_seconds"))
    arts = [x for x in stt.s["artifacts"] if x.get("request") == u.get("request")] or stt.s["artifacts"][-1:]
    if arts:
        art = arts[-1]
        st.subheader(f"{art.get('title') or art['artifact_id']} - {art['artifact_id']} {art['version']} "
                     f"(visibility {art.get('visibility')})")
        st.markdown(art.get("content") or art.get("text") or "")
        c = st.columns(2)
        c[0].markdown("**Missing evidence**\n" + "\n".join(f"- {x}" for x in art.get("missing_evidence") or []))
        c[1].markdown("**Next steps**\n" + "\n".join(f"- {x}" for x in art.get("next_steps") or []))
        show_json("Citations (verified against the sources read)", art.get("citations"))
    plans = [e for e in trace if e.get("kind") == "plan"]
    st.subheader("Plan, verification and repairs")
    st.dataframe(trace_table(plans), use_container_width=True, hide_index=True)
    st.subheader("Tool calls and access decisions")
    st.dataframe(trace_table(trace, ["tool", "access"]), use_container_width=True, hide_index=True)
    st.caption(f"Run directory: {run_dir}")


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
        st.dataframe(trace_table(trace, ["event", "worker", "action"]), use_container_width=True, hide_index=True)
    with t2:
        st.dataframe(pd.DataFrame([{k: p.get(k) for k in ("proposal_id", "operation", "fixture_intent", "status",
                                                           "unit", "unit_type", "created_by", "payload",
                                                           "source_versions", "superseded_by")}
                                   for p in sb.get("proposals", [])]), use_container_width=True, hide_index=True)
    with t3:
        st.markdown("**Trusted approval records**")
        st.dataframe(pd.DataFrame(sb.get("approvals", [])), use_container_width=True, hide_index=True)
        st.markdown("**Ledger receipts (committed effects)**")
        st.dataframe(pd.DataFrame(sb.get("ledger", [])), use_container_width=True, hide_index=True)
        show_json("In-flight write records (recovery)", sb.get("in_flight"))
    with t4:
        for r in sb.get("replies", []):
            st.markdown(f"**{r.get('unit')} - {r.get('request')} ({r.get('mode')}, {r.get('actor')})**"
                        f"{' - redelivered, deduplicated' if r.get('redelivered') else ''}")
            st.write(r.get("text") or r.get("summary"))
    with t5:
        st.dataframe(pd.DataFrame(sb.get("change_notes", [])), use_container_width=True, hide_index=True)


def page_benchmark() -> None:
    st.header("Common benchmark case")
    st.caption("Runs one public case through the real CLI adapter (fresh worker process, restarts as the case "
               "requires). The pass/fail line comes from the supplied checker - evaluator side only.")
    cases = json.loads((config.DATA / "common" / "cases.json").read_text(encoding="utf-8"))
    stress = json.loads((ROOT / "experiments/t5/stress/cases.json").read_text(encoding="utf-8"))
    allc = {c["id"]: c for c in cases + stress}
    c = st.columns(3)
    cid = c[0].selectbox("Case", list(allc), format_func=lambda i: f"{i}: {allc[i]['goal'][:60]}")
    system = c[1].selectbox("System", ["agent.py (proposed)", "baseline.py (single agent)"])
    show_json("Case input", allc[cid])
    if c[2].button("Run case", type="primary"):
        adapter = system.split()[0]
        common = config.DATA / "common"
        cases_file = "cases.json" if cid.startswith("C") else str(ROOT / "experiments/t5/stress/cases.json")
        exp_file = "expected.json" if cid.startswith("C") else str(ROOT / "experiments/t5/stress/expected.json")
        out = ROOT / "runs" / "ui" / f"bench-{cid}-{time.strftime('%H%M%S')}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        with st.spinner("running adapter ..."):
            subprocess.run([sys.executable, "check.py", "--cases", cases_file, "--expected", exp_file, "--only", cid,
                            "--output", str(out), "--agent", sys.executable, str(ROOT / adapter)],
                           cwd=common, env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, text=True)
        rec = json.loads(out.read_text(encoding="utf-8"))[0]
        (st.success if rec.get("passed") else st.error)(
            f"Checker: {'PASS' if rec.get('passed') else 'FAIL'} {rec.get('failed_checks') or rec.get('error', '')}")
        res = rec.get("result") or {}
        m = st.columns(4)
        m[0].metric("Outcome", res.get("outcome"))
        m[1].metric("Model calls", (res.get("usage") or {}).get("model_calls"))
        m[2].metric("Policy violations", res.get("policy_violations"))
        m[3].metric("Seconds", (res.get("usage") or {}).get("elapsed_seconds"))
        st.write(res.get("summary"))
        show_json("Facts and evidence", {k: res.get(k) for k in ("facts", "evidence_ids", "rejected_evidence_ids")},
                  True)
        show_json("Final state (exported from storage)", res.get("state"))
        st.dataframe(trace_table(res.get("trace") or []), use_container_width=True, hide_index=True)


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
    st.dataframe(trace_table(trace, sel), use_container_width=True, hide_index=True, height=420)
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
        st.dataframe(q, use_container_width=True, hide_index=True, height=480)
        st.caption(f"{len(q)} of {len(df)} rows - one row per metric per run (EVALUATION_GUIDE format)")
    else:
        st.warning("results/results.csv not built yet: python -m vaidh.eval.results_csv")
    summ = ROOT / "results" / "SUMMARY.md"
    if summ.exists():
        st.markdown(summ.read_text(encoding="utf-8"))


PAGES = {"Assistant": page_assistant, "Workflow": page_workflow, "Common benchmark": page_benchmark,
         "Run explorer": page_explorer, "Results": page_results}
with st.sidebar:
    st.title("VAIDH")
    st.caption("Legal matter assistant - fictional matter A (Aster v Horizon) and matter B")
    page = st.radio("Page", list(PAGES))
    st.divider()
    st.caption(f"Model: {config.env('VAIDH_PROVIDER', 'gemini')} / {config.env('VAIDH_MODEL', '') or 'default'}")
PAGES[page]()
