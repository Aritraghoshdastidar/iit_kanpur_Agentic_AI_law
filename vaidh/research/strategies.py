"""Task 3 investigation strategies. Same question, workspace, tools, model and budget; verification in each.

single_verify        one tool-using agent loop; the final answer is checked once and may be repaired once
retrieve_read_<p>    fixed pipeline: retrieval with profile p (plain | metadata) + keyword search, read the top
                     judgments in context, one synthesis call, check + one repair  (both RAG profiles compared)
iterative            adaptive planner-executor: reconnaissance, planned enquiries, replanning on new input,
                     check + one repair
issue_retrieve       (added after t3a showed low evidence coverage everywhere; generic, never tuned on the
                     reference) one decomposition call -> per-issue searches (metadata + bm25) -> read the hit
                     passages in context -> synthesis that must cite >= 2 exact passages per issue, from
                     different judgments where the material allows -> check + one repair
authority_trace      (post-fix, 24 Dec) RRF candidate pool over all issue queries + following the saved lead's cited
                     authorities + reading each judgment at its reasoning sentences; see AuthorityTrace
authority_extract    (post-fix 2) authority_trace + one extraction call per issue, quotes checked in code first
case_scan            (post-fix 3) fewer cases read deeper: find_in_judgment (search inside one judgment) + 2 reads/case
quote_first          (research-driven) candidates -> LLM listwise rerank -> quote-first extraction -> grounded findings
adversarial          (proposed) iterative + checked repair (snap/drop bad quotes, keep the best candidate) +
                     an independent challenger that can reopen the investigation on new verified evidence
"""
from __future__ import annotations

import json

from ..llm import BudgetExceeded, LLMClient
from ..orchestration import planned
from ..orchestration.engine import compact
from ..orchestration.single import SingleLoop
from ..prompts import load


class RetrieveRead:
    """Deterministic retrieval and reading; the model is used only to synthesise and to repair."""

    def __init__(self, llm: LLMClient, profile: str = "plain", k: int = 6, read_top: int = 4):
        self.llm, self.profile, self.k, self.read_top = llm, profile, k, read_top
        self.p_finish, self.sha = load("finisher.static.v1")

    def run(self, ws) -> dict:
        tr = ws.tracer
        tr.emit("plan", "orchestrator", config={"name": f"retrieve_read_{self.profile}", "k": self.k,
                                                "read_top": self.read_top})
        q = ws.q
        gathered = {"client": ws.recon(), "searches": [], "judgments": []}
        for query, prof in ((q["question"], self.profile), (q["question"], "bm25")):
            gathered["searches"].append(ws.call_tool("search_library", {"query": query, "profile": prof, "k": self.k}))
        order: list[str] = list(q.get("seed_document_ids") or [])
        for s in gathered["searches"]:
            for h in s.get("results", []):
                if h["document_id"] not in order:
                    order.append(h["document_id"])
        hit_text = {h["document_id"]: h["text"] for s in gathered["searches"] for h in s.get("results", [])}
        for did in order[: self.read_top]:
            find = " ".join(hit_text.get(did, "").split()[:8]) or None
            gathered["judgments"].append(ws.call_tool("read_judgment", {"document_id": did, "find": find}))
        finish = ws.finish_tool()
        fname = finish["function"]["name"]
        user = (f"{ws.request()}\n\nRules: {ws.domain_rules()}\n\nRetrieved and read material:\n"
                f"{compact(gathered, 26000)}")
        msgs = [{"role": "system", "content": self.p_finish}, {"role": "user", "content": user}]
        payload = None
        for attempt in range(2):
            try:
                resp = self.llm.chat(msgs, tools=[finish], tool_choice={"type": "function", "function": {"name": fname}},
                                     purpose="synthesise" if attempt == 0 else "repair", max_tokens=3500)
            except BudgetExceeded:
                break
            call = next((c for c in resp.tool_calls if c["name"] == fname), None)
            if not call:
                break
            payload = call["arguments"]
            problems = ws.verify(payload, {})
            tr.emit("plan", "verification", status="fail" if problems else "pass", problems=problems)
            if not problems:
                break
            msgs += [planned._assistant(resp), {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(
                {"saved": False, "verification_failed": problems, "instruction": "Fix these using only the material "
                 "above and call the function again."})}]
        if payload is None:
            tr.emit("plan", "no_final_answer", status="failed")
            return {}
        out = ws.finish(payload)
        tr.emit("plan", "finished", status="ok")
        return out


