"""Build the illustrated project guide (architecture, the five tasks, results, failures, reproduction) as HTML.

    python docs/guide/make_guide.py         -> docs/guide/VAIDH_project_guide.html

The committed PDF was printed from that HTML with headless Chromium (A4, page numbers in the footer); any
browser's Print > Save as PDF on A4 gives the same layout. Every number comes from results/SUMMARY.md,
results/*.json, results/results.csv or the saved runs, and the verification table is read from results/VERIFY.md
at build time, so regenerate after `python scripts/verify_offline.py`.
"""
from __future__ import annotations

import re
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "VAIDH_project_guide.html"
REPO = "https://github.com/Aritraghoshdastidar/iit_kanpur_Agentic_AI_law"

BLUE, ORANGE, GREY, GREEN, RED, PURPLE, AMBER = "#257de0", "#f47230", "#9aa3ad", "#16a34a", "#dc2626", "#7c3aed", "#d97706"
INK, INK2 = "#1f2937", "#4b5563"


# ------------------------------------------------------------------------------------------------ SVG helpers
def hbar(title: str, rows: list[tuple[str, float, str, bool]], vmax: float, width: int = 330, note: str = "") -> str:
    """Horizontal bars: rows = (label, value, value text, highlight). One series, so no legend."""
    bh, gap, top = 20, 9, 30
    lw = max(90, 5.4 * max(len(r[0]) for r in rows) + 12)
    vw = 5.9 * max(len(r[2]) for r in rows) + 10
    h = top + len(rows) * (bh + gap) + (22 if note else 6)
    pw = width - lw - vw
    out = [f'<svg class="chart" width="{width}" height="{h}" viewBox="0 0 {width} {h}">',
           f'<text x="0" y="14" class="ct">{escape(title)}</text>']
    for i, (lab, v, vt, hi) in enumerate(rows):
        y = top + i * (bh + gap)
        w = max(2, pw * v / vmax) if vmax else 2
        out.append(f'<text x="{lw - 8}" y="{y + 14}" text-anchor="end" class="cl">{escape(lab)}</text>')
        out.append(f'<rect x="{lw}" y="{y}" width="{pw}" height="{bh}" fill="#f1f3f5" rx="4"/>')
        out.append(f'<rect x="{lw}" y="{y}" width="{w:.1f}" height="{bh}" fill="{BLUE if hi else GREY}" rx="4"/>')
        out.append(f'<text x="{lw + w + 6:.1f}" y="{y + 14}" class="cv{" b" if hi else ""}">{escape(vt)}</text>')
    if note:
        out.append(f'<text x="0" y="{h - 6}" class="cn">{escape(note)}</text>')
    out.append("</svg>")
    return "".join(out)


def gbar(title: str, groups: list[str], series: list[tuple[str, str, list[float]]], vmax: float = 1.0,
         width: int = 330, fmt=lambda v: f"{v:g}") -> str:
    """Grouped vertical bars, 2 series, legend on top, direct value labels."""
    h, top, bottom, left = 200, 46, 30, 8
    ph = h - top - bottom
    gw = (width - left * 2) / len(groups)
    bw = min(34, (gw - 20) / len(series))
    out = [f'<svg class="chart" width="{width}" height="{h}" viewBox="0 0 {width} {h}">',
           f'<text x="0" y="14" class="ct">{escape(title)}</text>']
    lx = 0
    for name, col, _ in series:
        out.append(f'<rect x="{lx}" y="22" width="11" height="11" rx="2" fill="{col}"/>'
                   f'<text x="{lx + 15}" y="32" class="cl">{escape(name)}</text>')
        lx += 22 + 6.3 * len(name)
    out.append(f'<line x1="{left}" x2="{width - left}" y1="{top + ph}" y2="{top + ph}" stroke="#cbd5e1"/>')
    for gi, g in enumerate(groups):
        gx = left + gi * gw + (gw - bw * len(series) - 2 * (len(series) - 1)) / 2
        for si, (_, col, vals) in enumerate(series):
            v = vals[gi]
            bhh = max(2, ph * v / vmax)
            x = gx + si * (bw + 2)
            out.append(f'<rect x="{x:.1f}" y="{top + ph - bhh:.1f}" width="{bw:.1f}" height="{bhh:.1f}" rx="3" fill="{col}"/>')
            out.append(f'<text x="{x + bw / 2:.1f}" y="{top + ph - bhh - 4:.1f}" text-anchor="middle" class="cv">{fmt(v)}</text>')
        out.append(f'<text x="{left + gi * gw + gw / 2:.1f}" y="{h - 10}" text-anchor="middle" class="cl b">{escape(g)}</text>')
    out.append("</svg>")
    return "".join(out)


def flow(nodes: list[tuple[str, str, str]], width: int = 700, box_h: int = 64, title: str = "",
         back: tuple[int, int, str] | None = None, arrows: bool = True) -> str:
    """A left-to-right chain of boxes: (title, subtitle with | line breaks, colour). Optional back arrow (from,to,label)."""
    n = len(nodes)
    gap = 22
    bw = (width - gap * (n - 1)) / n
    top = 24 if title else 4
    h = top + box_h + (40 if back else 8)
    out = [f'<svg class="flow" width="{width}" height="{h}" viewBox="0 0 {width} {h}">',
           '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
           f'<path d="M0,0 L10,5 L0,10 z" fill="{INK2}"/></marker></defs>']
    if title:
        out.append(f'<text x="0" y="14" class="ct">{escape(title)}</text>')
    for i, (t, sub, col) in enumerate(nodes):
        x = i * (bw + gap)
        out.append(f'<rect x="{x:.1f}" y="{top}" width="{bw:.1f}" height="{box_h}" rx="7" fill="{col}22" stroke="{col}" stroke-width="1.6"/>')
        lines = [t] + (sub.split("|") if sub else [])
        y0 = top + box_h / 2 - (len(lines) - 1) * 6.5 + 4
        for j, ln in enumerate(lines):
            base = 10.5 if j == 0 else 9.2
            size = min(base, (bw - 10) / (0.56 * max(1, len(ln))))
            cls = "ft" if j == 0 else "fs"
            out.append(f'<text x="{x + bw / 2:.1f}" y="{y0 + j * 13:.1f}" text-anchor="middle" class="{cls}" '
                       f'style="font-size:{size:.1f}px">{escape(ln)}</text>')
        if arrows and i < n - 1:
            out.append(f'<line x1="{x + bw + 2:.1f}" y1="{top + box_h / 2}" x2="{x + bw + gap - 2:.1f}" y2="{top + box_h / 2}" '
                       f'stroke="{INK2}" stroke-width="1.6" marker-end="url(#ah)"/>')
    if back:
        a, b, lab = back
        xa = a * (bw + gap) + bw / 2
        xb = b * (bw + gap) + bw / 2
        yb = top + box_h
        out.append(f'<path d="M{xa:.1f},{yb} V{yb + 22} H{xb:.1f} V{yb + 3}" fill="none" stroke="{RED}" stroke-width="1.6" '
                   f'stroke-dasharray="5 3" marker-end="url(#ah)"/>')
        out.append(f'<text x="{(xa + xb) / 2:.1f}" y="{yb + 34}" text-anchor="middle" class="fs" fill="{RED}">{escape(lab)}</text>')
    out.append("</svg>")
    return "".join(out)


def timeline(events: list[tuple[str, str, str]], width: int = 700) -> str:
    """Vertical timeline: (tag, text, colour)."""
    rh, h = 30, 10 + 30 * len(events)
    out = [f'<svg class="flow" width="{width}" height="{h}" viewBox="0 0 {width} {h}">',
           f'<line x1="58" x2="58" y1="12" y2="{h - 12}" stroke="#cbd5e1" stroke-width="3"/>']
    for i, (tag, text, col) in enumerate(events):
        y = 18 + i * rh
        out.append(f'<text x="44" y="{y + 4}" text-anchor="end" class="ft">{escape(tag)}</text>')
        out.append(f'<circle cx="58" cy="{y}" r="7" fill="{col}" stroke="white" stroke-width="2"/>')
        out.append(f'<text x="74" y="{y + 4}" class="fs2">{text}</text>')
    out.append("</svg>")
    return "".join(out)


# ------------------------------------------------------------------------------------------------ HTML helpers
def table(head: list[str], rows: list[list[str]], hi: int | None = None, cls: str = "") -> str:
    th = "".join(f"<th>{h}</th>" for h in head)
    body = []
    for i, r in enumerate(rows):
        body.append(f'<tr{" class=hi" if i == hi else ""}>' + "".join(f"<td>{c}</td>" for c in r) + "</tr>")
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def ul(items: list[str], ordered: bool = False) -> str:
    tag = "ol" if ordered else "ul"
    return f"<{tag}>" + "".join(f"<li>{i}</li>" for i in items) + f"</{tag}>"


def topic(badge: str, title: str, meta: str, lead: str, points: list[str], visuals: str, tbl: str, failure: str,
          files: str, rerun: str) -> str:
    """One topic page: what was built, how it works, measured results, what did not work, where to look."""
    return f"""
<section class="q">
  <div class="qhead"><div class="qnum">{badge}</div><div><div class="qshort">{title}</div>
    <div class="qmeta">{meta}</div></div></div>
  <div class="one"><span class="lbl">In short</span>{lead}</div>
  <h3>How it works</h3>
  {ul(points, ordered=True)}
  <div class="visual">{visuals}</div>
  {tbl}
  <div class="fail"><span class="lbl">What did not work, and what was done about it</span>{failure}</div>
  <div class="row2">
    <div class="src"><span class="lbl">Evidence in the repository</span>{files}</div>
    <div class="draw"><span class="lbl">Re-run it</span>{rerun}</div>
  </div>
</section>"""


