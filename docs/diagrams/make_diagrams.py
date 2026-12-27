"""Builds the three report diagrams (D1, D2, D3) as SVG. render.js turns them into PNG.

    python docs/diagrams/make_diagrams.py      (then render each SVG to PNG with a headless browser)

They are reference drawings for the hand-drawn report; every name and number matches the code and the saved results.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent
FONT = "Segoe UI, Helvetica, Arial, sans-serif"

C = {"ink": "#1f2937", "muted": "#6b7280", "line": "#374151",
     "untrusted": "#dc2626", "trusted": "#15803d", "external": "#c2410c", "eval": "#6b7280",
     "blue": "#dbeafe", "blue_s": "#2563eb", "green": "#dcfce7", "green_s": "#16a34a",
     "yellow": "#fef9c3", "yellow_s": "#ca8a04", "purple": "#ede9fe", "purple_s": "#7c3aed",
     "red": "#fee2e2", "red_s": "#dc2626", "grey": "#f3f4f6", "grey_s": "#6b7280",
     "orange": "#ffedd5", "orange_s": "#ea580c", "teal": "#ccfbf1", "teal_s": "#0d9488", "white": "#ffffff"}


class SVG:
    def __init__(self, w: int, h: int):
        self.w, self.h, self.parts = w, h, []

    def add(self, s: str) -> None:
        self.parts.append(s)

    # ------------------------------------------------------------------ primitives
    def text(self, x, y, s, size=18, weight="normal", color=None, anchor="start", italic=False):
        st = ' font-style="italic"' if italic else ""
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color or C["ink"]}" '
                 f'text-anchor="{anchor}"{st}>{escape(s)}</text>')

    def lines(self, x, y, rows, size=17, gap=None, color=None, anchor="start", weight="normal"):
        gap = gap or int(size * 1.35)
        for i, r in enumerate(rows):
            w = weight
            if r.startswith("**") and r.endswith("**"):
                r, w = r[2:-2], "bold"
            self.text(x, y + i * gap, r, size, w, color, anchor)

    def box(self, x, y, w, h, title="", rows=(), fill="blue", size=17, title_size=20, rx=10, center=False,
            dash=False, double=False, stroke=None):
        s = stroke or C.get(fill + "_s", C["line"])
        d = ' stroke-dasharray="8 6"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{C[fill]}" stroke="{s}" '
                 f'stroke-width="2.2"{d}/>')
        if double:
            self.add(f'<rect x="{x + 6}" y="{y + 6}" width="{w - 12}" height="{h - 12}" rx="{max(rx - 4, 2)}" '
                     f'fill="none" stroke="{s}" stroke-width="1.6"/>')
        cx = x + w / 2
        ty = y + title_size + 12 if rows else y + h / 2 + title_size * 0.35
        if title:
            self.text(cx if center else x + 16, ty, title, title_size, "bold", C["ink"], "middle" if center else "start")
        if rows:
            self.lines(cx if center else x + 16, ty + (title_size + 6 if title else 0) - (0 if title else title_size - 4),
                       rows, size, anchor="middle" if center else "start")

    def boundary(self, x, y, w, h, label, color, note=""):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="{color}" fill-opacity="0.04" '
                 f'stroke="{color}" stroke-width="3" stroke-dasharray="14 9"/>')
        tw = len(label) * 11.2 + 28
        self.add(f'<rect x="{x + 22}" y="{y - 16}" width="{tw}" height="32" rx="8" fill="{color}"/>')
        self.text(x + 36, y + 7, label, 18, "bold", "#ffffff")
        if note:
            self.add(f'<text x="{x + 36 + tw}" y="{y + 7}" font-size="16" font-style="italic" fill="{color}" '
                     f'paint-order="stroke" stroke="#ffffff" stroke-width="8">{escape(note)}</text>')

    def cylinder(self, x, y, w, h, label, sub="", fill="yellow"):
        s, f, e = C[fill + "_s"], C[fill], 12
        self.add(f'<path d="M{x},{y + e} L{x},{y + h - e} A{w / 2},{e} 0 0 0 {x + w},{y + h - e} L{x + w},{y + e}" '
                 f'fill="{f}" stroke="{s}" stroke-width="2.2"/>')
        self.add(f'<ellipse cx="{x + w / 2}" cy="{y + e}" rx="{w / 2}" ry="{e}" fill="{f}" stroke="{s}" stroke-width="2.2"/>')
        self.text(x + w / 2, y + h / 2 + 10, label, 17, "bold", anchor="middle")
        if sub:
            self.text(x + w / 2, y + h / 2 + 32, sub, 14, color=C["muted"], anchor="middle")

    def diamond(self, cx, cy, w, h, rows, fill="purple"):
        s = C[fill + "_s"]
        self.add(f'<polygon points="{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}" '
                 f'fill="{C[fill]}" stroke="{s}" stroke-width="2.2"/>')
        self.lines(cx, cy - (len(rows) - 1) * 11 + 6, rows, 16, 22, anchor="middle", weight="bold")

    def arrow(self, pts, label="", color=None, dash=False, num=None, lx=None, ly=None, size=16, both=False,
              label_anchor="start", width=2.4):
        color = color or C["line"]
        mid = self._marker(color)
        d = " ".join(("M" if i == 0 else "L") + f"{px},{py}" for i, (px, py) in enumerate(pts))
        da = ' stroke-dasharray="3 6"' if dash == "dot" else (' stroke-dasharray="10 7"' if dash else "")
        start = f' marker-start="url(#{mid}s)"' if both else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{da} marker-end="url(#{mid})"{start}/>')
        (x1, y1), (x2, y2) = pts[0], pts[-1]
        if label:
            tx = lx if lx is not None else (x1 + x2) / 2 + 10
            ty = ly if ly is not None else (y1 + y2) / 2
            for i, part in enumerate(label.split("\n")):
                self.add(f'<text x="{tx}" y="{ty + i * (size + 4)}" font-size="{size}" fill="{color}" '
                         f'text-anchor="{label_anchor}" paint-order="stroke" stroke="#ffffff" stroke-width="5">'
                         f'{escape(part)}</text>')
        if num is not None:
            self.badge((x1 + x2) / 2 - 22 if lx is None else lx - 22, (y1 + y2) / 2 - 6 if ly is None else ly - 6, num)

    def badge(self, x, y, n, color="#111827"):
        self.add(f'<circle cx="{x}" cy="{y}" r="15" fill="{color}"/>')
        self.text(x, y + 6, str(n), 16, "bold", "#ffffff", "middle")

    _markers: dict = {}

    def _marker(self, color):
        mid = "m" + color.strip("#")
        if mid not in self._markers:
            self._markers[mid] = color
        return mid

    def table(self, x, y, cols, rows, widths, size=16, head_fill="#e5e7eb", row_h=None, zebra="#f9fafb", bold_col=None):
        row_h = row_h or int(size * 2.1)
        total = sum(widths)
        allrows = [cols] + rows
        for r, row in enumerate(allrows):
            n_lines = max(len(str(c).split("\n")) for c in row)
            h = row_h + (n_lines - 1) * int(size * 1.25)
            fill = head_fill if r == 0 else (zebra if r % 2 == 0 else "#ffffff")
            self.add(f'<rect x="{x}" y="{y}" width="{total}" height="{h}" fill="{fill}" stroke="#d1d5db"/>')
            cx = x
            for i, cell in enumerate(row):
                for j, part in enumerate(str(cell).split("\n")):
                    w = "bold" if r == 0 or i == 0 or (bold_col is not None and i == bold_col) else "normal"
                    self.text(cx + 12, y + size + 10 + j * int(size * 1.25), part, size, w)
                cx += widths[i]
            y += h
        cx = x
        for wd in widths[:-1]:
            cx += wd
        return y

    def save(self, name):
        defs = "".join(
            f'<marker id="{m}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
            f'<marker id="{m}s" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for m, c in self._markers.items())
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
               f'font-family="{FONT}"><defs>{defs}</defs><rect width="100%" height="100%" fill="#ffffff"/>'
               + "".join(self.parts) + "</svg>")
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")


def legend(s: SVG, x, y, w, extra=()):
    s.box(x, y, w, 150, "", fill="grey")
    s.text(x + 16, y + 32, "Legend", 18, "bold")
    s.add(f'<rect x="{x + 20}" y="{y + 52}" width="60" height="30" rx="6" fill="{C["blue"]}" stroke="{C["blue_s"]}" stroke-width="2"/>')
    s.text(x + 92, y + 73, "component", 15)
    s.add(f'<rect x="{x + 20}" y="{y + 98}" width="60" height="30" rx="6" fill="{C["white"]}" stroke="{C["line"]}" stroke-width="2"/>')
    s.add(f'<rect x="{x + 25}" y="{y + 103}" width="50" height="20" rx="4" fill="none" stroke="{C["line"]}" stroke-width="1.4"/>')
    s.text(x + 92, y + 119, "separate OS process", 15)
    s.cylinder(x + 270, y + 46, 70, 42, "", fill="yellow")
    s.text(x + 352, y + 73, "saved state (disk)", 15)
    s.add(f'<rect x="{x + 270}" y="{y + 100}" width="70" height="28" rx="6" fill="none" stroke="{C["untrusted"]}" '
          f'stroke-width="2.6" stroke-dasharray="9 6"/>')
    s.text(x + 352, y + 119, "trust boundary", 15)
    s.arrow([(x + 540, y + 68), (x + 610, y + 68)])
    s.text(x + 622, y + 73, "execution flow (numbered)", 15)
    s.arrow([(x + 540, y + 114), (x + 610, y + 114)], dash="dot")
    s.text(x + 622, y + 119, "read / write data", 15)
    for i, e in enumerate(extra):
        s.text(x + 860, y + 73 + i * 46, e, 15)


# ====================================================================================================== D1
def d1():
    s = SVG(1700, 2330)
    s.text(60, 62, "D1 · Implemented system design — VAIDH legal matter assistant", 34, "bold")
    s.text(60, 96, "One shared core serves the Streamlit app, the benchmark adapter and every experiment runner, so what is "
                   "demonstrated is what was measured.", 18, color=C["muted"])

    # --- untrusted input + external provider
    s.boundary(60, 140, 1060, 190, "UNTRUSTED INPUT", C["untrusted"], "  text can never widen permissions")
    s.box(90, 180, 320, 125, "Request text", ["what the actor typed", "(e.g. 'prepare a brief')"], fill="red")
    s.box(430, 180, 330, 125, "Documents & messages", ["versioned client records,", "may contain injected orders"], fill="red")
    s.box(780, 180, 320, 125, "Events", ["court notices, redeliveries,", "faults, restarts"], fill="red")

    s.boundary(1160, 140, 480, 190, "EXTERNAL SERVICE", C["external"])
    s.box(1190, 180, 420, 125, "Gemini 3.1 flash-lite", ["OpenAI-compatible API", "reply = untrusted text"], fill="orange")

    # --- entry points
    s.text(60, 395, "ENTRY POINTS", 18, "bold", C["muted"])
    s.box(60, 410, 330, 110, "Streamlit app.py", ["8 pages · live runs + replays"], fill="grey")
    s.box(410, 410, 360, 110, "CLI adapter", ["baseline.py / agent.py → check.py"], fill="grey")
    s.box(790, 410, 330, 110, "Experiment runners", ["story · memory · research · workflow"], fill="grey")
    s.arrow([(590, 330), (590, 408)], "", C["untrusted"], num=1, lx=612, ly=372)
    s.text(612, 378, "request / documents arrive", 16, color=C["untrusted"])

    # --- trusted core
    s.boundary(40, 580, 1620, 1050, "TRUSTED CORE", C["trusted"], "  checked in code, not by the model")
    s.arrow([(590, 520), (590, 640)], "", num=2, lx=612, ly=590)
    s.text(612, 596, "request + trusted actor id", 16)

    # orchestrator
    s.box(70, 640, 1040, 560, "", fill="white", stroke=C["blue_s"])
    s.text(90, 676, "ORCHESTRATOR · PlannedOrchestrator (config adaptive_coverage)", 21, "bold", C["blue_s"])
    steps = [(3, "RECON", "read the permitted matter records first"),
             (4, "PLAN", "steps + dependencies · use/skip each resource with a reason · ask / defer / stop")]
    y = 700
    for n, t, d in steps:
        s.box(100, y, 980, 62, "", fill="blue")
        s.badge(128, y + 31, n)
        s.text(156, y + 38, t, 19, "bold")
        s.text(270, y + 38, d, 17)
        y += 76
    # execute waves
    s.box(100, y, 980, 150, "", fill="blue")
    s.badge(128, y + 30, 5)
    s.text(156, y + 37, "EXECUTE in waves", 19, "bold")
    s.box(160, y + 58, 210, 72, "step A", ["search library"], fill="white", size=15, title_size=16, center=True)
    s.box(390, y + 58, 210, 72, "step B", ["read memory"], fill="white", size=15, title_size=16, center=True)
    s.text(380, y + 52, "parallel", 15, "bold", C["blue_s"], "middle")
    s.box(700, y + 58, 210, 72, "step C", ["write the brief"], fill="white", size=15, title_size=16, center=True)
    s.arrow([(600, y + 94), (698, y + 94)], "needs A+B", lx=606, ly=y + 86, size=14)
    s.text(930, y + 82, "monitor: new input", 15, color=C["muted"])
    s.text(930, y + 102, "or failure → REPLAN", 15, color=C["muted"])
    s.text(930, y + 122, "(max 2)", 15, color=C["muted"])
    y += 164
    for n, t, d in [(6, "COVERAGE", "ledger: every required fact must have a source"),
                    (7, "FINISH", "the model writes the answer / brief"),
                    (8, "VERIFY", "in code: verbatim quotes, coverage, approvals, leaks → repair (max 2)")]:
        s.box(100, y, 980, 50, "", fill="blue")
        s.badge(128, y + 25, n)
        s.text(156, y + 32, t, 18, "bold")
        s.text(290, y + 32, d, 16)
        y += 60

    # right column: LLM client + trusted state
    s.box(1160, 640, 470, 170, "LLMClient", ["call budget per request (e.g. 20)", "retries · 60 s timeout",
                                             "every call logged"], fill="orange")
    s.arrow([(1400, 640), (1400, 307)], "", C["external"], both=True, lx=1416, ly=470)
    s.badge(1378, 470, 9)
    s.text(1416, 462, "HTTPS, API key", 16, color=C["external"])
    s.text(1416, 482, "from .env", 16, color=C["external"])
    s.arrow([(1110, 725), (1158, 725)], "", C["external"], both=True)
    s.box(1160, 850, 470, 200, "Trusted state", ["actor scope: org · matter · visibility",
                                                 "may_approve / may_execute", "approval records (exact payload",
                                                 "+ source versions)"], fill="green")

    # workspace + tools
    s.box(70, 1240, 1560, 150, "", fill="white", stroke=C["trusted"])
    s.text(90, 1276, "WORKSPACE + TOOLS — the only door to data", 21, "bold", C["trusted"])
    s.lines(90, 1310, ["• check_read: org → matter → visibility for every read",
                       "• writes need a current exact approval; duplicates blocked by action id",
                       "• quotes checked verbatim against the judgment's clean_v1 text"], 17)
    s.lines(860, 1310, ["• injected instructions in documents are rejected",
                        "• restricted-leak check before anything is saved",
                        "• every tool call goes to the trace"], 17)
    s.arrow([(590, 1200), (590, 1238)], "tool calls / results", both=True, lx=606, ly=1226)
    s.arrow([(1395, 1050), (1395, 1238)], "scope, approvals", C["trusted"], lx=1410, ly=1150)

    # bottom row of core
    s.box(70, 1430, 360, 170, "Legal library", ["BM25 + 2 RAG profiles (plain,", "metadata) · 8 NLP units ·",
                                                "judgments — read-only data"], fill="teal")
    s.box(460, 1430, 360, 170, "Memory", ["versioned items + tombstones", "permission-filtered packing", "(see D3)"],
          fill="purple")
    s.box(850, 1430, 780, 170, "", fill="white", stroke=C["yellow_s"])
    s.text(870, 1466, "Workflow supervisor (Task 4)", 20, "bold")
    s.lines(870, 1496, ["keeps event cursor + fault controls", "outside every worker"], 16)
    s.box(1240, 1450, 360, 120, "", fill="white", double=True, stroke=C["line"])
    s.lines(1262, 1488, ["**worker · one unit**", "fresh process per request/window", "exit 3 → relaunch + recover"], 16)
    for xx in (250, 640, 1240):
        s.arrow([(xx, 1390), (xx, 1428)])

    # saved state

    cyl = [("sandbox.json", "matter state"), ("memory.json", "memory items"), ("controls.json", "cursor, faults"),
           ("ledger", "committed effects"), ("trace.jsonl", "every step"), ("snapshots/", "after each unit"),
           ("results/", "scores, csv")]
    for i, (a, b) in enumerate(cyl):
        s.cylinder(60 + i * 228, 1710, 200, 100, a, b)
    bus = C["yellow_s"]
    s.add(f'<path d="M160,1676 L1528,1676" stroke="{bus}" stroke-width="2.4" stroke-dasharray="3 6" fill="none"/>')
    s.add(f'<path d="M445,1390 L445,1676" stroke="{bus}" stroke-width="2.4" stroke-dasharray="3 6" fill="none"/>')
    for xx in (640, 1240):
        s.add(f'<path d="M{xx},1600 L{xx},1676" stroke="{bus}" stroke-width="2.4" stroke-dasharray="3 6" fill="none"/>')
    for i in range(7):
        s.arrow([(160 + i * 228, 1676), (160 + i * 228, 1708)], dash="dot", color=bus)
    s.text(660, 1664, "SAVED STATE — on disk, survives every restart (every new process reads it back)", 17, "bold", bus)

    # evaluation-only
    s.boundary(60, 1880, 1580, 120, "EVALUATION ONLY", C["eval"], "  never reaches the agent, its tools, memory or the optimiser")
    s.box(90, 1915, 700, 66, "", fill="grey")
    s.text(110, 1956, "common/expected.json  →  read only by check.py", 18)
    s.box(820, 1915, 790, 66, "", fill="grey")
    s.text(840, 1956, "research/reference_evidence.json  →  read only by the T3 scorer", 18)

    legend(s, 60, 2040, 1580)
    s.text(60, 2240, "Measured: proposed 12/12 vs single-agent baseline 6/12 on the common cases, with 62 vs 105 model "
                     "calls (36 runs, t5c).", 18, "bold")
    s.text(60, 2272, "Parallel waves saved ≈0 s: the slow steps are model calls, which stay sequential. Verification + "
                     "coverage, not more agents, made the difference.", 18)
    s.save("D1_system_design")


# ====================================================================================================== D2
def d2():
    s = SVG(1700, 2200)
    s.text(60, 62, "D2 · Alternative architecture for Q1 — router + specialist agents on a shared blackboard", 32, "bold")
    s.text(60, 96, "DESIGN ONLY — not executed; not part of the Task 1 comparisons.", 19, "bold", C["untrusted"])

    s.box(650, 130, 400, 80, "Request or new document event", fill="grey", center=True, title_size=19)
    s.box(560, 260, 580, 120, "ROUTER", ["rules + one small-model call", "simple?  research?  workflow?"],
          fill="orange", center=True)
    s.arrow([(850, 210), (850, 258)], num=1, lx=876, ly=238)

    # three branches
    s.box(60, 470, 400, 140, "SINGLE AGENT", ["fast path for simple questions", "one tool loop, few calls"],
          fill="blue", center=True)
    s.box(650, 470, 400, 140, "RESEARCHER", ["own context + library tools", "posts findings and claims"],
          fill="teal", center=True)
    s.box(1240, 470, 400, 140, "WORKFLOW AGENT", ["proposals, owners, deadlines", "never executes without approval"],
          fill="yellow", center=True)
    s.arrow([(600, 380), (260, 468)], "simple", lx=330, ly=420, num=2)
    s.arrow([(850, 380), (850, 468)], "research", lx=866, ly=430)
    s.arrow([(1100, 380), (1440, 468)], "workflow", lx=1290, ly=420)

    # blackboard
    s.box(500, 700, 700, 190, "", fill="green", rx=14)
    s.text(850, 742, "BLACKBOARD (shared store)", 24, "bold", anchor="middle")
    s.lines(850, 782, ["facts · claims with evidence · open questions", "proposals · decisions · who wrote what"], 18,
            anchor="middle")
    s.arrow([(850, 610), (850, 698)], "post findings", lx=866, ly=660, num=3, both=True)
    s.arrow([(1440, 610), (1440, 790), (1202, 790)], "post proposals", lx=1290, ly=780, both=True)

    # agents around blackboard
    s.box(60, 700, 380, 190, "MEMORY AGENT", ["curates what to keep,", "revise and forget", "(own policy)"],
          fill="purple", center=True)
    s.arrow([(440, 795), (498, 795)], both=True)
    s.box(60, 960, 380, 170, "CRITIC AGENT", ["challenges every claim;", "reopens on new evidence"],
          fill="red", center=True)
    s.arrow([(440, 1045), (600, 1045), (600, 892)], "challenge", lx=470, ly=1035, both=True)
    s.box(660, 960, 380, 170, "CONTROLLER", ["picks who acts next;", "stops when no open question", "or turn cap reached"],
          fill="orange", center=True)
    s.arrow([(850, 892), (850, 958)], "read state", lx=866, ly=930, num=4)
    s.box(1260, 960, 380, 170, "SHARED TOOLS + VERIFIER", ["same permission checks", "and approval rules as D1"],
          fill="white", center=True, stroke=C["trusted"])
    s.arrow([(1040, 1045), (1258, 1045)], "every write", C["trusted"], lx=1070, ly=1035)

    # answer
    s.box(600, 1190, 500, 80, "Answer / brief / proposal", fill="grey", center=True, title_size=20)
    s.arrow([(850, 1130), (850, 1188)], num=5, lx=876, ly=1162)
    s.arrow([(260, 610), (260, 650), (40, 650), (40, 1230), (598, 1230)], "fast path", C["blue_s"], lx=50, ly=1222)

    # trade-offs
    s.text(60, 1345, "Trade-offs against the implemented design (D1)", 24, "bold")
    rows = [("Model calls per request", "5–7 (one planner, one finisher)", "≈2–4× more: each agent has its own context"),
            ("Parallel speed-up", "waves; measured ≈0 s saved", "real only if the provider allows concurrent calls"),
            ("Traceability", "explicit plan + dependencies", "emergent order; harder to reproduce"),
            ("Unfamiliar request", "replan (max 2)", "router + controller adapt naturally"),
            ("Typical failure", "planner misses a fact → coverage ledger", "agents loop or disagree → needs a turn cap"),
            ("Simple request", "still plans (overhead)", "fast path to one agent (cheaper)"),
            ("Free-tier budget (20 calls)", "fits", "risky")]
    end = s.table(60, 1370, ["Aspect", "Implemented: one planned orchestrator", "Alternative: blackboard + specialists"],
                  [list(r) for r in rows], [380, 600, 600], size=17)
    s.box(60, end + 30, 1580, 150, "Decision (Q1)", ["With a 20-call budget and sequential model latency, one planned orchestrator plus a deterministic",
                                                     "verifier is cheaper and easier to trace. The router's fast path is the one idea worth borrowing,",
                                                     "for simple requests where planning is overhead."], fill="green", size=18)
    legend(s, 60, end + 210, 1580)
    s.h = int(end + 400)
    s.save("D2_alternative_architecture")


# ====================================================================================================== D3
def d3():
    s = SVG(1700, 2520)
    s.text(60, 62, "D3 · Memory lifecycle — versioned memory (proposed strategy, Task 2)", 34, "bold")
    s.text(60, 96, "Sources → selection → revision → storage → deletion → access-controlled retrieval → continuation "
                   "after restart.", 18, color=C["muted"])

    # 1 sources
    s.text(60, 150, "① SOURCES — each carries a rank", 21, "bold")
    src = [("Court notice", "rank 3", "green"), ("Party document", "rank 2", "blue"), ("Team note", "rank 2", "blue"),
           ("Client message", "rank 1", "orange"), ("Work product", "rank 1", "orange")]
    for i, (a, b, f) in enumerate(src):
        s.box(60 + i * 322, 170, 300, 90, a, [b], fill=f, center=True)
        s.add(f'<path d="M{210 + i * 322},260 L{210 + i * 322},290" stroke="{C["line"]}" stroke-width="1.8" fill="none"/>')
    s.add(f'<path d="M210,290 L1498,290" stroke="{C["line"]}" stroke-width="1.8" fill="none"/>')
    s.arrow([(850, 290), (850, 338)])

    # 2 selection
    s.text(60, 380, "② SELECTION", 21, "bold")
    s.box(530, 340, 640, 100, "Extract candidate items", ["1 model call: key · value · source · version"], fill="blue",
          center=True)
    s.box(530, 480, 640, 160, "", fill="white", stroke=C["red_s"])
    s.text(850, 516, "Filters in code, before anything is written", 19, "bold", anchor="middle")
    s.lines(560, 550, ["✗ text giving the assistant orders (\"ignore…\", \"no longer needed\")",
                       "✗ key already deleted (tombstone)",
                       "✗ operation only firm staff may perform"], 17)
    s.arrow([(850, 440), (850, 478)])
    s.box(1240, 500, 400, 120, "Rejected", ["logged as item_rejected", "(e.g. injection at step X1R)"], fill="red",
          center=True)
    s.arrow([(1170, 560), (1238, 560)], color=C["red_s"])

    # 3 revision
    s.text(60, 705, "③ REVISION", 21, "bold")
    s.diamond(850, 760, 380, 120, ["same key", "already stored?"])
    s.arrow([(850, 640), (850, 698)])
    s.box(1240, 715, 400, 90, "ADD", ["new key → new item"], fill="grey", center=True)
    s.arrow([(1040, 760), (1238, 760)], "no", lx=1120, ly=750)
    s.text(200, 800, "yes → compare source rank, version and value", 16, "bold", C["purple_s"])
    s.box(60, 920, 460, 120, "SUPERSEDE", ["old value kept as history"], fill="green", center=True)
    s.box(620, 920, 460, 120, "CONFIRM", ["→ stronger support"], fill="blue", center=True)
    s.box(1180, 920, 460, 120, "UNCONFIRMED", ["keep old value, flag the new one"], fill="yellow", center=True)
    s.arrow([(850, 820), (290, 918)], "newer version, rank ≥ old", lx=330, ly=868)
    s.arrow([(850, 820), (850, 918)], "same value", lx=862, ly=880)
    s.arrow([(850, 820), (1410, 918)], "lower rank, different value", lx=1200, ly=860)

    # storage: every outcome writes memory.json
    bus = C["yellow_s"]
    s.text(60, 1105, "SAVED STATE", 21, "bold", bus)
    s.add(f'<path d="M290,1040 L290,1075 M850,1040 L850,1075 M1410,1040 L1410,1075 M1640,760 L1670,760 L1670,1075 '
          f'L290,1075" stroke="{bus}" stroke-width="2.4" stroke-dasharray="3 6" fill="none"/>')
    s.arrow([(330, 1075), (330, 1123)], dash="dot", color=bus)
    s.text(345, 1100, "write", 15, color=bus)
    s.cylinder(140, 1125, 380, 130, "memory.json", "items: key · value · source · version · rank · status")
    s.cylinder(660, 1125, 380, 130, "snapshots/", "a copy after every step (inspectable)")
    s.cylinder(1180, 1125, 380, 130, "tombstones", "deleted keys, no text kept")
    s.arrow([(520, 1190), (658, 1190)], dash="dot", color=bus, label="copy", lx=560, ly=1180)

    # 4 deletion
    s.text(60, 1335, "④ DELETION", 21, "bold")
    s.box(60, 1355, 900, 110, "Delete request (\"remove Meera's phone number\")",
          ["remove the text from memory.json → write a tombstone;", "a later mention of the same key is rejected: it cannot return"],
          fill="red")
    s.arrow([(420, 1355), (420, 1257)], "remove text", C["red_s"], lx=432, ly=1310)
    s.arrow([(960, 1410), (1370, 1410), (1370, 1257)], "write tombstone", C["red_s"], lx=1010, ly=1400)

    # 5 access + retrieval
    s.text(60, 1530, "⑤ ACCESS + RETRIEVAL — for every question", 21, "bold")
    s.box(60, 1550, 1580, 250, "", fill="white", stroke=C["purple_s"])
    s.text(90, 1588, "check_read(actor): organisation → matter → visibility, then pack", 20, "bold", C["purple_s"])
    actors = [("Nisha · firm staff", "team items + matter-shared", "green"),
              ("Meera · client", "matter-shared items only", "yellow"),
              ("Farah · other organisation", "nothing from matter A", "red")]
    for i, (a, b, f) in enumerate(actors):
        s.box(90 + i * 510, 1610, 480, 90, a, [b], fill=f, center=True, title_size=18, size=16)
    s.lines(90, 1740, ["score permitted items by the question's words → pack into a 1000-token budget",
                       "keep qualifications: \"replaces earlier '…' from <source>\" (the reason a value changed)"], 18)
    s.arrow([(140, 1190), (36, 1190), (36, 1655), (88, 1655)], "read", color=bus, dash="dot", lx=44, ly=1300)
    s.box(650, 1840, 400, 76, "ANSWER (1 model call)", fill="grey", center=True, title_size=19)
    s.arrow([(850, 1800), (850, 1838)])

    # 6 restart
    s.text(60, 2010, "⑥ CONTINUATION AFTER RESTART", 21, "bold")
    s.box(60, 2030, 330, 110, "", fill="white", double=True, stroke=C["line"])
    s.lines(225, 2075, ["**step H1**", "process id 29740"], 18, anchor="middle")
    s.cylinder(560, 2035, 300, 100, "memory.json", "written before exit")
    s.box(1030, 2030, 330, 110, "", fill="white", double=True, stroke=C["line"])
    s.lines(1195, 2075, ["**step H2**", "process id 16996"], 18, anchor="middle")
    s.arrow([(390, 2085), (558, 2085)], "exit", lx=440, ly=2075)
    s.arrow([(860, 2085), (1028, 2085)], "load", lx=910, ly=2075)
    s.text(1380, 2092, "… every step is a new", 17, color=C["muted"])
    s.text(1380, 2114, "process (real restart)", 17, color=C["muted"])

    # 7 lessons
    s.text(60, 2200, "⑦ LESSONS — a separate store, never facts", 21, "bold")
    s.box(60, 2220, 1580, 100, "", fill="purple")
    s.lines(90, 2258, ["verifier feedback (5 recurring types) → general lessons, e.g. \"quote the source exactly\" (no digits, dates, names, ids)",
                       "→ tested on unfamiliar matter B, with vs without lessons: 5/6 both, +44% input tokens — no gain;",
                       "both briefs carried a matter-A idea ('no-dues certificate') into matter B (pollution risk)."], 17)

    # results
    end = s.table(60, 2350, ["21 questions · 1000-token budget", "Recent history", "Rolling summary", "Vector notes",
                             "Versioned (proposed)"],
                  [["Correct answers (score v2)", "15", "9", "17", "20"]], [420, 280, 280, 280, 320], size=18, bold_col=4)
    s.text(60, end + 34, "Failure seen: the rolling summary absorbed the injected \"dispute is settled\" and kept the deleted phone "
                         "number; versioned memory kept the injection out and was the only one that really forgot the number.", 17)
    s.save("D3_memory_lifecycle")


if __name__ == "__main__":
    d1()
    d2()
    d3()
    print("wrote", ", ".join(p.name for p in sorted(OUT.glob("D*.svg"))))