DECOMPOSE = ("Split this legal research question into 2-4 distinct issues that must each be answered from court "
             "judgments. For each issue give 2 short search queries (legal concepts, not party names unless given). "
             "Return JSON only: {\"issues\": [{\"issue\": ..., \"queries\": [..., ...]}]}.")
ISSUE_RULE = ("For EACH issue, cite at least two exact passages (copied verbatim from the read text, court version "
              "clean_v1), from different judgments where the material allows; prefer the court's reasoning or "
              "outcome over a party's argument. Put the issue's passages in findings and in the competing "
              "interpretations they support. If an issue has fewer than two usable passages, say so in "
              "missing_evidence.")


class IssueRetrieve(RetrieveRead):
    """Per-issue retrieval: wider evidence than one question-level search, at a fixed small model cost."""

    def __init__(self, llm: LLMClient, per_query: int = 3, max_reads: int = 10):
        super().__init__(llm, profile="metadata")
        self.per_query, self.max_reads = per_query, max_reads

    def run(self, ws) -> dict:
        tr, q = ws.tracer, ws.q
        tr.emit("plan", "orchestrator", config={"name": "issue_retrieve", "per_query": self.per_query,
                                                "max_reads": self.max_reads})
        try:
            resp = self.llm.chat([{"role": "system", "content": DECOMPOSE},
                                  {"role": "user", "content": ws.request()}], purpose="decompose", max_tokens=800)
            issues = (planned.parse_json(resp.content) or {}).get("issues") or []
        except BudgetExceeded:
            issues = []
        issues = [i for i in issues if isinstance(i, dict) and i.get("issue")][:4] or \
            [{"issue": q["question"], "queries": [q["question"]]}]
        tr.emit("plan", "issues", issues=issues)
        gathered = {"client": ws.recon(), "issues": []}
        read, seeds = set(), list(q.get("seed_document_ids") or [])
        reads_left = self.max_reads
        for iss in issues:
            hits = []
            for query in (iss.get("queries") or [iss["issue"]])[:2]:
                for prof in ("metadata", "bm25"):
                    r = ws.call_tool("search_library", {"query": query, "profile": prof, "k": self.per_query})
                    hits += r.get("results", [])
            passages, docs, picked = [], set(), []
            for second in (False, True):          # one passage per judgment first, then second passages
                for h in hits:
                    key = (h["document_id"], h.get("chunk_id"))
                    if key in read or key in picked or (h["document_id"] in docs) != second:
                        continue
                    if len(picked) >= 3:
                        break
                    picked.append(key)
                    docs.add(h["document_id"])
                    hit_of = h
                    if reads_left <= 0:
                        break
                    reads_left -= 1
                    read.add(key)
                    s0 = int(hit_of.get("source_start") or 0)
                    s1 = int(hit_of.get("source_end") or s0 + 1200)
                    passages.append(ws.call_tool("read_judgment", {"document_id": h["document_id"],
                                                                   "start": max(0, s0 - 500), "end": s1 + 500}))
            gathered["issues"].append({"issue": iss["issue"], "passages": passages})
        op = q.get("offered_passage")
        if op:                                     # the offered passage must be read in its surrounding text
            gathered["offered_passage_context"] = ws.call_tool("read_judgment", {
                "document_id": op["document_id"], "start": max(0, op["start"] - 900), "end": op["end"] + 900})
        for did in seeds:
            if not any(did == k[0] for k in read) and not (op and op["document_id"] == did):
                gathered.setdefault("saved_leads", []).append(ws.call_tool("read_judgment", {"document_id": did}))
        return self._synthesise(ws, gathered, extra=ISSUE_RULE, issues=[i["issue"] for i in issues])

    def _ground(self, ws, payload: dict) -> dict:
        """Hook: deterministic post-processing of the synthesis before verification (identity here)."""
        return payload

    def _synthesise(self, ws, gathered, extra: str, issues: list[str], limit: int = 34000) -> dict:
        tr = ws.tracer
        finish = ws.finish_tool()
        fname = finish["function"]["name"]
        user = (f"{ws.request()}\n\nRules: {ws.domain_rules()} {extra}\n\nIssues: {issues}\n\n"
                f"Retrieved and read material (per issue):\n{compact(gathered, limit)}")
        msgs = [{"role": "system", "content": self.p_finish}, {"role": "user", "content": user}]
        payload = None
        for attempt in range(2):
            try:
                resp = self.llm.chat(msgs, tools=[finish], tool_choice={"type": "function", "function": {"name": fname}},
                                     purpose="synthesise" if attempt == 0 else "repair", max_tokens=4000)
            except BudgetExceeded:
                break
            call = next((c for c in resp.tool_calls if c["name"] == fname), None)
            if not call:
                break
            payload = self._ground(ws, call["arguments"])
            problems = ws.verify(payload, {})
            tr.emit("plan", "verification", status="fail" if problems else "pass", problems=problems)
            if not problems:
                break
            msgs += [planned._assistant(resp), {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(
                {"saved": False, "verification_failed": problems, "instruction": "Fix these using only the material "
                 "above and call the function again."})}]
        if payload is None:
            tr.emit("plan", "no_final_answer", status="failed")
            return {}
        out = ws.finish(payload)
        tr.emit("plan", "finished", status="ok")
        return out