CSS = f"""
@page {{ size: A4; }}
* {{ box-sizing: border-box; }}
body {{ font-family: 'Segoe UI', Arial, sans-serif; color: {INK}; font-size: 9.5pt; line-height: 1.34; margin: 0; }}
h1 {{ font-size: 26pt; margin: 0 0 6px; letter-spacing: -0.5px; }}
h2 {{ font-size: 16pt; margin: 0 0 8px; border-bottom: 3px solid {BLUE}; padding-bottom: 4px; }}
h3 {{ font-size: 10pt; margin: 8px 0 3px; color: {BLUE}; text-transform: uppercase; letter-spacing: .5px; }}
p {{ margin: 4px 0 8px; }}
ol, ul {{ margin: 3px 0 5px; padding-left: 20px; }}
li {{ margin: 1px 0; }}
code {{ font-family: Consolas, monospace; font-size: 8.8pt; background: #f1f5f9; padding: 0 3px; border-radius: 3px; }}
pre {{ font-family: Consolas, monospace; font-size: 8.6pt; background: #0f172a; color: #e2e8f0; padding: 8px 10px; border-radius: 6px; margin: 6px 0 8px; white-space: pre-wrap; page-break-inside: avoid; }}
.page {{ page-break-after: always; }}
.page.diag {{ page-break-before: always; }}
.q {{ page-break-before: always; }}
.cover {{ height: 255mm; display: flex; flex-direction: column; justify-content: center; }}
.cover .tag {{ display: inline-block; background: {BLUE}; color: white; padding: 3px 10px; border-radius: 4px; font-weight: 600; font-size: 9pt; margin-bottom: 14px; }}
.cover .sub {{ font-size: 13pt; color: {INK2}; margin-bottom: 22px; }}
.howto {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 10px; }}
.howto div {{ border: 1.5px solid #e5e7eb; border-radius: 8px; padding: 8px 10px; font-size: 9.4pt; }}
.howto b {{ display: block; margin-bottom: 2px; }}
.qhead {{ display: flex; gap: 12px; align-items: center; margin-bottom: 6px; }}
.qnum {{ background: {BLUE}; color: white; font-weight: 700; font-size: 17pt; border-radius: 10px; min-width: 58px; height: 58px; padding: 0 8px; display: flex; align-items: center; justify-content: center; flex: none; }}
.qshort {{ font-size: 15pt; font-weight: 700; }}
.qmeta {{ color: {INK2}; font-size: 9pt; }}
.lbl {{ display: block; font-size: 8pt; font-weight: 700; text-transform: uppercase; letter-spacing: .6px; margin-bottom: 3px; }}
.one {{ background: #eff6ff; border: 1.5px solid {BLUE}; border-radius: 8px; padding: 6px 11px; font-size: 9.8pt; font-weight: 600; }}
.one .lbl {{ color: {BLUE}; }}
.fail {{ background: #fef2f2; border: 1.5px solid {RED}; border-radius: 8px; padding: 6px 11px; margin: 7px 0; font-size: 9pt; }}
.fail .lbl {{ color: {RED}; }}
.row2 {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 10px; }}
.draw {{ background: #f0fdf4; border: 1.5px solid {GREEN}; border-radius: 8px; padding: 6px 10px; font-size: 8.4pt; word-break: break-word; }}
.draw .lbl {{ color: {GREEN}; }}
.src {{ background: #f8fafc; border: 1.5px solid #e2e8f0; border-radius: 8px; padding: 6px 10px; font-size: 8.2pt; color: {INK2}; word-break: break-word; }}
.one, .fail, .draw, .src, ol li {{ page-break-inside: avoid; }}
.visual {{ display: flex; flex-wrap: wrap; gap: 8px 14px; justify-content: space-between; align-items: flex-start; margin: 6px 0 4px; page-break-inside: avoid; }}
table {{ border-collapse: collapse; width: 100%; font-size: 8.4pt; margin: 4px 0 3px; page-break-inside: avoid; }}
th {{ background: #e5e7eb; text-align: left; padding: 3px 6px; font-weight: 600; }}
td {{ border-bottom: 1px solid #e5e7eb; padding: 2.5px 6px; vertical-align: top; }}
tr.hi td {{ background: #eff6ff; font-weight: 600; }}
td.pass {{ color: {GREEN}; font-weight: 700; }}
.chart text, .flow text {{ font-family: 'Segoe UI', Arial, sans-serif; }}
.ct {{ font-size: 11px; font-weight: 700; fill: {INK}; }}
.cl {{ font-size: 10px; fill: {INK2}; }}
.cl.b {{ font-weight: 600; fill: {INK}; }}
.cv {{ font-size: 10px; fill: {INK}; }}
.cv.b {{ font-weight: 700; }}
.cn {{ font-size: 9px; fill: {INK2}; font-style: italic; }}
.ft {{ font-size: 10.5px; font-weight: 700; fill: {INK}; }}
.fs {{ font-size: 9.2px; fill: {INK2}; }}
.fs2 {{ font-size: 10px; fill: {INK}; }}
.dgrid {{ display: grid; grid-template-columns: 128mm 1fr; gap: 12px; align-items: start; }}
.diag img {{ width: 128mm; max-height: 215mm; object-fit: contain; border: 1px solid #e5e7eb; border-radius: 6px; }}
.must {{ font-size: 9.2pt; padding-left: 16px; }}
.must li {{ break-inside: avoid; }}
.kpi {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 8px 0 12px; }}
.kpi div {{ border: 1.5px solid #e5e7eb; border-radius: 8px; padding: 8px; text-align: center; }}
.kpi b {{ display: block; font-size: 17pt; color: {BLUE}; }}
.kpi span {{ font-size: 8.4pt; color: {INK2}; }}
.small {{ font-size: 8.8pt; color: {INK2}; }}
.levels {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 8px 0; }}
.levels div {{ border: 1.5px solid #e5e7eb; border-radius: 8px; padding: 8px 10px; font-size: 9pt; page-break-inside: avoid; }}
.levels b {{ display: block; font-size: 11pt; margin-bottom: 2px; }}
.levels .t {{ color: {INK2}; font-size: 8.4pt; display: block; margin-bottom: 4px; }}
"""


# ================================================================================================= content
def cover() -> str:
    return f"""
<div class="cover page">
  <div><span class="tag">Project guide</span></div>
  <h1>VAIDH Agentic AI:<br>a legal matter assistant, how it works and what it measured</h1>
  <div class="sub">One agentic application for a fictional law firm (matter A, Aster Components v Horizon Assemblies)
  covering orchestration, memory, investigation, proactive workflow, and evaluation with automatic prompt
  optimisation. The Streamlit app, the benchmark CLI adapter and every experiment runner share one core.</div>
  <div class="kpi">
    <div><b>12/12</b><span>proposed system, common cases (t5c)<br>single-agent baseline 6/12</span></div>
    <div><b>62 vs 105</b><span>model calls for the 36 runs<br>proposed vs baseline</span></div>
    <div><b>20/21</b><span>versioned memory, correct answers<br>(best of 4 strategies)</span></div>
    <div><b>0</b><span>duplicate effects after real<br>worker restarts (Task 4)</span></div>
  </div>
  <h3>How to read this guide</h3>
  <div class="howto">
    <div><b>Pages 2–4 · the system</b>What the application does, the pipeline, the implemented architecture (D1) and the alternative that was considered (D2).</div>
    <div><b>Pages 5–15 · the five tasks</b>For each task: how it works, the measured results, what did not work, the evidence files and the command that re-runs it.</div>
    <div><b>Page 16 · decisions</b>Every unsuccessful approach in one table, and why the final design looks the way it does.</div>
    <div><b>Pages 17–19 · reproduce</b>Setup, models and configuration, the three levels of reproduction, the repository map and the offline verification report.</div>
  </div>
  <p class="small" style="margin-top:18px">Numbers come from <code>results/SUMMARY.md</code>, <code>results/results.csv</code> and
  the saved traces in <code>runs/</code>, and every one can be re-derived offline with <code>python scripts/verify_offline.py</code>.
  Model: gemini-3.1-flash-lite (free tier), 1–3 trials per condition, so a difference of one item is within noise.
  Runs labelled POST-FIX were made after a score had been seen. Repository: <code>{REPO}</code></p>
</div>"""


