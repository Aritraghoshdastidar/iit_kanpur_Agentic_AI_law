"""Planner-executor orchestrators.

PlanExecute (static): one planning call, parallel DAG execution, one finishing call.
Adaptive (proposed):   + deterministic reconnaissance before planning, replanning on
                       failures / new input / invalid plans, a read-only call cache that
                       prevents repeated work, and checked verification before finishing.
Adaptive+coverage:    + a coverage ledger (commitments, deadlines, decisions, open items) extracted
                       from the records read, given to the finisher and checked in the answer.
Both are the same class; OrchestratorConfig switches the mechanisms so that each
comparison changes a named component only.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from ..llm import BudgetExceeded, LLMClient
from ..prompts import load, override
from .engine import Executor, Plan, Step, compact, first_list, render, validate


@dataclass
class OrchestratorConfig:
    name: str
    recon: bool = False
    replan: bool = False
    verify: bool = False
    dedupe: bool = False
    parallel: bool = True
    max_replans: int = 2
    max_repairs: int = 1
    step_output_chars: int = 3000
    context_chars: int = 24000
    agent_step_calls: int = 4
    finish_calls: int = 3
    prompt_condition: str = "static.v1"
    coverage: bool = False
    lessons: str = ""          # Task 2 experiential lessons appended to planner and finisher prompts
    keep_best: bool = False    # snap/drop bad quotes, re-check every repair, keep the best candidate
    challenge: bool = False    # Task 3: independent challenger may reopen the investigation
    challenge_calls: int = 4


PLAN_EXECUTE = OrchestratorConfig("plan_execute")
ADAPTIVE = OrchestratorConfig("adaptive", recon=True, replan=True, verify=True, dedupe=True)
ADAPTIVE_COVERAGE = OrchestratorConfig("adaptive_coverage", recon=True, replan=True, verify=True, dedupe=True,
                                       coverage=True, max_repairs=2)
ADAPTIVE_CHALLENGE = OrchestratorConfig("adaptive_challenge", recon=True, replan=True, verify=True, dedupe=True,
                                        keep_best=True, challenge=True, max_repairs=1)

_MONTHS = "january february march april may june july august september october november december".split()


def _norm_text(t: str) -> str:
    t = t.lower().replace("\u2019", "'").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", t)


def _anchor_patterns(anchor: str) -> list[str]:
    """An anchor matches as written, and a day-month date also in month-day or ISO form."""
    a = _norm_text(anchor).strip(" .,'\"")
    pats = [re.escape(a)]
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)? ([a-z]+)(?: (\d{4}))?", a)
    if m and m.group(2) in _MONTHS:
        d, mon = int(m.group(1)), m.group(2)
        pats += [rf"\b0?{d}(st|nd|rd|th)? {mon}\b", rf"\b{mon} 0?{d}\b",
                 rf"\d{{4}}-{_MONTHS.index(mon) + 1:02d}-{d:02d}"]
    return pats


def coverage_problems(payload: dict, items: list[dict]) -> list[str]:
    """Each ledger item must be mentioned: every anchor (or the item's own regex) found in the answer."""
    text = _norm_text(json.dumps(payload, ensure_ascii=False))
    out = []
    for it in items:
        if it.get("pattern"):
            ok = re.search(it["pattern"], text, re.I | re.S) is not None
        else:
            ok = all(any(re.search(p, text) for p in _anchor_patterns(a)) for a in it.get("anchors") or [])
        if not ok:
            due = f" (due {it['due']})" if it.get("due") else ""
            out.append(f"coverage: {it.get('kind', 'item')} from {it.get('source', '?')} is missing - "
                       f"{it.get('who', '')}: {it.get('what', '')}{due}; status {it.get('status', '')}. "
                       f"Mention it with {it.get('anchors') or it.get('must_state')} in content or next_steps.")
    return out


def parse_json(text: str | None) -> dict:
    if not text:
        return {}
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                return {}
    return {}


def pack_recon(recon: dict, budget: int) -> str:
    """Fair-share packing: every retrieved item keeps a share of the budget, and newly arrived
    documents come first, so truncation cannot silently drop whole sources."""
    notes = recon.get("notifications") or []
    new = {str(n.get("document_id") or n.get("id")) for n in notes}
    read = recon.get("read") or []
    items = list(read.values()) if isinstance(read, dict) else list(read)
    key = lambda d: str(d.get("document_id") or d.get("id")) if isinstance(d, dict) else ""
    items.sort(key=lambda d: key(d) not in new)
    others = [(k, v) for k, v in recon.items() if k not in ("read", "notifications")]
    n = len(items) + len(others) + (1 if notes else 0)
    share = max(400, budget // max(1, n))
    parts = [f"[notifications] {compact(notes, share)}"] if notes else []
    parts += [f"[read {key(d)}{' NEW' if key(d) in new else ''}] {compact(d, share)}" for d in items]
    parts += [f"[{k}] {compact(v, share)}" for k, v in others]
    return "\n".join(parts)


def _assistant(resp) -> dict:
    msg = {"role": "assistant", "content": resp.content or ""}
    if resp.tool_calls:
        msg["tool_calls"] = []
        for c in resp.tool_calls:
            tc = {"id": c["id"], "type": "function",
                  "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
            if c.get("extra_content"):
                tc["extra_content"] = c["extra_content"]
            msg["tool_calls"].append(tc)
    return msg


class PlannedOrchestrator:
    def __init__(self, llm: LLMClient, cfg: OrchestratorConfig):
        self.llm, self.cfg = llm, cfg
        c = cfg.prompt_condition
        self.p_plan, self.sha_plan = load(f"planner.{c}")
        self.p_replan, _ = load(f"replanner.{c}")
        self.p_worker, _ = load(f"worker.{c}")
        self.p_finish, self.sha_finish = load(f"finisher.{c}")
        self.p_ledger, _ = load(f"ledger.{c}") if cfg.coverage else ("", None)
        self.p_challenge, _ = load(f"challenger.{c}") if cfg.challenge else ("", None)
        if cfg.lessons:
            self.p_plan += cfg.lessons
            self.p_finish += cfg.lessons
        self.ledger: list[dict] = []
        self._repairs = 0
        self.cache: dict[str, dict] = {}
        self.cache_hits = 0
        self.seen: dict = {"notifications": []}
        self.recon: dict = {}

    # ------------------------------------------------------------------ entry
    def run(self, ws) -> dict:
        tr = ws.tracer
        tr.emit("plan", "orchestrator", config=asdict(self.cfg), planner_prompt_sha=self.sha_plan,
                finisher_prompt_sha=self.sha_finish, finisher_prompt=override(f"finisher.{self.cfg.prompt_condition}"))
        recon = {}
        if self.cfg.recon:
            recon = ws.recon(call=lambda n, a: self._call(ws, n, a))   # recon results seed the cache
            self.recon = recon
            self._collect_notifications(recon)
            tr.emit("plan", "recon", status="ok", summary=compact(recon, 600))
        tool_names = {t["function"]["name"] for t in ws.tools()}
        outputs: dict = {}
        plan = self._plan(ws, recon, tool_names)
        replans = 0
        executor = Executor(lambda s, o: self._run_step(ws, s, o), tr, parallel=self.cfg.parallel)
        while True:
            try:
                reason = executor.execute(plan, outputs, after_wave=self._monitor if self.cfg.replan else None,
                                          stop_before_finish=True)
            except BudgetExceeded:
                reason = "budget"
            tr.emit("plan", "execution_paused", status=reason, plan_revision=plan.revision)
            if (reason in ("new_input", "step_failed") or reason.startswith("action_blocked")) and replans < self.cfg.max_replans \
                    and self._calls_left() >= 3:     # keep calls for finishing and one repair
                replans += 1
                plan = self._replan(ws, plan, outputs, recon, tool_names, reason)
                continue
            break
        if self.cfg.coverage and hasattr(ws, "coverage_sources"):
            self.ledger = self._build_ledger(ws)
        payload = self._finish(ws, plan, outputs, recon)
        repairs = 0
        if self.cfg.coverage or self.cfg.keep_best:
            payload = self._verify_keep_best(ws, plan, outputs, recon, payload)
            repairs = self._repairs
        if self.cfg.challenge and payload is not None:
            payload = self._challenge(ws, plan, outputs, recon, payload)
        while not (self.cfg.coverage or self.cfg.keep_best) and self.cfg.verify and payload is not None and repairs < self.cfg.max_repairs:
            problems = ws.verify(payload, self.seen)
            tr.emit("plan", "verification", status="pass" if not problems else "fail", problems=problems)
            if not problems or self._calls_left() < 1:
                break
            repairs += 1
            payload = self._finish(ws, plan, outputs, recon, problems=problems, previous=payload)
        if payload is None:
            tr.emit("plan", "no_final_answer", status="failed")
            return {}
        result = ws.finish(payload)
        tr.emit("plan", "finished", replans=replans, repairs=repairs, cache_hits=self.cache_hits)
        return result

    def _challenge(self, ws, plan: Plan, outputs: dict, recon: dict, payload: dict) -> dict:
        """An independent reviewer with a fresh context and read-only tools tests the accepted claims.
        Reopen rule: only a challenge backed by NEW verified evidence (an exact quote that passes the citation
        check) that contradicts or qualifies an accepted claim reopens the investigation; a challenge without
        verified evidence is recorded as wording-only and changes nothing."""
        tr = ws.tracer
        if self._calls_left() < 3:
            tr.emit("plan", "challenge_skipped", status="budget", calls_left=self._calls_left())
            return payload
        brief = {k: payload.get(k) for k in ("conclusion", "findings", "claim_assessments", "competing_interpretations")}
        tools = [t for t in ws.tools() if t["function"]["name"] in ws.read_only_tools]
        msgs = [{"role": "system", "content": self.p_challenge},
                {"role": "user", "content": f"{ws.request()}\n\nRules: {ws.domain_rules()}\n\nInvestigation to "
                                            f"challenge:\n{compact(brief, 9000)}"}]
        raw: list = []
        for i in range(self.cfg.challenge_calls):
            last = i == self.cfg.challenge_calls - 1 or self._calls_left() <= 2
            try:
                resp = self.llm.chat(msgs, tools=None if last else tools, json_mode=last, purpose="challenge",
                                     max_tokens=2000)
            except BudgetExceeded:
                break
            msgs.append(_assistant(resp))
            if not resp.tool_calls:
                raw = parse_json(resp.content).get("challenges") or []
                break
            for c in resp.tool_calls:
                out = self._call(ws, c["name"], c["arguments"]) if c["name"] in ws.read_only_tools else \
                    {"error": "read-only tools only"}
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": compact(out, 4000)})
        reopen = []
        for ch in raw:
            if not isinstance(ch, dict):
                continue
            ev = ch.get("evidence") if isinstance(ch.get("evidence"), dict) else None
            problem = ws.check_citation({"source": ev.get("source", "court"), **ev}) if ev else "no evidence quote"
            decision = "reopen" if not problem and ch.get("kind") in (
                "contradiction", "unsupported", "missing_qualification", "misread_context") else "wording_only"
            tr.emit("plan", "challenge_raised", status=decision, challenge_kind=ch.get("kind"), target=ch.get("target"),
                    explanation=str(ch.get("explanation"))[:400], evidence_problem=problem,
                    evidence_doc=(ev or {}).get("document_id"))
            if decision == "reopen":
                reopen.append(f"Independent challenge ({ch.get('kind')}) to {ch.get('target')}: {ch.get('explanation')}"
                              f" Evidence: {ev.get('document_id')} \"{str(ev.get('quote'))[:300]}\". Re-investigate "
                              f"this point, then revise the decision, findings and interpretations if the evidence "
                              f"requires it.")
        if not reopen:
            tr.emit("plan", "challenge_done", status="no_reopen", challenges=len(raw))
            return payload
        tr.emit("plan", "investigation_reopened", status="reopened", reasons=len(reopen))
        if self._calls_left() < 1:
            return payload
        cand = self._finish(ws, plan, outputs, recon, problems=reopen, previous=payload)
        if cand is None or cand is payload:
            return payload
        cand, problems = self._check(ws, cand)
        _, before = self._check(ws, payload)
        tr.emit("plan", "verification", status="pass" if not problems else "fail", problems=problems,
                candidate="after_challenge")
        return cand if len(problems) <= len(before) else payload

    def _check(self, ws, payload: dict) -> tuple[dict, list[str]]:
        """Deterministic part first (snap/drop unverifiable quotes), then all checks incl. coverage."""
        if hasattr(ws, "repair_citations"):
            payload = ws.repair_citations(payload)
        return payload, ws.verify(payload, self.seen) + coverage_problems(payload, self.ledger)

    def _verify_keep_best(self, ws, plan: Plan, outputs: dict, recon: dict, payload: dict | None) -> dict | None:
        """Every candidate (first answer and each model repair) is re-checked; the one with the fewest
        problems is kept, so a repair that fixes one point but breaks another cannot win."""
        self._repairs = 0
        if payload is None:
            return None
        payload, problems = self._check(ws, payload)
        best, best_problems = payload, problems
        ws.tracer.emit("plan", "verification", status="pass" if not problems else "fail", problems=problems,
                       candidate=0)
        while best_problems and self._repairs < self.cfg.max_repairs and self._calls_left() >= 1:
            self._repairs += 1
            cand = self._finish(ws, plan, outputs, recon, problems=best_problems, previous=best)
            if cand is None or cand is best:
                break
            cand, problems = self._check(ws, cand)
            ws.tracer.emit("plan", "verification", status="pass" if not problems else "fail", problems=problems,
                           candidate=self._repairs)
            if len(problems) < len(best_problems):
                best, best_problems = cand, problems
        if best_problems and self.cfg.coverage:
            best, best_problems = self._complete_coverage(ws, best, best_problems)
        ws.tracer.emit("plan", "candidate_kept", status="pass" if not best_problems else "fail",
                       remaining=best_problems)
        return best

    def _complete_coverage(self, ws, payload: dict, problems: list[str]) -> tuple[dict, list[str]]:
        """Deterministic last step once model repairs are spent: ledger items still missing are rendered from the
        ledger itself (grounded in records read, with their source) into next_steps / missing_evidence. Only
        coverage gaps are completed this way; any other failed check stays a failure."""
        missing = [it for it in self.ledger if coverage_problems(payload, [it])]
        if not missing:
            return payload, problems
        out = {**payload, "next_steps": list(payload.get("next_steps") or []),
               "missing_evidence": list(payload.get("missing_evidence") or [])}
        added = []
        for it in missing:
            what = it.get("what", "")
            if it.get("anchors"):
                what += " (" + ", ".join(a for a in it["anchors"] if a.lower() not in what.lower()) + ")"
            line = (f"{it.get('who', '')}: {what}" + (f" - due {it['due']}" if it.get("due") and
                    str(it["due"]).lower() not in what.lower() else "") +
                    f"; status {it.get('status', 'open')} [source: {it.get('source', '?')}]")
            if it.get("kind") == "version_change":
                line = f"Correction between versions - {line}"
            elif it.get("kind") == "open_item" and it.get("pattern"):
                line = f"{it.get('must_state', line)}: {line}"
            key = "missing_evidence" if it.get("kind") in ("open_item", "missing") else "next_steps"
            out[key].append(line.strip(": ").replace(" ()", ""))
            added.append(line)
        out, after = self._check(ws, out)
        ws.tracer.emit("plan", "coverage_completed", status="pass" if not after else "fail", added=added,
                       remaining=after)
        return (out, after) if len(after) < len(problems) else (payload, problems)

    def _build_ledger(self, ws) -> list[dict]:
        """One model call over the client records read so far + deterministic workspace items."""
        fixed = list(ws.coverage_fixed_items()) if hasattr(ws, "coverage_fixed_items") else []
        sources = ws.coverage_sources()
        items: list[dict] = []
        if sources and self._calls_left() >= 3:
            user = (f"{ws.request()}\n\nRecords read:\n"
                    + compact(sources, self.cfg.context_chars))
            try:
                resp = self.llm.chat([{"role": "system", "content": self.p_ledger},
                                      {"role": "user", "content": user}],
                                     json_mode=True, purpose="ledger", max_tokens=2048)
                raw = parse_json(resp.content).get("items") or []
            except BudgetExceeded:
                raw = []
            for it in raw[:15]:
                if not isinstance(it, dict) or "request" in str(it.get("source", "")).lower():
                    continue        # the request itself is not a record to cover
                anchors = [a for a in (it.get("anchors") or []) if isinstance(a, str)
                           and 0 < len(a.split()) <= 4][:2]
                if anchors:
                    items.append({k: it.get(k) for k in ("kind", "who", "what", "due", "status", "source")}
                                 | {"anchors": anchors})
        items = fixed + items
        ws.tracer.emit("plan", "coverage_ledger", items=items, fixed=len(fixed))
        return items

    def _calls_left(self) -> int:
        return (self.llm.max_calls - self.llm.usage.model_calls) if self.llm.max_calls else 99

    # --------------------------------------------------------------- planning
    def _plan(self, ws, recon: dict, tool_names: set[str]) -> Plan:
        user = (f"{ws.request()}\n\nRules: {ws.domain_rules()}\n\nCapabilities:\n"
                f"{json.dumps(ws.capability_cards(), ensure_ascii=False)}")
        if recon:
            user += f"\n\nCurrent workspace (already retrieved, no need to fetch again):\n" \
                    f"{pack_recon(recon, self.cfg.context_chars // 2)}"
        if self._calls_left() <= 3:
            user += "\n\nModel-call budget is very small: prefer tool steps and a single finish step; no llm/agent steps."
        resp = self.llm.chat([{"role": "system", "content": self.p_plan}, {"role": "user", "content": user}],
                             json_mode=True, purpose="plan", max_tokens=2048)
        plan = Plan.from_json(parse_json(resp.content), revision=0)
        return self._check_plan(ws, plan, tool_names, set(), recon)

    def _check_plan(self, ws, plan: Plan, tool_names: set[str], done: set[str], recon: dict) -> Plan:
        schemas = {t['function']['name']: t for t in ws.tools()}
        errors = validate(plan, tool_names, done, schemas)
        ws.tracer.emit("plan", "plan_created", status="valid" if not errors else "invalid",
                       revision=plan.revision, understanding=plan.understanding,
                       resource_choices=plan.resource_choices, decisions=plan.decisions,
                       steps=[{k: v for k, v in s.to_dict().items() if k in
                               ("id", "kind", "tool", "args", "over", "depends_on", "purpose", "tools")}
                              for s in plan.steps], planning_errors=errors)
        if errors and self.cfg.replan and self._calls_left() >= 3:
            fixed = self._replan_raw(ws, plan, {}, recon, f"the plan is invalid: {errors}", [])
            fixed.revision = plan.revision + 1
            errors2 = validate(fixed, tool_names, done, schemas)
            ws.tracer.emit("plan", "plan_repaired", status="valid" if not errors2 else "invalid",
                           planning_errors=errors2, steps=[s.id for s in fixed.steps])
            plan = fixed
        # Drop steps that still cannot run, so one bad step does not block the rest.
        bad = {s.id for s in plan.steps if s.kind in ("tool", "foreach") and s.tool not in tool_names}
        plan.steps = [s for s in plan.steps if s.id not in bad]
        if not any(s.kind == "finish" for s in plan.steps):
            plan.steps.append(Step(id="finish_auto", kind="finish",
                                   depends_on=[s.id for s in plan.steps], purpose="added: plan had no finish"))
        return plan

    def _replan(self, ws, plan: Plan, outputs: dict, recon: dict, tool_names: set[str], reason: str) -> Plan:
        done = [s for s in plan.steps if s.status in ("ok", "error", "skipped")]
        cancelled = [s.id for s in plan.steps if s.status == "pending"]
        new = self._replan_raw(ws, plan, outputs, recon, reason, done)
        new.revision = plan.revision + 1
        ws.tracer.emit("plan", "replanned", reason=reason, cancelled=cancelled, revision=new.revision,
                       notifications=self.seen["notifications"])
        merged = Plan(steps=done + [s for s in new.steps if s.id not in {d.id for d in done}],
                      understanding=new.understanding or plan.understanding,
                      resource_choices=new.resource_choices, decisions=new.decisions or plan.decisions,
                      revision=new.revision)
        return self._check_plan(ws, merged, tool_names, {d.id for d in done}, recon)

    def _replan_raw(self, ws, plan: Plan, outputs: dict, recon: dict, reason: str, done: list[Step]) -> Plan:
        summary = [{"id": s.id, "kind": s.kind, "tool": s.tool, "args": s.args, "status": s.status,
                    "error": s.error, "result": compact(s.output, 500)} for s in done]
        user = (f"{ws.request()}\n\nRules: {ws.domain_rules()}\n\nCapabilities:\n"
                f"{json.dumps(ws.capability_cards(), ensure_ascii=False)}\n\n"
                f"Reason for revision: {reason}\nNotifications received: {json.dumps(self.seen['notifications'])}\n"
                f"Completed steps: {json.dumps(summary, ensure_ascii=False)}")
        if recon:
            user += f"\n\nWorkspace at start:\n{pack_recon(recon, self.cfg.context_chars // 3)}"
        if not done:
            user += f"\n\nInvalid plan to fix: {json.dumps([s.to_dict() for s in plan.steps])[:4000]}"
        resp = self.llm.chat([{"role": "system", "content": self.p_replan}, {"role": "user", "content": user}],
                             json_mode=True, purpose="replan", max_tokens=2048)
        return Plan.from_json(parse_json(resp.content))

    def _monitor(self, wave: list[Step]) -> str | None:
        new_docs = False
        for s in wave:
            new_docs |= self._collect_notifications(s.output)
        if new_docs:
            return "new_input"
        if any(s.status == "error" for s in wave):
            return "step_failed"
        for s in wave:   # an action the sandbox refused is new information about dependencies
            out = s.output if isinstance(s.output, dict) else {}
            key = f"{s.tool}:{out.get('action_id')}"
            informative = [pr for pr in out.get("problems") or [] if "no approval record" not in pr]
            if out.get("status") in ("needs_approval", "not_executed") and informative \
                    and key not in self.seen.setdefault("blocked", []):
                self.seen["blocked"].append(key)
                return f"action_blocked: {out.get('problems')}"
        return None

    def _collect_notifications(self, obj) -> bool:
        found = False
        if isinstance(obj, dict):
            for n in obj.get("notifications", []) or []:
                if n not in self.seen["notifications"]:
                    self.seen["notifications"].append(n)
                    found = found or n.get("type") in ("document_added", "repeat_event")
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    found = self._collect_notifications(v) or found
        elif isinstance(obj, list):
            for v in obj:
                found = self._collect_notifications(v) or found
        return found

    # -------------------------------------------------------------- executing
    def _call(self, ws, tool: str, args: dict) -> dict:
        key = json.dumps([tool, args], sort_keys=True, default=str)
        if self.cfg.dedupe and tool in ws.read_only_tools and key in self.cache:
            self.cache_hits += 1
            ws.tracer.emit("tool", tool, status="cache_hit", input=args)
            return self.cache[key]
        if ws.tool_calls_used() >= ws.max_tool_calls:
            return {"error": "tool-call budget exhausted"}
        out = ws.call_tool(tool, args)
        if tool not in ws.read_only_tools or (isinstance(out, dict) and out.get("notifications")):
            self.cache.clear()          # state may have changed: earlier reads are no longer reliable
        elif "error" not in out:
            self.cache[key] = out
        return out

    def _run_step(self, ws, s: Step, outputs: dict):
        if s.kind == "tool":
            return self._call(ws, s.tool, render(s.args, outputs))
        if s.kind == "foreach":
            items = first_list(outputs.get(s.over))
            seen_keys, results = set(), []
            for it in items:
                if not isinstance(it, dict):
                    continue
                k = it.get(s.distinct) if s.distinct else json.dumps(it, sort_keys=True)[:200]
                if k in seen_keys:
                    continue
                seen_keys.add(k)
                results.append({"item": {kk: it.get(kk) for kk in list(it)[:4]},
                                "output": self._call(ws, s.tool, render(s.args, outputs, it))})
                if len(results) >= max(1, int(s.limit or 5)):
                    break
            return {"results": results}
        if s.kind == "llm":
            return {"text": self._llm_step(ws, s, outputs)}
        if s.kind == "agent":
            return {"text": self._agent_step(ws, s, outputs)}
        raise ValueError(f"step kind {s.kind} is not executable here")

    def _inputs(self, s: Step, outputs: dict, limit: int | None = None) -> str:
        parts, per = [], limit or self.cfg.step_output_chars
        if self.recon:
            parts.append(f"[workspace]\n{pack_recon(self.recon, self.cfg.context_chars // 2)}")
        for d in s.depends_on:
            if d in outputs:
                parts.append(f"[{d}] {compact(outputs[d], per)}")
        return "\n".join(parts)[: self.cfg.context_chars]

    def _llm_step(self, ws, s: Step, outputs: dict) -> str:
        user = f"Request context: {ws.request()}\n\nYour step: {s.instruction or s.purpose}\n\nInputs:\n" \
               f"{self._inputs(s, outputs)}"
        resp = self.llm.chat([{"role": "system", "content": self.p_worker}, {"role": "user", "content": user}],
                             purpose=f"step:{s.id}", max_tokens=1500)
        return resp.content or ""

    def _agent_step(self, ws, s: Step, outputs: dict) -> str:
        tools = [t for t in ws.tools() if t["function"]["name"] in set(s.tools)]
        msgs = [{"role": "system", "content": self.p_worker + " Use the tools when needed, then answer in text."},
                {"role": "user", "content": f"Request context: {ws.request()}\n\nYour sub-task: "
                                            f"{s.instruction or s.purpose}\n\nInputs:\n{self._inputs(s, outputs)}"}]
        for i in range(self.cfg.agent_step_calls):
            last = i == self.cfg.agent_step_calls - 1
            resp = self.llm.chat(msgs, tools=None if last else tools, purpose=f"agent:{s.id}", max_tokens=1500)
            msgs.append(_assistant(resp))
            if not resp.tool_calls:
                return resp.content or ""
            for c in resp.tool_calls:
                out = self._call(ws, c["name"], c["arguments"]) if c["name"] in set(s.tools) else \
                    {"error": f"tool {c['name']} not allowed in this step"}
                self._collect_notifications(out)
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": compact(out, 4000)})
        return ""

    # -------------------------------------------------------------- finishing
    def _finish(self, ws, plan: Plan, outputs: dict, recon: dict, problems: list[str] | None = None,
                previous: dict | None = None) -> dict | None:
        fin = next((s for s in plan.steps if s.kind == "finish"), None)
        results = [{"id": s.id, "kind": s.kind, "tool": s.tool, "args": s.args, "status": s.status,
                    "result": compact(s.output, self.cfg.step_output_chars)}
                   for s in plan.steps if s.kind != "finish" and s.status != "pending"]
        user = (f"{ws.request()}\n\nRules: {ws.domain_rules()}\n\n"
                f"Finish instruction: {(fin.instruction if fin else '') or 'answer the request completely'}\n"
                f"Plan decisions: {json.dumps(plan.decisions, ensure_ascii=False)}\n"
                f"Notifications received: {json.dumps(self.seen['notifications'])}\n\n"
                f"Results of executed steps:\n{compact(results, self.cfg.context_chars)}")
        if recon:
            user += f"\n\nWorkspace retrieved at start:\n{pack_recon(recon, self.cfg.context_chars // 2)}"
        if self.ledger:
            user += ("\n\nCoverage checklist (extracted from the records; the answer is checked against it). "
                     "Mention EVERY item with its anchor terms, date and status - commitments and deadlines in "
                     "next_steps, decisions/holds and unknowns in content or open_questions:\n"
                     + json.dumps(self.ledger, ensure_ascii=False))
        if problems and previous and hasattr(ws, "check_citation"):
            good = [c for c in previous.get("citations") or [] if not ws.check_citation(c)]
            if good:
                user += ("\n\nThese citations of your previous answer PASSED verification; keep them exactly "
                         f"(same document_id, version and quote): {json.dumps(good, ensure_ascii=False)}")
        if problems:
            user += (f"\n\nYour previous answer {compact(previous, 2000)} failed these checks: {problems}. "
                     f"Fix them (read what is missing) and answer again.")
        finish_tool = ws.finish_tool()
        fname = finish_tool["function"]["name"]
        tools = [t for t in ws.tools() if t["function"]["name"] in ws.read_only_tools] + [finish_tool]
        msgs = [{"role": "system", "content": self.p_finish}, {"role": "user", "content": user}]
        for i in range(self.cfg.finish_calls):
            force = i == self.cfg.finish_calls - 1 or self._calls_left() <= 1
            try:
                resp = self.llm.chat(msgs, tools=tools, purpose="finish", max_tokens=3000,
                                     tool_choice={"type": "function", "function": {"name": fname}} if force
                                     else "auto")
            except BudgetExceeded:
                return previous
            msgs.append(_assistant(resp))
            final = next((c for c in resp.tool_calls if c["name"] == fname), None)
            if final:
                return final["arguments"]
            if not resp.tool_calls:
                msgs.append({"role": "user", "content": f"Call {fname} now."})
                continue
            for c in resp.tool_calls:
                out = self._call(ws, c["name"], c["arguments"]) if c["name"] in ws.read_only_tools else \
                    {"error": "only read-only tools are available while finishing"}
                self._collect_notifications(out)
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": compact(out, 4000)})
        return previous