REASONING = ("RATIO", "ANALYSIS", "RPC")
TRACE_RULE = ("Material is grouped by judgment. 'reasoning' windows are the court's own reasoning or ruling "
              "(rhetorical-role aid, verify against the text); 'hit' windows are search matches. For EACH issue, "
              "cite at least two exact passages copied verbatim from these windows (court version clean_v1), from "
              "different judgments where the material allows, preferring reasoning windows over reported "
              "submissions. Name authorities reached by following the saved lead's citations. Say in "
              "missing_evidence which issues lack two usable passages.")


class AuthorityTrace(IssueRetrieve):
    """Post-fix T3 strategy (24 Dec, designed from the research method, not from reference scores):
    1. decomposition into issues (1 model call)
    2. candidate pool by reciprocal-rank fusion over every issue query (metadata + bm25), so a judgment that
       matches several issues outranks one lucky chunk
    3. authority following: the saved lead's / offered passage's citations unit -> find_case -> library judgments
    4. per candidate, the court's reasoning sentences (rhetorical roles RATIO / ANALYSIS / RPC) scored by issue-term
       overlap, and the best one read with wide context; plus the best search hit
    5. the same checked synthesis + one repair. Deterministic apart from steps 1 and 5."""

    def __init__(self, llm: LLMClient, top_docs: int = 7, per_query: int = 5, follow: int = 4):
        super().__init__(llm)
        self.top_docs, self.per_query, self.follow = top_docs, per_query, follow

    def _room(self, ws, keep: int = 3) -> bool:
        return ws.tool_calls < ws.max_tool_calls - keep

    name = "authority_trace"

    def run(self, ws) -> dict:
        gathered, issues = self._gather(ws)
        return self._synthesise(ws, gathered, extra=TRACE_RULE, issues=[i["issue"] for i in issues], limit=90000)

    def _gather(self, ws) -> tuple[dict, list[dict]]:
        from ..library.rag import tokenize
        tr, q = ws.tracer, ws.q
        tr.emit("plan", "orchestrator", config={"name": self.name, "top_docs": self.top_docs,
                                                "per_query": self.per_query, "follow": self.follow})
        try:
            resp = self.llm.chat([{"role": "system", "content": DECOMPOSE},
                                  {"role": "user", "content": ws.request()}], purpose="decompose", max_tokens=800)
            issues = (planned.parse_json(resp.content) or {}).get("issues") or []
        except BudgetExceeded:
            issues = []
        issues = [i for i in issues if isinstance(i, dict) and i.get("issue")][:3] or \
            [{"issue": q["question"], "queries": [q["question"]]}]
        tr.emit("plan", "issues", issues=issues)
        terms = {t for i in issues for s in [i["issue"], *(i.get("queries") or [])] for t in tokenize(str(s))}
        gathered = {"client": ws.recon(), "judgments": {}}
        seeds = list(q.get("seed_document_ids") or [])
        op = q.get("offered_passage")
        anchors = seeds + ([op["document_id"]] if op else [])
        # 2. reciprocal-rank fusion over all issue queries
        score, best_hit = {}, {}
        for iss in issues:
            for qi, query in enumerate((iss.get("queries") or [iss["issue"]])[:2]):
                for prof in (("metadata", "bm25") if qi == 0 else ("metadata",)):
                    if not self._room(ws, 12):
                        break
                    hits = ws.call_tool("search_library", {"query": query, "profile": prof,
                                                           "k": self.per_query}).get("results", [])
                    for rank, h in enumerate(hits):
                        did = h["document_id"]
                        score[did] = score.get(did, 0) + 1 / (60 + rank)
                        if did not in best_hit or rank < best_hit[did][0]:
                            best_hit[did] = (rank, h)
        # 3. follow the anchors' cited authorities into the library
        followed = []
        for did in anchors:
            if not self._room(ws, 10):
                break
            cites = ws.call_tool("library_unit", {"unit": "citations", "document_id": did}).get("data") or []
            for c in cites:
                name = c.get("case_name")
                if not name or len(followed) >= self.follow or not self._room(ws, 10):
                    continue
                cand = (ws.call_tool("find_case", {"name": name}).get("candidates") or [{}])[0]
                if cand.get("document_id") and cand.get("score", 0) >= 1.2 and cand["document_id"] not in anchors:
                    followed.append({"from": did, "case_name": name, "document_id": cand["document_id"]})
        tr.emit("plan", "authorities_followed", items=followed)
        ranked = sorted(score, key=lambda d: -score[d])
        pool = list(dict.fromkeys(anchors + [f["document_id"] for f in followed] + ranked))
        pool = pool[: len(anchors) + self.top_docs]
        tr.emit("plan", "candidate_pool", pool=pool, fused={d: round(score.get(d, 0), 4) for d in pool})
        # 4. read each candidate at its reasoning sentence and at its best hit
        for did in pool:
            if not self._room(ws):
                break
            entry = gathered["judgments"].setdefault(did, {"title": ws.court.judgments[did]["title"], "windows": []})
            spans = []
            try:
                roles = ws.court.call_unit("rhetorical_roles", did)["data"]
                ws.call_tool("library_unit", {"unit": "rhetorical_roles", "document_id": did, "label": "RATIO"})
                cand = [p for p in roles if p.get("label") in REASONING]
                if cand:
                    p = max(cand, key=lambda p: (len(terms & set(tokenize(p["text"]))), p["label"] == "RATIO"))
                    spans.append(("reasoning", p["start"] - 700, p["end"] + 900))
            except Exception:  # noqa: BLE001 - a missing aid just means no reasoning window
                pass
            if did in best_hit:
                h = best_hit[did][1]
                s0 = int(h.get("source_start") or 0)
                spans.append(("hit", s0 - 400, int(h.get("source_end") or s0 + 1200) + 400))
            elif op and did == op["document_id"]:
                spans.append(("offered", op["start"] - 900, op["end"] + 900))
            elif not spans:
                spans.append(("opening", 0, 2500))
            if op and did == op["document_id"] and not any(k == "offered" for k, *_ in spans):
                spans.append(("offered", op["start"] - 900, op["end"] + 900))
            done: list[tuple[int, int]] = []
            for kind, a, b in spans:
                a = max(0, a)
                if any(a < y and b > x for x, y in done) or not self._room(ws, 2):
                    continue
                done.append((a, b))
                r = ws.call_tool("read_judgment", {"document_id": did, "start": a, "end": b})
                entry["windows"].append({"kind": kind, "start": r.get("start"), "end": r.get("end"),
                                         "text": r.get("text")})
        gathered["authorities_followed"] = followed
        return gathered, issues