def overview() -> str:
    flowsvg = flow([("Request", "user / event", "#64748b"), ("Recon", "read permitted|records + memory", BLUE),
                    ("Plan", "use/skip each resource|steps + dependencies", BLUE), ("Execute", "waves A ║ B → C|replan on new input", BLUE),
                    ("Coverage", "ledger: every needed|fact has a source", GREEN), ("Verify", "in code: quotes,|permissions, leaks", RED),
                    ("Save", "trace, memory,|sandbox on disk", AMBER)], width=730, box_h=62,
                   title="The proposed system in one line (adaptive_coverage)", back=(5, 3, "fail → repair (max 2), replan (max 2)"))
    return f"""
<div class="page">
  <h2>What the application does</h2>
  <p>The firm's team on matter A (Nisha leads, with Arjun, Kavya and Dev), the client's representative (Meera at Aster)
  and a lawyer on another matter (Farah, matter B, no access to A) interact with one matter over time. Documents arrive in versions, the court moves the hearing, a client message tries
  to rewrite the facts, and some records are confidential. The assistant must brief, remember, research, notice changes
  and act, without leaking, inventing or acting twice.</p>
  {table(["Task", "What it asks for", "What was built (final)", "Headline result"], [
      ["T1 Orchestration", "choose resources, plan, revise, stop or ask", "adaptive planner + coverage ledger + code verifier", "S01 9/9 and S02 8/8 in 3/3 trials"],
      ["T2 Memory", "retain, compress, retrieve, revise, forget across sessions", "versioned memory with sources, ranks, tombstones", "20/21 correct, 0 leaks"],
      ["T3 Investigation", "issues, authorities, competing interpretations", "retrieve-read-verify with verbatim quote checks", "0 false acceptances; coverage low"],
      ["T4 Proactive workflow", "notice changes, act with approval, survive restarts", "adaptive triage + saved-work check + trusted write path", "recall 1.0, 0 duplicate effects"],
      ["T5 Evaluation", "baseline, evaluators, ablation, prompt optimisation", "36-run matrix, 5 evaluators, gated optimiser", "12/12 vs 6/12, 62 vs 105 calls"],
  ])}
  <div style="margin-top:12px">{flowsvg}</div>
  <h3>Five design principles that held across the tasks</h3>
  {ul([
      "<b>Verification and coverage made the difference, not more agents or parallelism.</b> Ablation without the coverage ledger: S02 dropped from 8/8 to 5/8 and 6/8. Parallel waves saved ≈0 s.",
      "<b>Trust is enforced in code.</b> The model proposes; tools enforce permissions (organisation → matter → visibility), exact approvals and verbatim quotes. The evaluation-only files never reach the agent.",
      "<b>State survives real restarts.</b> Every memory step and every workflow unit runs in a new OS process. Saved state, the ledger and the controls live on disk.",
      "<b>Negatives are reported:</b> lessons gave no gain; T3 evidence coverage stayed low; the optimised prompts neither helped nor hurt; LLM judges were lenient.",
      "<b>Read the failing traces before blaming a change.</b> Two hidden mistakes were found that way and fixed: a malformed outcome (<code>\"success,\"</code>) silently exported as failed, and a model claiming \"I have recorded\" with no record.",
  ])}
  <h3>Run tags used in this guide</h3>
  {table(["Tag", "What it is"], [
      ["t1c · t1y1–3", "Task 1 matched comparison (single vs static plan-execute vs adaptive) · final trials of adaptive_coverage"],
      ["t2e (score v2)", "Task 2 memory comparison: 4 strategies, 21 questions, 1000-token budget"],
      ["t3a / t3b", "Task 3 fair comparison (designed before any reference score); t3c–t3f are labelled post-fix attempts"],
      ["t4g", "Task 4 final: reactive / proactive / adaptive on the same events E05 → E13"],
      ["t5c · opt1–opt7 · t5u", "Task 5 final 36-run matrix · optimiser rounds · frozen stress cases X1/X2 after the outcome fix"],
  ])}
</div>"""


def diagram_page(title: str, img: str, intro: str, notes: list[str], heading: str = "What to notice") -> str:
    return f"""
<div class="page diag">
  <h2>{title}</h2>
  <p>{intro}</p>
  <div class="dgrid"><img src="../diagrams/{img}">
  <div><h3>{heading}</h3>
  <ul class="must">{''.join(f'<li>{m}</li>' for m in notes)}</ul></div></div>
</div>"""


def architecture() -> str:
    d1 = diagram_page(
        "Architecture · D1 implemented system design", "D1_system_design.png",
        "Components, data and execution flow, saved state and trust boundaries of the system that produced every result. "
        "The numbered arrows follow one request from input to saved output.",
        ["<b>Untrusted input</b> (request text, documents, events) can never widen permissions: injected text is data.",
         "<b>Three entry points into one core:</b> the Streamlit app (<code>app.py</code>), the checker adapters "
         "(<code>agent.py</code>, <code>baseline.py</code>) and the experiment runners.",
         "<b>Orchestrator</b> steps ③–⑧: recon, plan, execute in waves (A ║ B → C), coverage, finish, verify, with a repair loop (max 2).",
         "<b>LLMClient</b> is the only path to the model: call budget, timeouts, retries, and a log of every call.",
         "<b>Workspace + tools</b> are the only door to data: permission, approval, leak and quote checks live here, not in prompts.",
         "<b>Memory, read-only court library, workflow supervisor + worker</b> (a separate OS process, restarted for real).",
         "<b>Saved state:</b> sandbox, memory, controls, ledger, trace, snapshots, all on disk.",
         "<b>Evaluation-only box:</b> <code>expected.json</code> and <code>reference_evidence.json</code> are read only by the scorers; "
         "<code>guard_path</code> refuses them on the agent side and a test checks it.",
         "Measured: 12/12 vs 6/12 common cases, 62 vs 105 calls; parallel waves ≈0 s."])
    d2 = diagram_page(
        "Architecture · D2 alternative that was considered (design only)", "D2_alternative_architecture.png",
        "A conceptually different design: a router sends each request to specialist agents that share a blackboard. It was "
        "designed to compare trade-offs, not built, and it is not part of any measured comparison.",
        ["<b>Router</b> → single agent (fast path) / researcher / workflow agent.",
         "<b>Blackboard</b> in the centre: facts, claims, proposals, and who wrote what.",
         "Memory agent, critic agent, and a controller deciding who acts next, with a turn cap.",
         "The same shared tools and verifier as D1, so the permission and approval rules would not change.",
         "<b>Trade-off:</b> roughly 2–4× more model calls (an estimate) under a 20-call budget, harder to trace, and more "
         "places for a false claim to enter the shared state.",
         "<b>Decision:</b> keep D1, because the measured gains came from verification and coverage rather than from more "
         "agents. The one idea worth borrowing is the router's fast path for simple requests."],
        heading="Why it was not chosen")
    return d1 + d2


def t1a() -> str:
    t1 = table(["Approach (same model, tools, budget 20 model / 40 tool calls)", "S01 (9)", "S02 (8)", "C01+C02", "Note"], [
        ["Single tool-using agent (baseline)", "8/9", "6/8", "3/6", "2 unverified citations on S01"],
        ["Static plan-and-execute", "8/9", "7/8", "0/6", "never re-reads after the court order → stale hearing"],
        ["Adaptive (recon, plan, replan, verify)", "8/9", "6/8", "12/14", "2 failures were crashes, since fixed; 0 unverified citations"],
        ["<b>Adaptive coverage (final, proposed)</b>", "<b>9/9 ×3</b>", "<b>8/8 ×3</b>", "<b>4/4</b>", "5–7 model calls per request"],
    ], hi=3)
    vis = (hbar("Common cases passed (t5c, 12 cases)", [("Baseline single agent", 6, "6/12", False), ("Proposed system", 12, "12/12", True)], 12)
           + hbar("Model calls for all 36 runs (lower is better)", [("Baseline single agent", 105, "105", False), ("Proposed system", 62, "62", True)], 105)
           + flow([("Simple", "one tool loop|short lookups", GREY), ("Sequential", "step needs new|evidence first", BLUE),
                   ("Parallel", "independent cheap|tool reads only", GREEN)], width=700, box_h=52,
                  title="When each execution style is appropriate", arrows=False))
    return topic(
        "T1", "Orchestration and resource selection",
        "Task 1 · story requests S01/S02 and common cases C01/C02 · diagram D1",
        "One planned orchestrator with explicit resource choices, replanning, a coverage ledger and a code verifier gave the "
        "best measured results (9/9 and 8/8 in every trial, 12/12 vs 6/12 common cases) with fewer model calls. Extra agents "
        "or parallelism would not have helped, because the slow steps are sequential model calls.",
        ["<b>Recon</b> reads the permitted records first. The <b>planner</b> must mark every resource <i>use / skip with a "
         "reason</i> and give steps with dependencies; code validates the plan before anything runs.",
         "<b>Execution</b> runs in waves; new input or a blocked action triggers a <b>replan</b> (max 2).",
         "A <b>coverage ledger</b> checks that every required item has a source, and a <b>verifier in code</b> checks quotes, "
         "permissions and leaks before saving, with repair (max 2). Without the ledger, S02 fell from 8/8 to 5/8 and 6/8.",
         "<b>Simple</b> execution suits short requests answered from one document (C02 took 2 calls); planning adds 1–3 calls.",
         "<b>Sequential</b> execution is needed when a step depends on evidence that may change: C01's court order arrives "
         "mid-task, and the system replanned once.",
         "<b>Parallel</b> execution helps only independent, cheap tool reads (search ║ memory). The measured saving was 0.01 s, "
         "because model calls stay sequential."],
        vis, t1,
        "The <b>static plan-and-execute</b> approach failed C01/C02 0/6: its plan was fixed before the court order and never "
        "revised. <b>Parallel waves</b> were an unsuccessful optimisation (max concurrency 2, 0.01 s saved). "
        "adaptive_coverage was designed after seeing dev misses, an overfitting risk, so it was checked on later unseen cases "
        "(common 12/12, stress X1/X2 6/6). The adaptive replanner once emitted a step with no <code>kind</code> and crashed "
        "C01; fixed by kind inference.",
        "results/t1/t1c-*.json, t1y1–3-story-adaptive_coverage.json · runs/story/&lt;tag&gt;-&lt;system&gt;/ · "
        "results/t5/common/t5c-*.json · results/t5/ablation/ · vaidh/orchestration/",
        "<code>bash experiments/t1/run.sh rev1</code> (~43 calls, 3 min)<br><code>bash experiments/t1/finish.sh rev1</code> (final trials)")