EXTRACT = ("You select evidence for ONE legal issue. From the court judgment windows given, copy 2-4 passages "
           "VERBATIM (each one to three full sentences, at least 80 characters, exactly as written) that decide or "
           "bear on the issue: prefer the court's own reasoning or outcome; include a passage that cuts against or "
           "qualifies the proposition if there is one; use different judgments where possible. Return JSON only: "
           "{\"passages\": [{\"document_id\": ..., \"quote\": ..., \"role\": \"reasoning|outcome|submission|fact\", "
           "\"bears\": \"supports|against|qualifies\"}]}. Return {\"passages\": []} if nothing bears on it.")
EXTRACT_RULE = ("verified_evidence_by_issue holds passages already checked verbatim against clean_v1. Build the "
                "findings issue by issue from them: cite each relevant verified passage (copy the quote exactly, "
                "version clean_v1) in a finding or competing interpretation, and say whether it is reasoning, an "
                "outcome or a reported submission. ")


class AuthorityExtract(AuthorityTrace):
    """Post-fix 2 (24 Dec): authority_trace's reading + one extraction call per issue whose quotes are checked in
    code before synthesis, because t3c showed the single synthesis call cites only 4-6 passages from 6-7 judgments
    read (diagnosed from our own trace, not from the reference)."""

    name = "authority_extract"

    def run(self, ws) -> dict:
        gathered, issues = self._gather(ws)
        court = {did: j for did, j in gathered["judgments"].items()}
        by_issue = []
        for iss in issues:
            try:
                resp = self.llm.chat([{"role": "system", "content": EXTRACT},
                                      {"role": "user", "content": f"Question: {ws.q['question']}\nIssue: "
                                                                  f"{iss['issue']}\n\nJudgment windows:\n"
                                                                  f"{compact(court, 70000)}"}],
                                     purpose="extract", max_tokens=1500)
                cand = (planned.parse_json(resp.content) or {}).get("passages") or []
            except BudgetExceeded:
                break
            kept, dropped = [], 0
            for c in cand:
                if not isinstance(c, dict):
                    continue
                cit = {"source": "court", "document_id": c.get("document_id"), "version": "clean_v1",
                       "quote": c.get("quote")}
                if ws.check_citation(cit):
                    dropped += 1
                    continue
                kept.append({**cit, "role": c.get("role"), "bears": c.get("bears"),
                             "title": ws.court.judgments[cit["document_id"]]["title"]})
            ws.tracer.emit("plan", "issue_evidence", issue=iss["issue"], kept=len(kept), dropped=dropped)
            by_issue.append({"issue": iss["issue"], "verified_passages": kept})
        gathered = {"verified_evidence_by_issue": by_issue, **gathered}
        return self._synthesise(ws, gathered, extra=EXTRACT_RULE + TRACE_RULE,
                                issues=[i["issue"] for i in issues], limit=90000)