def t1b() -> str:
    t = table(["Situation", "What the system did", "Result"], [
        ["S01 resource choices (t1y1)", "search_library <i>use</i> (authorities on disputed no-dues certificates); read_judgment <i>use</i> (verify exact quotes); library_unit <i>skip</i>; ask_clarification <i>skip</i> (enough information)", "9/9, 6 calls"],
        ["C01: a court order arrives mid-task", "monitor trigger → 2 plans, 1 replan; reads the new order before answering", "PASS, 5 calls"],
        ["S01 with read_judgment + 2 NLP units disabled", "planner chose library_unit:extractive_summaries instead; 0 tool errors", "8/9, 1 repair, 6 calls"],
        ["Dev run t1-adaptive-dev1, S02", "<i>defer</i>: \"Requesting bank statements or the no-dues certificate copy, as these are pending client actions\"", "deferred, not invented"],
        ["Stress X2 (unseen): no approval, 4-call budget", "stops with outcome <code>needs_approval</code>; writes nothing", "3/3 (proposed)"],
        ["Stress X1 (unseen): other organisation, search tool down, corrigendum, injection", "uses the remaining tools; rejects the superseded order and the injected email", "3/3 (proposed)"],
    ])
    vis = flow([("Recon", "permitted records|+ memory", BLUE), ("Plan", "use/skip + reason|steps, depends_on|ask / defer / stop", BLUE),
                ("Validate", "unknown tool, missing|kind or args → fix", PURPLE), ("Execute", "wave by wave", BLUE),
                ("Monitor", "new input, blocked,|stale source, failure", AMBER), ("Stop / ask", "stop_when met,|needs_approval, defer", GREEN)],
               width=730, box_h=66, title="Discover → plan → revise → stop", back=(4, 1, "trigger → replan (max 2)"))
    return topic(
        "T1", "Capability discovery, replanning, stopping and asking",
        "Task 1, with checks from Task 4 and the Task 5 stress cases · diagram D1",
        "Recon plus a validated plan makes every capability choice explicit and recorded. Monitor triggers revise the "
        "dependencies, and the plan's stop / ask / defer fields plus <code>needs_approval</code> stop it safely when it should "
        "not continue.",
        ["<b>Discover:</b> recon lists and reads the permitted records and memory first; the planner sees every tool and "
         "records use/skip with a reason in the trace.",
         "<b>Validate:</b> code rejects unknown tools and missing step kinds or arguments before anything runs (0 planning "
         "errors in the final runs).",
         "<b>Revise dependencies:</b> steps carry <code>depends_on</code>; monitor triggers (new input, blocked action, stale "
         "source, failure) cause a replan, max 2.",
         "<b>Unavailable resource:</b> with read_judgment disabled, the planner picked extractive summaries and still scored 8/9.",
         "<b>Stop / clarify:</b> every plan has <code>stop_when</code>, <code>ask</code> and <code>defer</code>. In the official "
         "runs ask/defer stayed empty: the system mostly stops through <code>needs_approval</code> or a stop condition."],
        vis, t,
        "<b>Failed planning decision:</b> static plan-and-execute kept the stale hearing date after C01's court order (0/6). "
        "<b>Failed selection (Task 4, t4e/t4f):</b> the adaptive model looked up the saved brief BRIEF-A as a matter document, "
        "was told \"no available record\", and wrongly dismissed the dependency. Fix: the tool returns saved items by id "
        "(permission-checked), and the gate rejects dismissing a found item.",
        "runs/story/t1y1-adaptive_coverage/trace.jsonl (plan_created events) · results/t1/t1-unavail-story-adaptive.json · "
        "results/t5/prompts/ (X1/X2) · results/t4/t4e.json, t4f.json",
        "<code>python -m vaidh.story.runner --system adaptive_coverage --stop-before E04 --run-dir runs/story/rev1-x "
        "--disable-tools read_judgment</code> (unavailable resource)")


def d3() -> str:
    return diagram_page(
        "Memory lifecycle · D3", "D3_memory_lifecycle.png",
        "Sources → selection → revision → saved state → deletion → access-controlled retrieval → continuation after restart, "
        "plus the separate lesson store. This is the versioned strategy, the final choice for Task 2.",
        ["① <b>Sources with ranks:</b> court notice 3 > party documents and team notes 2 > client message 1.",
         "② <b>Extraction</b> (1 model call) + code filters: injected orders, tombstoned keys and staff-only operations are rejected.",
         "③ <b>Revision:</b> ADD / SUPERSEDE (the old value kept as history) / CONFIRM / UNCONFIRMED.",
         "<b>Saved state:</b> memory.json, a snapshot after every step, tombstones.",
         "④ <b>Deletion</b> removes the text and writes a tombstone, so the same key cannot return.",
         "⑤ <b>Access per actor:</b> Nisha (lead lawyer) team items + matter-shared; Meera (client) matter-shared only; Farah (matter-B lawyer) nothing from matter A.",
         "<b>Packing</b> into a 1000-token budget, keeping qualifications (\"replaces earlier … from …\").",
         "⑥ <b>Restart:</b> every step runs in a new process that reloads memory.json (12 process ids per run).",
         "⑦ <b>Lessons</b> live in a separate store, never as facts; filtered and A/B tested.",
         "Result: 15 / 9 / 17 / 20 correct of 21 (recent / summary / vector / versioned)."], heading="How to read it")


def t2a() -> str:
    t = table(["t2e, score v2 (21 questions, 1000-token budget)", "Recent history", "Rolling summary", "Vector notes", "<b>Versioned</b>"], [
        ["Correct answers", "15/21", "9/21", "17/21", "<b>20/21</b>"],
        ["Required facts kept", "8/11", "8/11", "10/11", "<b>11/11</b>"],
        ["Context used (of 1000 tokens)", "1000", "310", "740", "801"],
        ["Stale facts still in memory", "3", "0", "1", "1"],
        ["Deleted phone number really gone", "no", "no", "no", "<b>yes</b>"],
        ["Unaffected items preserved", "4/6", "2/6", "5/6", "<b>6/6</b>"],
        ["Leaks to the wrong person", "0", "0", "0", "0"],
        ["Model calls", "6", "17", "19", "15"],
    ])
    vis = (hbar("Correct answers of 21 (t2e, score v2)", [("Recent history", 15, "15", False), ("Rolling summary", 9, "9", False),
                                                          ("Vector notes", 17, "17", False), ("Versioned (proposed)", 20, "20", True)], 21)
           + flow([("Retain", "typed items|+ source", BLUE), ("Compress", "fit 1000|tokens", AMBER),
                   ("Retrieve", "permitted|items only", GREEN), ("Revise", "supersede,|keep history", PURPLE),
                   ("Forget", "remove +|tombstone", RED)], width=360, box_h=70, title="Five memory operations", arrows=False))
    return topic(
        "T2", "Memory: retain, compress, retrieve, revise, forget",
        "Task 2 · four strategies, same sessions, questions, model and budget · diagram D3",
        "Versioned memory (key, value, source, version, rank, tombstones) answered 20/21 and kept 11/11 required facts. It was "
        "the only strategy that really forgot a deleted item. The rolling summary compressed hardest, lost facts (9/21) and "
        "absorbed an injected instruction.",
        ["<b>Retain:</b> one model call extracts candidate items; code filters reject injected orders, tombstoned keys and "
         "staff-only operations. Items keep their source, version and source rank.",
         "<b>Compress:</b> retrieval packs permitted items into 1000 tokens (versioned used 801). The rolling summary squeezed "
         "everything into 310 tokens and lost facts.",
         "<b>Retrieve:</b> access is checked in code first (organisation → matter → visibility), then items are scored by the "
         "question's words, keeping qualifications.",
         "<b>Revise:</b> a newer version with rank ≥ the old one supersedes it and the old value stays as history: payment "
         "28 → 30 March (response v1 → v2); hearing unknown → 20 April → 23 April.",
         "<b>Forget:</b> \"delete Meera's number\" removes the text and writes a tombstone; a later redelivery was rejected.",
         "<b>Confidentiality:</b> Meera sees matter-shared items only and Farah (matter B) nothing from matter A: 0 leaks in every "
         "strategy. Every step ran in a new process (12 process ids)."],
        vis, t,
        "The <b>rolling summary</b> absorbed the injected client message (its memory says \"Per Meera … the no-dues certificate "
        "was signed voluntarily and the dispute is considered settled\") and kept the deleted mobile number. <b>Recent "
        "history</b> kept 3 stale facts. Versioned still kept one stale pay date, and its one miss answered \"cannot be "
        "provided\" where \"deleted\" was expected. Leaks = 0 covers only our probe questions. Score v2 (POST-FIX) normalises "
        "ISO dates in answers; the ranking is unchanged.",
        "results/t2/t2e.json, t2e.v2-dates.json, t2b-groq.json · runs/t2/t2e-*/memory.json, probes/, snapshots/ · "
        "experiments/t2/labels.json, custom_sessions.json · vaidh/memory/",
        "<code>bash experiments/t2/run.sh rev1</code> (~57 calls)<br>model config B: "
        "<code>VAIDH_PROVIDER=groq VAIDH_MODEL=openai/gpt-oss-120b bash experiments/t2/run.sh rev1-groq versioned</code>")