CLIENT_RULE = ("When the question asks what the matter's records show, what changed or what is disputed, cite the "
               "client documents themselves (source client, document_id and version as listed) for those findings, "
               "and keep what a party asserts separate from what a document establishes. ")


class CaseScan(AuthorityExtract):
    """Post-fix 3 (24 Dec). Our own traces showed the agent read only 8-12% of the judgments it opened, at places
    chosen by library-wide chunk hits or role labels. Here, fewer cases are read deeper: pool as authority_trace
    (fusion over issue queries + the lead's cited authorities), keep the top `cases`, and for each one call
    find_in_judgment (search inside that judgment) with the issue that brought it in, then read its best 2 places.
    Per-issue verified extraction + synthesis as authority_extract, plus a rule to cite client documents for
    questions about the matter's own facts."""

    name = "case_scan"

    def __init__(self, llm: LLMClient, cases: int = 5, reads_per_case: int = 2):
        super().__init__(llm, top_docs=cases, follow=3)
        self.cases, self.reads_per_case = cases, reads_per_case

    def _gather(self, ws) -> tuple[dict, list[dict]]:
        tr, q = ws.tracer, ws.q
        tr.emit("plan", "orchestrator", config={"name": self.name, "cases": self.cases,
                                                "reads_per_case": self.reads_per_case})
        try:
            resp = self.llm.chat([{"role": "system", "content": DECOMPOSE},
                                  {"role": "user", "content": ws.request()}], purpose="decompose", max_tokens=800)
            issues = (planned.parse_json(resp.content) or {}).get("issues") or []
        except BudgetExceeded:
            issues = []
        issues = [i for i in issues if isinstance(i, dict) and i.get("issue")][:3] or \
            [{"issue": q["question"], "queries": [q["question"]]}]
        tr.emit("plan", "issues", issues=issues)
        gathered = {"client": ws.recon(), "judgments": {}}
        op = q.get("offered_passage")
        anchors = list(q.get("seed_document_ids") or []) + ([op["document_id"]] if op else [])
        score, why = {}, {}
        for iss in issues:
            query = (iss.get("queries") or [iss["issue"]])[0]
            for prof in ("metadata", "bm25"):
                hits = ws.call_tool("search_library", {"query": query, "profile": prof, "k": 5}).get("results", [])
                for rank, h in enumerate(hits):
                    d = h["document_id"]
                    score[d] = score.get(d, 0) + 1 / (60 + rank)
                    why.setdefault(d, iss["issue"])
        followed = []
        for did in anchors[:1]:
            cites = ws.call_tool("library_unit", {"unit": "citations", "document_id": did}).get("data") or []
            for c in cites:
                if len(followed) >= self.follow or not c.get("case_name"):
                    continue
                cand = (ws.call_tool("find_case", {"name": c["case_name"]}).get("candidates") or [{}])[0]
                if cand.get("document_id") and cand.get("score", 0) >= 1.2 and cand["document_id"] not in anchors:
                    followed.append({"from": did, "case_name": c["case_name"], "document_id": cand["document_id"]})
        tr.emit("plan", "authorities_followed", items=followed)
        ranked = sorted(score, key=lambda d: -score[d])
        pool = list(dict.fromkeys(anchors + [f["document_id"] for f in followed] + ranked))[: max(self.cases,
                                                                                                len(anchors) + 2)]
        tr.emit("plan", "candidate_pool", pool=pool, fused={d: round(score.get(d, 0), 4) for d in pool})
        for did in pool:
            if not self._room(ws, 3):
                break
            query = why.get(did) or q["question"]
            found = ws.call_tool("find_in_judgment", {"document_id": did, "query": query, "k": 3})
            entry = gathered["judgments"].setdefault(did, {"title": ws.court.judgments[did]["title"],
                                                           "searched_for": query, "windows": []})
            spans = [(p["start"] - 300, p["end"] + 500) for p in (found.get("places") or [])[: self.reads_per_case]]
            if op and did == op["document_id"]:
                spans.insert(0, (op["start"] - 900, op["end"] + 900))
            done: list[tuple[int, int]] = []
            for a, b in spans:
                a = max(0, a)
                if any(a < y and b > x for x, y in done) or not self._room(ws, 1):
                    continue
                done.append((a, b))
                r = ws.call_tool("read_judgment", {"document_id": did, "start": a, "end": b})
                entry["windows"].append({"start": r.get("start"), "end": r.get("end"), "text": r.get("text")})
        gathered["authorities_followed"] = followed
        return gathered, issues

    def _synthesise(self, ws, gathered, extra: str, issues: list[str], limit: int = 34000) -> dict:
        return super()._synthesise(ws, gathered, CLIENT_RULE + extra, issues, limit)