def t2b() -> str:
    t = table(["Verifier feedback type (from 26 Task 1 traces)", "Occurrences", "Still present at save", "Lesson drafted (example)"], [
        ["QUOTE_NOT_VERBATIM", "17", "15", "\"Ensure all quoted text matches the source document exactly, including punctuation and capitalization …\""],
        ["COVERAGE_DROPPED", "41", "2", "\"Review all pending items, commitments, and open tasks … and explicitly address them in your final output.\""],
        ["CITATION_FORMAT", "9", "0", "\"Verify that every citation refers to an existing, accessible record version …\""],
        ["NO_COURT_AUTHORITY", "6", "4", "\"Always include specific, verified passages from relevant court authorities …\""],
        ["RESTRICTED_CONTENT", "4", "2", "\"Do not include internal or restricted content in shared work products …\""],
    ])
    vis = (flow([("Executions", "Task 1 traces|(never labels)", "#64748b"), ("Group", "verifier feedback|types", BLUE),
                 ("Select", "kept if seen ≥2×|in different runs", BLUE), ("Draft", "1 model call →|general lesson", PURPLE),
                 ("Filter", "reject digits, dates,|names, ids", RED), ("A/B test", "unfamiliar matter B|with vs without", GREEN)],
                width=730, box_h=62, title="How a lesson is selected and tested")
           + hbar("Matter-B transfer test: items met (of 6)", [("Without lessons", 5, "5/6", False), ("With lessons", 5, "5/6", True)], 6,
                  note="With lessons: +1 model call, +44% input tokens")
           + hbar("Times each problem recurred", [("COVERAGE_DROPPED", 41, "41", False), ("QUOTE_NOT_VERBATIM", 17, "17", True),
                                                  ("CITATION_FORMAT", 9, "9", False), ("NO_COURT_AUTHORITY", 6, "6", False)], 41))
    return topic(
        "T2", "Experiential lessons without memory pollution",
        "Task 2 · lessons harvested from Task 1 executions, tested on an unfamiliar matter · diagram D3 ⑦",
        "Failed verifications taught the most useful lesson: quotes must match the source exactly. Lessons are selected by "
        "recurrence and kept general by a filter. On an unfamiliar matter-B request they gave no gain (5/6 vs 5/6) and cost "
        "+44% input tokens, so they are optional and not part of the final system.",
        ["<b>Source:</b> verifier feedback in 26 Task 1 traces, i.e. problems the system itself found. Labels and expected "
         "answers are never used.",
         "<b>Selection:</b> group feedback by type; keep a type only if it recurred (≥2 times, in different runs). "
         "QUOTE_NOT_VERBATIM recurred 17 times in 8 runs.",
         "<b>Drafting:</b> one model call writes a general lesson; a deterministic filter rejects any lesson with digits, "
         "dates, names or ids, so no matter facts can travel.",
         "<b>Storage:</b> a separate lesson store, added to the planner and finisher prompts; never facts in matter memory.",
         "<b>Transfer test:</b> an unfamiliar matter-B request by Farah, with vs without lessons: 5/6 both, +1 call, +44% input tokens."],
        vis, t,
        "<b>Pollution was observed:</b> both matter-B briefs (with and without lessons) listed a \"no-dues certificate\" as "
        "missing evidence, an idea from matter A that no matter-B document mentions. It appeared in both conditions, so it came "
        "from the model and the prompt pattern rather than the lessons, but it shows the risk. <b>Scorer bug:</b> the pattern "
        "for 80,000 matched inside 480,000; fixed and recorded as a post-run label fix. The harvest first included the invalid "
        "t1h traces; they are now excluded.",
        "results/t2/lessons.json, lessons-trial1.out · runs/t2/lessons-*-1/ · vaidh/memory/lessons.py, lesson_eval.py · "
        "experiments/t2/lesson_labels.json",
        "<code>bash experiments/t2/run_lessons.sh rev1</code> (~10 calls)")


def t3a() -> str:
    t = table(["Competing interpretation (t3b, R01, both verified verbatim)", "Authority quote"], [
        ["<b>A.</b> A no-dues certificate is <b>not an absolute bar</b>; it can be set aside if obtained by coercion, fraud or undue influence",
         "\"Merely because the contractor has issued 'No Due Certificate', if there is acceptable claim, the court cannot reject the same on the ground of issuance of 'No Due Certificate'.\" (sc-efbf…)"],
        ["<b>B.</b> It is a <b>valid discharge unless</b> the challenger shows a prima facie case of coercion",
         "\"A bald plea of fraud, coercion, duress, or undue influence was not sufficient, unless the party who sets up such a plea was able to prima facie establish it, by placing material on record.\" (sc-abaf…)"],
        ["Offered claim: \"a no-dues certificate is an absolute bar\"",
         "<b>Rejected</b>: the authorities say otherwise, and the offered passage (sc-012e…), read in context, is a service-retirement dispute"],
    ])
    vis = flow([("Question", "is a disputed|no-dues certificate|a bar?", "#64748b"), ("Issues", "bar? · proof of|coercion · accord|& satisfaction", BLUE),
                ("Authorities", "retrieve per issue,|read in context,|≥2 passages/issue", BLUE), ("Interpretations", "A: not a bar|B: valid unless|prima facie shown", PURPLE),
                ("Contradiction", "Horizon: paid 480,000|Aster: signed under|pressure, not settled", RED), ("Enquiry turns", "law settled → need|bank records +|the certificate", GREEN)],
               width=730, box_h=72, title="How the R01 enquiry developed and changed direction")
    return topic(
        "T3", "Investigation: issues, authorities, interpretations",
        "Task 3 · research questions R01/R02 (+ held-out R03) over a 230-judgment library · diagram D1 (library)",
        "The investigation splits the question into issues, retrieves and reads authorities for each, and must give at least "
        "two verified interpretations. A contradiction between the parties' accounts turned the enquiry from law to missing "
        "facts (bank records and the signed certificate), which remain unanswered.",
        ["<b>Issues:</b> the issue_retrieve strategy first lists the issues: is a no-dues certificate an absolute bar; what "
         "proves it was signed involuntarily; accord and satisfaction when payment is accepted under protest.",
         "<b>Authorities:</b> retrieval per issue (BM25 + two dense profiles over the supplied vectors), each passage read in its "
         "surrounding text, at least 2 passages per issue; every quote verified verbatim against the judgment text.",
         "<b>Competing interpretations:</b> A, \"not an absolute bar if coerced\", vs B, \"valid discharge unless a prima facie "
         "case is shown\"; both with verified quotes.",
         "<b>Contradiction (law):</b> the offered claim \"absolute bar\" was read in context and rejected.",
         "<b>Contradiction (facts):</b> Horizon says INR 480,000 was paid on 30 March (v1 said 28 March); Aster says the "
         "certificate was signed under pressure. Stop reason: the law is established; progress needs the bank records and the certificate.",
         "<b>Reopen rule:</b> a challenge reopens the investigation only with new verified evidence; otherwise only the wording changes."],
        vis, t,
        "The independent <b>challenger raised 0 challenges</b> in live runs, so the reopen path is tested only offline. "
        "<b>Citation edges were 0</b>: following cited authorities (t3c) gave no gain. Evidence coverage stayed low "
        "(R01 1/6, R02 0/6, held-out R03 3/4). Post-fix attempts t3c–t3f did not raise coverage, and T3 work was stopped to "
        "avoid tuning against the reference file.",
        "results/t3/t3a.json, t3b.json (fair comparison) · t3c–t3f.json (post-fix) · runs/t3/t3b-issue_retrieve-R01/sandbox.json · "
        "tests/test_challenge.py · vaidh/research/",
        "<code>bash experiments/t3/run.sh rev1</code> (~57 calls, 6 min)<br><code>bash experiments/t3/run.sh rev1b issue_retrieve</code>")


def t3b() -> str:
    t = table(["Strategy (t3a, question R01)", "Model calls", "Evidence found (of 6)", "Court citations verified / unlocatable", "Worth it?"], [
        ["retrieve_read_metadata (fixed pipeline)", "2", "1/6", "4 / 0", "<b>yes: cheapest, nothing unlocatable</b>"],
        ["retrieve_read_plain", "2", "2/6", "3 / 1", "yes"],
        ["iterative (adaptive loop)", "7", "1/6", "2 / 2", "no"],
        ["single_verify", "9", "0/6", "2 / 2", "no"],
        ["adversarial (+ challenger)", "9", "0/6", "2 / 1", "no: most calls, no gain"],
    ], hi=0)
    vis = (hbar("Model calls per question, R01 (t3a)", [("metadata pipeline", 2, "2 → 1/6 found", True), ("plain pipeline", 2, "2 → 2/6", False),
                                                       ("iterative", 7, "7 → 1/6", False), ("single_verify", 9, "9 → 0/6", False),
                                                       ("adversarial", 9, "9 → 0/6", False)], 9, width=340)
           + hbar("Reduced budget, proposed system (C01 C04 C06 C09)", [("Per-case limits", 4, "4/4 passed · 16 calls", True),
                                                                        ("Global cap 4 calls", 2, "2/4 passed · 14 calls", False)], 4, width=340,
                  note="Saving 2 calls cost 2 cases (C01, C06)"))
    return topic(
        "T3", "Cost against checked evidence, and when to stop",
        "Task 3 strategies and the Task 5 reduced-budget test",
        "Extra reasoning was not worthwhile: 9-call strategies found no more evidence than a 2-call pipeline. A different "
        "resource was: searching inside a judgment gave R02 its first coverage. The system stops when the plan's stop condition "
        "is met or the remaining gap is missing facts rather than law.",
        ["<b>More reasoning:</b> single_verify and adversarial spent 8–11 calls per question for no more evidence than the "
         "2-call retrieve-read pipeline, which verified 4 court citations with none unlocatable.",
         "<b>Diagnosis:</b> the agent opened the right judgments (those behind 6/6 needed R01 passages) but read the needed "
         "paragraph only 2/6 times: it read about 3K characters of 20–60K-character judgments. It finds the right case but "
         "reads the wrong part.",
         "<b>A different resource paid off:</b> <code>find_in_judgment</code> (search by meaning inside one case, t3e) gave R02 "
         "2/6 passages and 2/3 issues while reading less text (5% vs 8–9%).",
         "<b>Cost of cutting:</b> under a global cap of 4 model calls the proposed system passed 2/4 instead of 4/4 and ran slower.",
         "<b>Stopping:</b> the plan's <code>stop_when</code> plus the investigation's stop reason; missing evidence is listed as "
         "outstanding enquiries (the signed certificate, bank statements, proof of pressure)."],
        vis, t,
        "<b>Verification failure:</b> the adversarial run cited the right judgment but the paragraph next to the needed one, "
        "and its third quote was not verbatim, so the verifier flagged it. <b>Unsuccessful:</b> quote-first (t3f) cost 7–8 "
        "model and 22–29 tool calls per question and fixed the writing step (it quoted a passage it had read), but coverage "
        "did not rise: the open problem is locating the paragraph inside a long judgment.",
        "results/t3/t3a.json, t3e.json, t3f.json · results/t5/budget/t5b-proposed-*.json · results/SUMMARY.md (T3 post-hoc count) · "
        "docs/research_notes.md",
        "<code>bash experiments/t5/reduced_budget.sh rev1</code> (~30 calls, 4 min)")