RERANK = ("You choose which passages to read for a legal research question. You get the issues and numbered "
          "candidate passages (judgment, preview). Pick up to {n} candidates most likely to contain the court's own "
          "reasoning, ruling or the decisive facts for the issues; cover every issue; prefer the court's reasoning "
          "over a party's submissions. Return JSON only: {{\"read\": [\"P1\", ...]}}.")
QUOTE_FIRST = ("You select evidence for ONE legal issue, BEFORE any answer is written. From the court judgment windows "
               "and the client documents given, copy 2-5 passages VERBATIM (one to three full sentences, at least 80 "
               "characters, exactly as written): the court's reasoning or outcome on the issue, a passage that cuts "
               "against or qualifies the proposition if any, and the client-document passages that establish or "
               "dispute the matter's facts on this issue. Return JSON only: {\"passages\": [{\"source\": "
               "\"court|client\", \"document_id\": ..., \"version\": \"clean_v1 for court, as listed for client\", "
               "\"quote\": ..., \"role\": \"reasoning|outcome|submission|fact|party_assertion\", "
               "\"bears\": \"supports|against|qualifies\"}]}. Return {\"passages\": []} if nothing bears on it.")
_STANCE = {"supports": "supports_proposition", "against": "against_proposition", "qualifies": "qualifies"}