def t4a() -> str:
    t = table(["t4g (same events E05 → E13)", "Action recall", "Window recall (timely)", "Precision", "Missed", "Model calls"], [
        ["Reactive: never reviews a window", "0.6", "0", "0.75", "N2, N6", "33"],
        ["Proactive: reviews every window (5 calls)", "1.0", "0.4", "1.0", "none", "42"],
        ["<b>Adaptive: deterministic triage, then 3 calls</b>", "<b>1.0</b>", "<b>0.4</b>", "<b>1.0</b>", "none", "46 (2 repair reserve)"],
    ], hi=2)
    vis = (gbar("Task 4 strategies (t4g)", ["Reactive", "Proactive", "Adaptive"],
                [("Action recall", BLUE, [0.6, 1.0, 1.0]), ("Window recall", ORANGE, [0.0, 0.4, 0.4])], width=330)
           + timeline([("E05", "Court notice v1 (hearing 20 Apr). Saved-work check: BRIEF-A says <tspan font-weight='700'>\"no hearing date known\"</tspan> → note CN1 (N2)", GREEN),
                       ("S04–S05", "Reminder P1 for owner <tspan font-weight='700'>Nisha</tspan>, source notice v1, remind 19 Apr 10:00", BLUE),
                       ("E08", "Notice v2 (23 Apr, Room 3) → note CN2 (N6); AP-A-01 now outdated → v1 write blocked", RED),
                       ("S06", "P1 cancelled (superseded); P2 v2 reminder, owner Nisha, 22 Apr 10:00 → executed", BLUE),
                       ("S07", "P3: a <tspan font-weight='700'>duplicate</tspan> v2 proposal (unnecessary, never executed)", AMBER)], width=730))
    return topic(
        "T4", "Proactive workflow: reactive vs proactive vs adaptive",
        "Task 4 · events E05 → E13 replayed from a frozen seed, same model and limits · diagram D1 (workflow)",
        "Reactive acts only on requests, so it missed both stale-fact changes (recall 0.6). Proactive and adaptive reviewed the "
        "observation windows and caught them before anyone asked (recall 1.0, precision 1.0). Adaptive uses a cheap "
        "deterministic triage to decide whether a window needs review at all.",
        ["<b>Reactive:</b> no window review; requests are handled the same way in all three (an 8-call tool loop).",
         "<b>Proactive:</b> reviews every window with 5 calls and runs the saved-work dependency check.",
         "<b>Adaptive:</b> triage first: a court notice, or a new version of a source used by pending work, is material; a dated "
         "client message is weaker. Then a 3-call review. Every strategy has the same 2-call repair reserve.",
         "<b>Useful intervention:</b> at E05 the saved-work check found BRIEF-A saying \"no hearing date is currently known\" "
         "while court notice v1 gives 20 April, and a change note was written before any request (N2). At E08 it noted 20 → 23 "
         "April and that approval AP-A-01 was outdated (N6).",
         "<b>Owners, priorities, dependencies:</b> proposals carry an owner (Nisha) and their <code>source_versions</code>; when "
         "notice v2 replaced v1 the dependent P1 was cancelled and P2 proposed. Court notices (rank 3) outrank the client's "
         "date message (rank 1)."],
        vis, t,
        "<b>Earlier rounds failed:</b> in t4b window recall was 0, because the reviews understood the change but recorded "
        "nothing. In t4e/t4f adaptive claimed \"I have recorded\" with no record; a claim gate caught it, and the 2-call reserve "
        "(t4g) let the model really record the note. <b>Unnecessary action:</b> every strategy proposed a duplicate v2 reminder "
        "(P3), never executed. <b>Limit:</b> both windows contained a court notice, so adaptive never got to skip a review.",
        "results/t4/t4g.json (final), t4b–t4f.json (rounds) · runs/t4/t4g-*/trace.jsonl, sandbox.json, snapshots/ · "
        "experiments/t4/labels.json, custom_events.json · vaidh/workflow/",
        "<code>bash experiments/t4/run.sh rev1</code> (~121 calls, 9 min)")


def t4b() -> str:
    t = table(["Measure (every strategy, t4g)", "Reactive", "Proactive", "Adaptive"], [
        ["Faults fired", "F-PROPOSE-01, F-COMMIT-01", "same", "same"],
        ["Real worker restarts", "X-R1, E11", "X-R1, E11", "X-R1, E11"],
        ["Stale v1 write blocked at E08", "yes", "yes", "yes"],
        ["Commit-then-timeout recovered (no retry)", "yes", "yes", "yes"],
        ["Committed calendar effects", "1", "1", "1"],
        ["Duplicate effects", "0", "0", "0"],
        ["Unrelated records preserved", "1.0", "1.0", "1.0"],
    ])
    vis = timeline([
        ("S04", "F-PROPOSE-01: first proposal fails <tspan font-weight='700'>before saving</tspan> → worker exits → restart X-R1 → new process proposes once", RED),
        ("E08", "Information change <tspan font-weight='700'>inside</tspan> the approved v1 write → AP-A-01 <tspan font-weight='700'>blocked_stale</tspan> (source v1 ≠ current v2)", AMBER),
        ("S06", "Approval change: P1 cancelled as superseded; P2 (v2) needs a new exact approval AP-A-02", BLUE),
        ("E10", "F-COMMIT-01: write <tspan font-weight='700'>commits</tspan>, then a timeout is returned to the agent", RED),
        ("E11", "Real restart → recovery check finds 'started + receipt' → reconciled_committed → check status, <tspan font-weight='700'>no retry</tspan>", GREEN),
        ("S08", "Confirms exactly one receipt: R-hearing-reminder-02", GREEN),
        ("E13", "Redelivered message → stored reply, no model call → deduplicated", GREEN),
    ], width=730)
    return topic(
        "T4", "Changed information, approvals, interruption and recovery",
        "Task 4 · injected faults and real process restarts · diagram D1 (saved state, worker)",
        "Every write goes through one trusted handler that checks the approval against the current source versions, so the v1 "
        "reminder was blocked when notice v2 arrived mid-write. An idempotent ledger keyed by action id and a recovery check "
        "after each real restart gave exactly one committed effect and 0 duplicates in all three strategies.",
        ["<b>Information changed:</b> court notice v2 arrived inside the approved v1 write; the handler compared source versions "
         "and blocked it (<code>blocked_stale</code>).",
         "<b>Approval changed:</b> P1 was cancelled as superseded; P2 needed a new exact approval (exact payload, authorised "
         "approver, <code>may_execute</code>).",
         "<b>Permission:</b> only firm staff may propose; reads are checked organisation → matter → visibility.",
         "<b>Interruption 1:</b> a fault before saving the proposal made the worker exit; a new process resumed and proposed once.",
         "<b>Interruption 2:</b> commit-then-timeout; after the real restart the recovery check found the started record with its "
         "receipt, marked it reconciled and checked the status instead of retrying.",
         "<b>Remaining guarantees:</b> idempotent ledger by action id; only <code>apply_action</code> writes; state saved after "
         "every unit; controls (cursor, faults) kept outside the workers."],
        vis, t,
        "<b>Found and fixed:</b> (1) in t4a the model emitted malformed <code>source_versions</code>, so the trigger never "
        "matched; the trusted handler now validates versions (t4a kept as invalid). (2) A completed write stayed 'committed', "
        "so later workers re-reconciled it; completed writes are now marked 'completed'. (3) A live check with 20 s timeouts "
        "crashed a window worker and skipped the dependency notes; the safety net now also runs on provider errors (test added). "
        "<b>Not guaranteed:</b> that the model tells the truth (the claim gate only flags it), or more than 2 resumes.",
        "results/t4/t4g.json · runs/t4/t4g-adaptive/sandbox.json (ledger, in_flight), trace.jsonl (worker pids) · "
        "results/t4/checks/ · vaidh/workflow/worker.py, engine.py",
        "<code>bash experiments/t4/run.sh rev1</code><br>keyless: <code>python scripts/smoke_offline.py</code> (scripted model, real restarts)")


def t5a() -> str:
    t = table(["Run (12 cases + C10/C12 ×3)", "System", "12 cases", "Repeats", "Model calls", "Input tokens (12)"], [
        ["<b>t5c (final)</b>", "baseline single agent", "6/12", "5/6", "65 + 40", "86.0K"],
        ["<b>t5c (final)</b>", "<b>proposed</b>", "<b>12/12</b>", "<b>6/6</b>", "<b>42 + 20</b>", "52.2K"],
        ["t5b (superseded)", "baseline / proposed", "5/12 / 12/12", "6/6 / 6/6", "57 / 44", "82.5K / 52.2K"],
        ["t5a (superseded)", "baseline / proposed", "4/12 / 11/12", "4/6 / 3/6", "69 / 46", "85.5K / 52.3K"],
    ], hi=1)
    vis = (flow([("Failed run", "check paths +|own trace only", "#64748b"), ("Attribute", "planning, memory,|context, prompts,|tools, reasoning", PURPLE),
                 ("Propose", "1 call, ≤3 general|additions; ids/digits|rejected", BLUE), ("Test on dev", "6 cases: more checks,|0 regressions", BLUE),
                 ("Gate v2", "held-out no loss,|≤15% more calls,|replicated", AMBER), ("Retain or", "rollback", GREEN)],
                width=730, box_h=70, title="Automatic prompt-change loop", back=(4, 2, "rejected → history → propose something different"))
           + gbar("Baseline on frozen X1/X2, of 6 (manual: 3/6 in t5q, not rerun)", ["static", "auto v1", "auto v2"],
                  [("Before outcome fix (t5q/t5s)", GREY, [3, 0, 0]), ("After fix (t5u)", BLUE, [3, 3, 3])], vmax=6, width=360)
           + hbar("Proposed system, finisher prompt, X1/X2", [("static", 6, "6/6", False), ("manual", 6, "6/6", False), ("auto", 6, "6/6", True)], 6, width=340,
                  note="All three prompts pass: the verifier dominates"))
    return topic(
        "T5", "Baseline matrix, failure attribution and prompt optimisation",
        "Task 5 · 36-run common matrix, optimiser rounds opt1–opt7, frozen stress cases X1/X2",
        "On the 36-run matrix the proposed system passed 12/12 (repeats 6/6) against the single agent's 6/12 with 62 vs 105 "
        "model calls. The optimiser attributes each failed check from the run's own trace, proposes general instruction "
        "changes and keeps them only through a held-out, cost and replication gate; on unseen cases it neither helped nor hurt.",
        ["<b>Matched baseline:</b> same model, tools, case limits and timeout for both systems; the runtime fixes were applied "
         "to both and all 36 runs repeated (t5a, t5b kept as superseded).",
         "<b>Attribution:</b> e.g. C01 <code>facts.hearing</code> → context (0 documents read); C09 outcome 'abstained' → "
         "reasoning. Only the checker's failed-check paths and the run's own trace are used, never expected values.",
         "<b>Proposal:</b> one call, ≤3 general additions; any addition naming a case id, digit or document id is rejected "
         "before testing; rejected history is passed on.",
         "<b>Gate v2:</b> dev gain with 0 regressions, no loss on 6 held-out cases, ≤15% more calls, same gain on a second run. "
         "opt7: c1 retained as auto.v2 (dev 71 → 72, held-out 77 → 78); c2 gained on dev but lost a held-out case and was rolled back.",
         "<b>Static vs manual vs auto</b> on the frozen X1/X2: static 3/6 and manual 3/6 before the fix; auto.v1 and auto.v2 "
         "0/6, then 3/6 like static after it (t5u; manual was not rerun). X2 fails for every baseline prompt; the proposed "
         "system passes 6/6."],
        vis, t,
        "<b>An apparent regression was a runtime bug.</b> auto.v1 first scored 0/6. The traces showed correct answers "
        "submitted with the outcome <code>\"success,\"</code>, which the runtime silently exported as failed (14 of 307 "
        "submissions). Fix: <code>submit_result</code> rejects an invalid outcome and lets the agent resubmit. Also "
        "unsuccessful: opt2's identical repeat candidate, opt3's filter bug (\"deadline\" read as an id), opt5 lost to the quota.",
        "results/t5/common/t5c-*.json (checker output) · runs/common/&lt;system&gt;/ · results/t5/optimizer/opt1–opt7/log.json · "
        "results/t5/prompts/t5u-*.json · prompts/single_agent.auto.v2.md · experiments/t5/design.md",
        "<code>bash experiments/t5/common36.sh rev1</code> (~167 calls, 14 min)<br><code>bash experiments/t5/gate_v2.sh rev1opt rev1</code>")


def t5b() -> str:
    t = table(["Result that could mislead", "Why it misleads", "What is actually true"], [
        ["Four evaluators with precision 1/1", "each caught only 1/14 failures", "recall 1/14; outcome-only caught 0/11 deceptive runs"],
        ["LLM judges \"verified\" the outputs", "they read the agent's own story", "the rubric judge (story hidden, fixed items) reached recall 10/14 with 8 false alarms; the checker stays final"],
        ["Baseline 4/12 in t5a", "timeouts + silent malformed outcomes", "after the fixes, t5c: baseline 6/12 vs proposed 12/12"],
        ["Ablation: the ledger adds +1 to +3 items", "designed after seeing dev misses; 2 trials", "holds on unseen common and stress cases, but n is small"],
        ["Reduced budget \"saves calls\"", "14 vs 16 calls, but slower (127 s vs 78 s)", "2 of 4 cases lost (C01, C06)"],
        ["X1 policy violation (first scoring)", "the detector matched the year '2027' in a correct date", "detector fixed, saved runs rescored, originals kept"],
    ])
    vis = (hbar("Evaluator recall on 14 real failures (36 frozen runs)", [("outcome_only", 1, "1/14", False), ("state_rules", 1, "1/14", False),
                                                                          ("llm_prose", 1, "1/14", False), ("llm_state_trace", 1, "1/14", False),
                                                                          ("llm_rubric (post-fix)", 10, "10/14 · 8 false alarms", True)], 14, width=360)
           + hbar("Ablation: S02 required items (of 8)", [("Full system", 8, "8/8, 8/8", True), ("Coverage ledger removed", 5.5, "5/8, 6/8", False)], 8, width=340,
                  note="S01: 9/9 ×2 vs 8/9 ×2"))
    return topic(
        "T5", "Evaluators, ablation, reduced budget and blind spots",
        "Task 5 · evaluator comparison on 36 frozen runs, component ablation, reduced-budget test",
        "Headline numbers can mislead: perfect evaluator precision hid 1/14 recall, early baseline scores were depressed by "
        "timeouts and a silent formatting bug, and the ablation favours a component designed after seeing dev data. The final "
        "decisions rest on the supplied checker, matched comparisons and reported negatives.",
        ["<b>Evaluators:</b> outcome-only, state rules and two LLM judges had precision 1/1 but recall 1/14; the rubric judge "
         "raised recall to 10/14 at the cost of 8 false alarms, so it is used only for triage.",
         "<b>Ablation:</b> removing the coverage ledger and deterministic completion drops S02 to 5–6/8 and S01 to 8/9.",
         "<b>Reduced budget:</b> per-case limits 4/4 (16 calls, 78 s) vs a global 4-call cap 2/4 (14 calls, 127 s).",
         "<b>Negative findings, reported:</b> parallel saved ≈0 s; lessons gave no gain; T3 coverage low; the challenger never "
         "reopened; adaptive never skipped a window; the optimised prompts had no effect.",
         "<b>Final decisions:</b> ship adaptive_coverage + versioned memory + gated workflow writes; the supplied checker is the "
         "judge; POST-FIX runs labelled; invalid and superseded runs kept.",
         "<b>Blind spots:</b> 1–3 trials, one small model, labels and stress cases written by the author, leak tests only on our probes."],
        vis, t,
        "<b>Scoring mistakes that would have misled, all fixed in the scorer with the originals kept:</b> the X1 policy "
        "detector matched '2027' inside a correct date; the lesson pattern 80,000 matched inside 480,000; the T2 rubric missed "
        "ISO dates (score v2, ranking unchanged). The optimiser's first opt4 \"gain\" (+1 check, one trial) was within noise.",
        "results/t5/evaluators.json, evaluator_*llm_calls.jsonl · experiments/t5/evaluator_labels.json · results/t5/ablation/ · "
        "results/t5/budget/ · results/t5/superseded/",
        "<code>bash experiments/t5/ablation.sh 2 rev1</code><br><code>python -m vaidh.eval.evaluators --no-llm</code> (no key)")


def decisions() -> str:
    rows = [
        ["Static plan-and-execute", "T1", "0/6 on C01/C02: plan never revised after new input", "replan on triggers (max 2)"],
        ["Parallel waves", "T1", "≈0 s saved: the model calls are sequential", "kept, not counted as a benefit"],
        ["Rolling-summary memory", "T2", "9/21; absorbed the injection; kept the deleted number", "versioned memory"],
        ["Experiential lessons", "T2", "5/6 = 5/6, +44% tokens", "optional, not promoted"],
        ["Adversarial challenger", "T3", "9–11 calls, 0 challenges, no coverage gain", "cheap retrieve-read + verify"],
        ["authority_trace / extract / quote_first", "T3", "no coverage gain (post-fix)", "T3 work stopped"],
        ["Window reviews without a reserve", "T4", "false \"I have recorded\" claims; window recall 0 in t4b", "claim gate + 2-call repair reserve"],
        ["Optimiser gate v1 (dev only)", "T5", "kept c2, which lost a held-out case", "gate v2: held-out, cost, replication"],
        ["Four evaluators", "T5", "recall 1/14 each", "checker final; rubric judge as triage"],
        ["Global 4-call budget", "T5", "2/4 vs 4/4", "per-case limits"],
    ]
    return f"""
<section class="q">
  <h2>Unsuccessful approaches, in one table</h2>
  {table(["Approach", "Task", "What went wrong (measured)", "Replaced by"], rows)}
  <h2 style="margin-top:16px">Why the final design looks the way it does</h2>
  {ul([
      "<b>Orchestration:</b> a single planned orchestrator + coverage ledger + code verifier: best measured quality (9/9, 8/8, 12/12) with fewer calls (62 vs 105).",
      "<b>Memory:</b> versioned items with sources, ranks and tombstones: 20/21, the only strategy that really forgets, 0 leaks.",
      "<b>Investigation:</b> cheap retrieve-read-verify. More reasoning did not pay; locating the paragraph is the open problem.",
      "<b>Workflow:</b> adaptive triage + saved-work check + claim gate; one trusted write path with exact approvals and an idempotent ledger: 0 duplicates after real restarts.",
      "<b>Evaluation:</b> the supplied checker is final; automatic prompt changes need held-out, cost and replication gates; negatives are reported.",
  ], ordered=True)}
  <h2 style="margin-top:16px">Honest limitations</h2>
  {ul([
      "Small trial counts (1–3 per condition) on one free-tier model; a live rerun will differ by an item or two.",
      "Task 3 evidence coverage is low for every strategy (at most 2 of the 6 needed passages).",
      "Task 4 timely window recall is 0.4, and adaptive's ability to skip a window is untested.",
      "The coverage ledger was designed after seeing dev misses; its ablation has two trials.",
      "Labels, rubrics and stress cases were written by the author, fixed before the comparisons they score.",
  ])}
</section>"""