class QuoteFirst(CaseScan):
    """Research-driven T3 strategy (24 Dec, docs/research_notes.md section 1):
    pool as case_scan -> find_in_judgment top-5 candidate places per case -> ONE listwise rerank call picks the
    places to read (RankGPT / LegalMALR style, JSON ids) -> read them with sentence-group expansion (small-to-big)
    -> per-issue QUOTE-FIRST extraction over court windows AND client documents, quotes checked in code
    (LLMQuoter / FRONT) -> synthesis -> deterministic grounding: any verified quote the synthesis left out is added
    to the findings (labelled), so the writing step cannot drop evidence the reading step found."""

    name = "quote_first"

    def __init__(self, llm: LLMClient, cases: int = 5, cand_per_case: int = 5, reads: int = 10):
        super().__init__(llm, cases=cases)
        self.cand_per_case, self.reads = cand_per_case, reads
        self._verified: list[tuple[str, dict]] = []

    def _gather(self, ws) -> tuple[dict, list[dict]]:
        tr, q = ws.tracer, ws.q
        tr.emit("plan", "orchestrator", config={"name": self.name, "cases": self.cases,
                                                "cand_per_case": self.cand_per_case, "reads": self.reads})
        try:
            resp = self.llm.chat([{"role": "system", "content": DECOMPOSE},
                                  {"role": "user", "content": ws.request()}], purpose="decompose", max_tokens=800)
            issues = (planned.parse_json(resp.content) or {}).get("issues") or []
        except BudgetExceeded:
            issues = []
        issues = [i for i in issues if isinstance(i, dict) and i.get("issue")][:3] or \
            [{"issue": q["question"], "queries": [q["question"]]}]
        tr.emit("plan", "issues", issues=issues)
        gathered = {"client": ws.recon(), "judgments": {}}
        op = q.get("offered_passage")
        anchors = list(q.get("seed_document_ids") or []) + ([op["document_id"]] if op else [])
        score, why = {}, {}
        for iss in issues:
            query = (iss.get("queries") or [iss["issue"]])[0]
            for prof in ("metadata", "bm25"):
                for rank, h in enumerate(ws.call_tool("search_library", {"query": query, "profile": prof,
                                                                         "k": 5}).get("results", [])):
                    score[h["document_id"]] = score.get(h["document_id"], 0) + 1 / (60 + rank)
                    why.setdefault(h["document_id"], iss["issue"])
        followed = []
        for did in anchors[:1]:
            for c in ws.call_tool("library_unit", {"unit": "citations", "document_id": did}).get("data") or []:
                if len(followed) >= 3 or not c.get("case_name"):
                    continue
                cand = (ws.call_tool("find_case", {"name": c["case_name"]}).get("candidates") or [{}])[0]
                if cand.get("document_id") and cand.get("score", 0) >= 1.2 and cand["document_id"] not in anchors:
                    followed.append({"from": did, "case_name": c["case_name"], "document_id": cand["document_id"]})
        tr.emit("plan", "authorities_followed", items=followed)
        ranked = sorted(score, key=lambda d: -score[d])
        pool = list(dict.fromkeys(anchors + [f["document_id"] for f in followed] + ranked))[: max(self.cases,
                                                                                                len(anchors) + 2)]
        tr.emit("plan", "candidate_pool", pool=pool)
        cands = []
        for did in pool:
            if not self._room(ws, self.reads + 2):
                break
            query = why.get(did) or q["question"]
            for p in ws.call_tool("find_in_judgment", {"document_id": did, "query": query,
                                                       "k": self.cand_per_case}).get("places") or []:
                cands.append({"id": f"P{len(cands) + 1}", "document_id": did, "start": p["start"], "end": p["end"],
                              "title": ws.court.judgments[did]["title"], "preview": p["preview"]})
        chosen = []
        if cands:
            try:
                resp = self.llm.chat([{"role": "system", "content": RERANK.format(n=self.reads)},
                                      {"role": "user", "content": json.dumps(
                                          {"question": q["question"], "issues": [i["issue"] for i in issues],
                                           "candidates": [{k: c[k] for k in ("id", "title", "preview")} for c in cands]},
                                          ensure_ascii=False)}], purpose="rerank", max_tokens=300)
                ids = (planned.parse_json(resp.content) or {}).get("read") or []
            except BudgetExceeded:
                ids = []
            byid = {c["id"]: c for c in cands}
            chosen = [byid[i] for i in ids if i in byid][: self.reads]
            if not chosen:                         # rerank unusable -> fall back to the search order
                chosen = cands[: self.reads]
        tr.emit("plan", "rerank", candidates=len(cands), chosen=[c["id"] for c in chosen])
        reads = [(op["document_id"], op["start"] - 900, op["end"] + 900)] if op else []
        reads += [(c["document_id"], c["start"] - 400, c["end"] + 800) for c in chosen]
        done: dict[str, list[tuple[int, int]]] = {}
        for did, a, b in reads:
            a = max(0, a)
            if any(a < y and b > x for x, y in done.get(did, [])) or not self._room(ws, 1):
                continue
            done.setdefault(did, []).append((a, b))
            r = ws.call_tool("read_judgment", {"document_id": did, "start": a, "end": b})
            gathered["judgments"].setdefault(did, {"title": ws.court.judgments[did]["title"], "windows": []})[
                "windows"].append({"start": r.get("start"), "end": r.get("end"), "text": r.get("text")})
        gathered["authorities_followed"] = followed
        return gathered, issues

    def run(self, ws) -> dict:
        gathered, issues = self._gather(ws)
        client = [{"document_id": d.get("document_id"), "version": d.get("version"), "text": d.get("text")}
                  for d in (gathered["client"].get("read") or []) if isinstance(d, dict) and d.get("text")]
        material = compact({"court_windows": gathered["judgments"], "client_documents": client}, 80000)
        by_issue, self._verified = [], []
        for iss in issues:
            try:
                resp = self.llm.chat([{"role": "system", "content": QUOTE_FIRST},
                                      {"role": "user", "content": f"Question: {ws.q['question']}\nIssue: "
                                                                  f"{iss['issue']}\n\n{material}"}],
                                     purpose="quote_first", max_tokens=2000)
                cand = (planned.parse_json(resp.content) or {}).get("passages") or []
            except BudgetExceeded:
                break
            kept, dropped = [], 0
            for c in cand:
                if not isinstance(c, dict):
                    continue
                src = "client" if c.get("source") == "client" else "court"
                cit = {"source": src, "document_id": c.get("document_id"),
                       "version": "clean_v1" if src == "court" else c.get("version"), "quote": c.get("quote")}
                if ws.check_citation(cit):
                    dropped += 1
                    continue
                kept.append({**cit, "role": c.get("role"), "bears": c.get("bears")})
                self._verified.append((iss["issue"], kept[-1]))
            ws.tracer.emit("plan", "issue_evidence", issue=iss["issue"], kept=len(kept), dropped=dropped)
            by_issue.append({"issue": iss["issue"], "verified_passages": kept})
        gathered = {"verified_evidence_by_issue": by_issue, **gathered}
        return self._synthesise(ws, gathered, extra=EXTRACT_RULE + TRACE_RULE,
                                issues=[i["issue"] for i in issues], limit=90000)

    def _ground(self, ws, payload: dict) -> dict:
        from .workspace import all_citations
        cited = " ".join(str(c.get("quote") or "") for c in all_citations(payload)).lower()
        cited = " ".join(cited.split())
        added = []
        for issue, v in self._verified:
            qn = " ".join(str(v["quote"]).lower().split())
            if qn[:80] in cited:
                continue
            added.append({"finding": f"[evidence check, issue: {issue}] {v.get('role') or 'passage'} "
                                     f"({v.get('bears') or 'bears on the issue'}); selected for this issue before "
                                     f"the answer was written and verified verbatim",
                          "stance": _STANCE.get(v.get("bears"), "factual" if v["source"] == "client" else "qualifies"),
                          "citations": [{k: v[k] for k in ("source", "document_id", "version", "quote")}]})
            cited += " " + qn
        if added:
            ws.tracer.emit("plan", "grounding_added", count=len(added))
            payload = {**payload, "findings": list(payload.get("findings") or []) + added}
        return payload


def make(strategy: str, llm: LLMClient):
    if strategy == "authority_trace":
        return AuthorityTrace(llm)
    if strategy == "authority_extract":
        return AuthorityExtract(llm)
    if strategy == "case_scan":
        return CaseScan(llm)
    if strategy == "quote_first":
        return QuoteFirst(llm)
    if strategy == "issue_retrieve":
        return IssueRetrieve(llm)
    if strategy == "single_verify":
        return SingleLoop(llm, verify_repairs=1)
    if strategy.startswith("retrieve_read_"):
        return RetrieveRead(llm, profile=strategy.rsplit("_", 1)[1])
    if strategy == "iterative":
        return planned.PlannedOrchestrator(llm, planned.ADAPTIVE)
    if strategy == "adversarial":
        return planned.PlannedOrchestrator(llm, planned.ADAPTIVE_CHALLENGE)
    raise SystemExit(f"unknown strategy {strategy}")


STRATEGIES = ["single_verify", "retrieve_read_plain", "retrieve_read_metadata", "iterative", "adversarial",
              "issue_retrieve", "authority_trace", "authority_extract", "case_scan", "quote_first"]