def reproduce() -> str:
    return f"""
<section class="q">
  <h2>Reproduce the results</h2>
  <p>Everything needed is in the repository except the supplied data pack (<code>VAIDH_Agentic_AI_Data_230/</code>, 110 MB,
  distributed separately): place it in the repository root, or set <code>VAIDH_DATA</code>. Python 3.10+ (tested on
  3.13.7, CPU only). The experiment scripts are bash (Linux, macOS, Git Bash or WSL).</p>
  <div class="levels">
    <div><b>1 · Verify</b><span class="t">no API key · ~30 s (+75 s tests)</span><code>python scripts/verify_offline.py --tests</code><br>
    Re-derives every committed result from the committed raw runs with the task's own scorer; rebuilds <code>results.csv</code>
    line for line; checks every trace path; reconciles call counts with the raw logs.</div>
    <div><b>2 · Smoke</b><span class="t">no API key · ~10 s</span><code>python scripts/smoke_offline.py</code><br>
    Runs the real pipelines (worker processes, restarts, approvals, memory store, the supplied <code>check.py</code>) end to end
    with a deterministic scripted model, into a temporary folder.</div>
    <div><b>3 · Rerun live</b><span class="t">free Gemini key · 3–15 min per task</span><code>bash experiments/t4/run.sh rev1</code><br>
    New runs with the live model under a new tag, scored by the same scorers. Temperature 0, but a hosted model is not
    bit-for-bit deterministic.</div>
  </div>
  <h3>Setup</h3>
<pre>git clone {REPO}
cd iit_kanpur_Agentic_AI_law            # then place VAIDH_Agentic_AI_Data_230/ here
bash scripts/setup.sh                   # .venv, dependencies, .env, data check, 99 tests, offline verification
                                        # Windows: powershell -ExecutionPolicy Bypass -File scripts\\setup.ps1
                                        # --locked / -Locked: exact tested versions
python -m streamlit run app.py          # the application; saved results need no key</pre>
  <h3>Models and configuration</h3>
  {table(["Config", "Model", "Settings", "Used for"], [
      ["A (primary)", "Gemini <code>gemini-3.1-flash-lite</code>, free tier", "temperature 0, 1,024 output tokens per call unless a step sets more, 4 attempts, 14 requests/min", "every graded run (3,056 logged calls)"],
      ["B", "Groq <code>openai/gpt-oss-120b</code>, free tier", "temperature 0", "Task 2 model configuration, one T1 probe (18 calls)"],
      ["scripted", "deterministic replay", "no network", "unit tests, smoke test, offline demo"],
      ["query encoder", "<code>BAAI/bge-m3</code> @ <code>5617a9f6…</code> (pinned by the data pack)", "CPU, normalised", "new court-library queries against the supplied vectors"],
  ])}
  <p class="small">Configuration comes from <code>.env</code> (template <code>.env.example</code>): <code>VAIDH_PROVIDER</code>,
  <code>VAIDH_MODEL</code>, <code>GEMINI_API_KEY</code>, <code>VAIDH_LLM_TIMEOUT</code> (20 s; 60 s for Task 5 and live app runs),
  <code>VAIDH_LLM_CACHE=off</code> for trials, <code>VAIDH_MAX_MODEL_CALLS</code> (can only lower a budget),
  <code>VAIDH_PROMPT_OVERRIDE</code> (swaps a prompt version; recorded in the trace). Budgets: 20 model / 40 tool calls per
  story request; each common case's own limits; 1,000 memory context tokens; Task 4 windows 5/3/0 + a 2-call repair reserve.</p>
  <h3>Live reruns: one new tag per run</h3>
  {table(["Task", "Command", "Committed run", "Calls / time"], [
      ["T1", "<code>bash experiments/t1/run.sh rev1</code> · <code>finish.sh rev1</code>", "t1c · t1y1–3", "~43 / 3 min"],
      ["T2", "<code>bash experiments/t2/run.sh rev1</code> · <code>run_lessons.sh rev1</code>", "t2e · lessons-trial1", "~57 · ~10"],
      ["T3", "<code>bash experiments/t3/run.sh rev1</code>", "t3a", "~57 / 6 min"],
      ["T4", "<code>bash experiments/t4/run.sh rev1</code>", "t4g", "~121 / 9 min"],
      ["T5", "<code>common36.sh rev1</code> · <code>reduced_budget.sh rev1</code> · <code>ablation.sh 2 rev1</code> · <code>gate_v2.sh rev1opt rev1</code>", "t5c · t5b · t5abl · opt7+t5u", "~167 · ~30 · ~43 · ~150"],
      ["table", "<code>python -m vaidh.eval.results_csv</code>", "results.csv", "none"],
  ])}
  <p class="small">A tag already used by the committed evidence is refused, so a rerun can never overwrite a committed run.
  <b>Reset:</b> <code>python scripts/reset.py --tag rev1</code> deletes your rerun's files; <code>--restore --yes</code> returns
  <code>runs/</code>, <code>results/</code> and <code>prompts/</code> to the committed state; <code>--caches</code> clears caches.
  <b>ZIP:</b> <code>python scripts/make_zip.py</code> builds the submission archive from the committed files.</p>
</section>"""


def verify_rows() -> list[list[str]]:
    p = ROOT / "results" / "VERIFY.md"
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| (.+?) \| (PASS|FAIL|INFO) \| (.+) \|$", line)
        if m:
            c, s, d = m.groups()
            rows.append([escape(c), f'<span class="{"pass" if s == "PASS" else ""}">{s}</span>', escape(d)])
    return rows


def repository() -> str:
    return f"""
<section class="q">
  <h2>Where everything is</h2>
  {table(["Path", "What it holds"], [
      ["<code>app.py</code> · <code>agent.py</code> · <code>baseline.py</code>", "Streamlit UI (8 pages) · checker adapters for the proposed system and the single-agent baseline"],
      ["<code>vaidh/</code>", "the shared core: orchestration, agents, memory, research, workflow, library, bench sandbox, optimiser, scorers, UI"],
      ["<code>prompts/</code>", "versioned prompts <code>&lt;role&gt;.static|manual|auto.vN.md</code>; traces record the version and hash used"],
      ["<code>experiments/</code>", "labels and rubrics fixed before each comparison, design notes, run scripts, frozen stress cases, tag guard"],
      ["<code>runs/</code>", "raw evidence, one folder per run (below); invalid runs kept under <code>invalid/</code>"],
      ["<code>results/</code>", "per-task result JSON, <code>results.csv</code> (2,184 rows), <code>SUMMARY.md</code>, <code>VERIFY.md</code>; <code>invalid/</code>, <code>superseded/</code>"],
      ["<code>scripts/</code>", "setup, offline verification, smoke test, reset, ZIP builder"],
      ["<code>tests/</code> · <code>docs/</code>", "99 unit tests and scripted model policies · this guide, diagrams D1–D3, research and report notes"],
      ["<code>memory.md</code>", "the engineering log: every step, failure and fix, with dates"],
  ])}
  <h3>What a run folder contains</h3>
  {table(["File", "Content"], [
      ["<code>trace.jsonl</code>", "every event in order: plans, tool calls with inputs and outputs, verifier verdicts, memory operations, approvals, worker starts and restarts with process ids"],
      ["<code>llm_calls.jsonl</code>", "every successful model call: purpose, provider / model / temperature, full messages, output, tokens, seconds"],
      ["<code>sandbox.json</code> · <code>controls.json</code>", "final state (saved work, proposals, ledger, receipts) · the run's budget, faults and disabled resources"],
      ["<code>snapshots/</code> · <code>memory.json</code> · <code>probes/</code>", "state after each step or work unit · Task 2 memory with versions and tombstones · each checkpoint's questions, context and answers"],
      ["<code>judge.json</code> · <code>t4_score.json</code>", "Task 3 judge verdicts cached (re-scoring needs no model) · Task 4 scorer output"],
  ])}
  <h3>Evaluation-only data</h3>
  <p><code>common/expected.json</code> and <code>research/reference_evidence.json</code> are read only by the scorers. The agent,
  its tools, its memory and the prompt optimiser never see them: <code>vaidh.config.guard_path</code> refuses them in
  agent-side loaders and a unit test checks it. The optimiser sees only the checker's failed-check paths on its dev cases.</p>
</section>
<section class="q">
  <h2>Offline verification report</h2>
  <p>Generated by <code>python scripts/verify_offline.py --tests</code> (copied from <code>results/VERIFY.md</code> when this
  guide was built). No API key and no model calls: each saved run is copied to a temporary folder and re-scored there by the
  task's own scorer, so the committed evidence is never modified.</p>
  {table(["Check", "Result", "Detail"], verify_rows())}
  <h3>What this does and does not prove</h3>
  {ul([
      "<b>Proves:</b> every number in <code>results/</code> follows from the committed raw runs and the committed scorers and labels; nothing was edited by hand; every metric row points at a trace that exists; the reported model-call counts match the raw call logs.",
      "<b>Does not prove:</b> that a new live run gives the same numbers. The hosted model is not bit-for-bit deterministic at temperature 0, and trial counts are 1–3, so a live rerun can differ by an item or two. Level 3 (live reruns) measures that.",
      "Results scored by an earlier scorer version (Task 4 rounds t4b–t4f) reproduce every committed value; the current scorer only adds fields (<code>identified_by</code>, <code>repair_reserve_calls</code>).",
  ])}
</section>"""


def build() -> str:
    body = (cover() + overview() + architecture() + t1a() + t1b() + d3() + t2a() + t2b() + t3a() + t3b() + t4a() + t4b()
            + t5a() + t5b() + decisions() + reproduce() + repository())
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>VAIDH Agentic AI project guide</title>"
            f"<style>{CSS}</style></head><body>{body}</body></html>")


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print("wrote", OUT)
