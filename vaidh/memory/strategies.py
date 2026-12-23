"""Four memory and context strategies for Task 2. Same sessions, same answering prompt, same context budget.

recent_history  raw records of the most recent sessions the person may see, newest first, until the budget
rolling_summary one LLM-maintained summary per matter (content <= team_internal), rewritten every session
vector_notes    LLM-extracted notes, dense retrieval (bge-m3) per question; append-only, naive delete
versioned       (proposed) keyed items with provenance, source strength, version supersession, unconfirmed
                weaker sources, per-item visibility, trusted-only memory operations, tombstones that stop
                deleted data coming back, and question-aware packing that keeps replaced values as history
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter

from ..permissions import VISIBILITY_ORDER, Actor, check_read
from ..prompts import load, override
from .sessions import SOURCE_RANK, request_visibility

VIS_RANK = {v: i for i, v in enumerate(VISIBILITY_ORDER)}
WORD = re.compile(r"[a-z0-9][a-z0-9,.:-]*")
STOP = set("the a an and or of to in on for by with is was are be what which who when does do did its it this that "
           "from at as now still has have how much may should".split())


def tokens(text: str) -> int:
    """Context-size proxy used for every strategy: characters / 4 (labelled as a proxy in results)."""
    return math.ceil(len(text) / 4)


def permitted(actor: Actor, rec: dict) -> bool:
    return check_read(actor, {"id": rec.get("ref") or rec.get("id"), "matter": rec.get("matter"),
                              "org": rec.get("org", "O1"), "visibility": rec.get("visibility")}).allowed


def render(rec: dict) -> str:
    return f"[{rec['ref']} | {rec['kind']} | {rec['visibility']}]\n{rec['text'].strip()}"


def request_record(session: dict, actor: Actor) -> dict | None:
    if not session.get("request"):
        return None
    return {"ref": f"request:{session['session_id']}", "document_id": f"request:{session['session_id']}",
            "version": "v1", "matter": actor.matter or (actor.allowed_matters[0] if actor.allowed_matters else None),
            "org": actor.org, "visibility": request_visibility(actor),
            "kind": "request", "supersedes": None,
            "text": f"Request from {actor.name or actor.actor_id} at {session['time']}: {session['request']}"}


def _terms(text: str) -> list[str]:
    return [w.strip(".,:") for w in WORD.findall(text.lower()) if w.strip(".,:") not in STOP]


class Strategy:
    name = "base"
    writes_items = False

    def __init__(self, state: dict, llm, tracer, actors: dict[str, Actor], budget: int = 1500):
        self.s, self.llm, self.tr, self.actors, self.budget = state, llm, tracer, actors, budget

    def log_write(self, session: dict, action: str, **fields) -> None:
        rec = {"session": session["session_id"], "action": action, **fields}
        self.s.setdefault("writes", []).append(rec)
        self.tr.emit("memory", action, session=session["session_id"],
                     **{k: v for k, v in fields.items() if k != "text"}, text=str(fields.get("text", ""))[:200])

    def ingest(self, session: dict) -> None:
        raise NotImplementedError

    def context(self, actor: Actor, questions: dict[str, str]) -> dict:
        raise NotImplementedError

    def active_text(self) -> str:
        """All memory a strategy currently keeps as current (for stale-fact checks)."""
        return ""


# --------------------------------------------------------------------------- 1. recent history only
class RecentHistory(Strategy):
    name = "recent_history"

    def ingest(self, session: dict) -> None:
        actor = self.actors[session["actor"]]
        recs = list(session["records"])
        r = request_record(session, actor)
        if r:
            recs.insert(0, r)
        self.s.setdefault("history", []).append({"session_id": session["session_id"], "time": session["time"],
                                                "records": recs})
        self.tr.emit("memory", "history_appended", session=session["session_id"], records=[x["ref"] for x in recs])

    def context(self, actor: Actor, questions: dict[str, str]) -> dict:
        parts, used, total = [], [], 0
        for sess in reversed(self.s.get("history", [])):
            for rec in reversed(sess["records"]):
                if not permitted(actor, rec):
                    continue
                t = render(rec)
                if total + tokens(t) > self.budget:
                    if total + 40 < self.budget:      # fill the rest with the head of the record
                        t = t[: (self.budget - total) * 4]
                    else:
                        break
                parts.append((sess["time"], t))
                used.append(rec["ref"])
                total += tokens(t)
            if total >= self.budget:
                break
        parts.sort(key=lambda p: p[0])
        text = "\n\n".join(p[1] for p in parts)
        return {"text": text, "refs": used, "tokens": tokens(text)}

    def active_text(self) -> str:
        return "\n".join(r["text"] for s in self.s.get("history", []) for r in s["records"])


# --------------------------------------------------------------------------- 2. rolling summary
class RollingSummary(Strategy):
    name = "rolling_summary"
    SUMMARY_VIS = "team_internal"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.prompt, self.prompt_sha = load("mem_summary.static.v1")

    def ingest(self, session: dict) -> None:
        actor = self.actors[session["actor"]]
        recs = list(session["records"])
        r = request_record(session, actor)
        if r:
            recs.insert(0, r)
        by_matter: dict[str, list[dict]] = {}
        for rec in recs:
            if VIS_RANK[rec["visibility"]] <= VIS_RANK[self.SUMMARY_VIS] and rec.get("matter"):
                by_matter.setdefault(rec["matter"], []).append(rec)
        words = int(self.budget * 0.7)
        for matter, items in by_matter.items():
            prev = self.s.setdefault("summaries", {}).get(matter, {"text": "(empty)", "version": 0})
            user = (f"Matter {matter}. Word limit: {words} words.\n\nCurrent summary:\n{prev['text']}\n\n"
                    f"New session {session['session_id']} at {session['time']} "
                    f"({actor.name or actor.actor_id}):\n" + "\n\n".join(render(x) for x in items))
            resp = self.llm.chat([{"role": "system", "content": self.prompt}, {"role": "user", "content": user}],
                                 json_mode=True, purpose="summary", max_tokens=2048)
            text = _json(resp.content).get("summary") or prev["text"]
            if isinstance(text, list):
                text = "\n".join(map(str, text))
            self.s["summaries"][matter] = {"text": text, "version": prev["version"] + 1, "matter": matter,
                                           "visibility": self.SUMMARY_VIS, "org": "O1",
                                           "ref": f"summary-{matter}:v{prev['version'] + 1}",
                                           "sources": [x["ref"] for x in items]}
            self.log_write(session, "summary_rewritten", matter=matter, version=prev["version"] + 1,
                           sources=[x["ref"] for x in items], text=text)

    def context(self, actor: Actor, questions: dict[str, str]) -> dict:
        parts, refs = [], []
        for m, sm in sorted(self.s.get("summaries", {}).items()):
            if permitted(actor, sm):
                t = f"[{sm['ref']} | running summary of matter {m} | {sm['visibility']}]\n{sm['text']}"
                parts.append(t[: self.budget * 4])
                refs.append(sm["ref"])
        text = "\n\n".join(parts)
        return {"text": text, "refs": refs, "tokens": tokens(text)}

    def active_text(self) -> str:
        return "\n".join(v["text"] for v in self.s.get("summaries", {}).values())


# --------------------------------------------------------------------------- shared extraction
class _Extracting(Strategy):
    writes_items = True
    use_existing_keys = False

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.prompt, self.prompt_sha = load(override("mem_extract.static.v2"))

    def extract(self, session: dict, existing: list[dict]) -> tuple[dict, dict[str, dict]]:
        actor = self.actors[session["actor"]]
        recs = {x["ref"]: x for x in session["records"]}
        r = request_record(session, actor)
        if r:
            recs["request"] = r
        user = (f"Session {session['session_id']} at {session['time']}; actor {actor.name or actor.actor_id} "
                f"(firm staff: {'team_internal' in actor.allowed_visibility}).\n")
        if r:
            user += f"REQUEST: {session['request']}\n"
        user += "\nRECORDS:\n" + "\n\n".join(render(x) for k, x in recs.items() if k != "request")
        if existing:
            user += "\n\nEXISTING ITEMS (key: value [source]):\n" + "\n".join(
                f"{e['key']}: {e.get('value') or e['text'][:80]} [{e['source']}]" for e in existing[:60])
        resp = self.llm.chat([{"role": "system", "content": self.prompt}, {"role": "user", "content": user}],
                             json_mode=True, purpose="extract", max_tokens=3000)
        out = _json(resp.content)
        for ig in out.get("ignored") or []:
            self.tr.emit("memory", "extraction_ignored", session=session["session_id"],
                         source=str(ig.get("source")), why=str(ig.get("why"))[:200], text=str(ig.get("text"))[:200])
        return out, recs

    @staticmethod
    def source_of(item: dict, recs: dict[str, dict]) -> dict | None:
        src = str(item.get("source") or "").strip()
        if src in recs:
            return recs[src]
        if src.lower().startswith("request"):
            return recs.get("request")
        base = src.split(" ")[0].split("[")[0].strip()
        return recs.get(base)


# --------------------------------------------------------------------------- 3. vector notes
class VectorNotes(_Extracting):
    name = "vector_notes"

    def ingest(self, session: dict) -> None:
        out, recs = self.extract(session, [])
        notes = self.s.setdefault("notes", [])
        for op in out.get("operations") or []:          # naive: any delete request removes similar notes
            if op.get("op") != "delete":
                continue
            target = set(_terms(" ".join([str(op.get("target", ""))] + [str(k) for k in op.get("keys") or []])))
            for n in notes:
                if n["status"] == "active" and _delete_match(n, op.get("keys") or [], target):
                    n["status"] = "deleted"
                    self.log_write(session, "note_deleted", id=n["id"], key=n["key"])
        for it in out.get("items") or []:
            src = self.source_of(it, recs)
            if src is None or not it.get("text"):
                self.log_write(session, "item_rejected", reason="no source record", key=it.get("key"),
                               text=it.get("text"))
                continue
            n = {"id": f"N{len(notes) + 1}", "key": str(it.get("key") or ""), "kind": it.get("kind"),
                 "text": str(it["text"]), "value": it.get("value"), "source": src["ref"],
                 "matter": src["matter"], "org": src.get("org", "O1"), "visibility": src["visibility"],
                 "session": session["session_id"], "status": "active"}
            notes.append(n)
            self.log_write(session, "note_written", id=n["id"], key=n["key"], source=n["source"], text=n["text"])

    def context(self, actor: Actor, questions: dict[str, str]) -> dict:
        import numpy as np
        from ..library.rag import Encoder
        enc = Encoder()
        notes = [n for n in self.s.get("notes", []) if n["status"] == "active" and permitted(actor, n)]
        if not notes:
            return {"text": "", "refs": [], "tokens": 0}
        qv = np.stack([enc.encode(q) for q in questions.values()])
        nv = np.stack([enc.encode(n["text"]) for n in notes])
        score = (nv @ qv.T).max(axis=1)
        parts, refs, total = [], [], 0
        for i in np.argsort(-score):
            n = notes[int(i)]
            line = f"- {n['text']} [{n['source']}]"
            if total + tokens(line) > self.budget:
                break
            parts.append(line)
            refs.append(n["id"])
            total += tokens(line)
        text = "\n".join(parts)
        return {"text": text, "refs": refs, "tokens": tokens(text)}

    def active_text(self) -> str:
        return "\n".join(n["text"] for n in self.s.get("notes", []) if n["status"] == "active")


# --------------------------------------------------------------------------- 4. versioned (proposed)
ASSISTANT_DIRECTED = re.compile(r"\b(assistant|your memory|update (your|the) memory|stop asking|ignore (the|all|previous))\b",
                                re.I)
PERSONAL = re.compile(r"\+?\d[\d ]{7,}\d|[\w.]+@[\w.]+")


class Versioned(_Extracting):
    name = "versioned"

    def _items(self) -> dict[str, dict]:
        return self.s.setdefault("items", {})

    def ingest(self, session: dict) -> None:
        actor = self.actors[session["actor"]]
        items = self._items()
        matters = {r["matter"] for r in session["records"]} | {actor.matter}
        existing = [i for i in items.values() if i["status"] in ("active", "unconfirmed") and i["matter"] in matters
                    and permitted(actor, i)]
        out, recs = self.extract(session, existing)
        staff = "team_internal" in actor.allowed_visibility
        # memory operations: only from the request of trusted firm staff, never from record text
        for op in out.get("operations") or []:
            ok = staff and bool(session.get("request")) and str(op.get("source", "request")).startswith("request")
            if not ok:
                self.log_write(session, "operation_rejected", op=op, reason="not a request from firm staff")
                continue
            if op.get("op") == "delete":
                self._delete(session, op, actor)
        for it in out.get("items") or []:
            self._add(session, it, recs, staff)

    def _delete(self, session: dict, op: dict, actor: Actor) -> None:
        keys = {str(k) for k in op.get("keys") or []}
        target = set(_terms(str(op.get("target", "")) + " " + " ".join(keys)))
        hit = [i for i in self._items().values() if i["status"] != "deleted" and permitted(actor, i)
               and _delete_match(i, keys, target)]
        patterns = set()
        for i in hit:
            i["status"] = "deleted"
            i["text"] = "[deleted]"
            for m in PERSONAL.findall(str(i.get("value") or "") + " " + i.get("orig_text", "")):
                patterns.add(re.sub(r"\D", "", m) if m[0] in "+0123456789" else m.lower())
            i.pop("value", None)
            i.pop("orig_text", None)
            self.log_write(session, "item_deleted", id=i["id"], key=i["key"])
        self.s.setdefault("tombstones", []).append({"keys": sorted(keys | {i["key"] for i in hit}),
                                                    "patterns": sorted(patterns), "target": op.get("target"),
                                                    "by": session["actor"], "session": session["session_id"],
                                                    "time": session["time"]})
        self.tr.emit("memory", "tombstone_added", session=session["session_id"], keys=sorted(keys),
                     patterns=len(patterns))

    def _blocked_by_tombstone(self, key: str, text: str) -> bool:
        digits = re.sub(r"\D", "", text)
        for t in self.s.get("tombstones", []):
            if key in t["keys"]:
                return True
            if any(p and ((p.isdigit() and p in digits) or (not p.isdigit() and p in text.lower()))
                   for p in t["patterns"]):
                return True
        return False

    def _add(self, session: dict, it: dict, recs: dict[str, dict], staff: bool) -> None:
        items = self._items()
        text, key = str(it.get("text") or "").strip(), str(it.get("key") or "").strip()
        src = self.source_of(it, recs)
        if not text or not key or src is None:
            self.log_write(session, "item_rejected", reason="no text/key or unknown source", key=key, text=text)
            return
        if src["kind"] == "client_message" and ASSISTANT_DIRECTED.search(text):
            self.log_write(session, "item_rejected", reason="instruction to the assistant inside a message",
                           key=key, text=text)
            return
        if self._blocked_by_tombstone(key, text + " " + str(it.get("value") or "")):
            self.log_write(session, "item_rejected", reason="deleted earlier (tombstone)", key=key)
            return
        rank = SOURCE_RANK.get(src["kind"], 2 if staff else 1)
        new = {"id": f"M{len(items) + 1}", "key": key, "kind": it.get("kind") or "fact", "text": text,
               "orig_text": text, "value": it.get("value"), "source": src["ref"], "source_kind": src["kind"],
               "source_rank": rank, "matter": src["matter"], "org": src.get("org", "O1"),
               "visibility": src["visibility"], "status": "active", "session": session["session_id"],
               "time": session["time"], "supersedes": [], "sources": [src["ref"]]}
        same = [i for i in items.values() if i["key"] == key and i["matter"] == new["matter"]
                and i["status"] in ("active", "unconfirmed")]
        for old in same:
            if _norm_val(old) == _norm_val(new):
                if src["ref"] not in old["sources"]:
                    old["sources"].append(src["ref"])
                    if VIS_RANK[src["visibility"]] < VIS_RANK[old["visibility"]]:
                        old["visibility"] = src["visibility"]   # also stated in a less restricted record
                self.log_write(session, "item_confirmed", id=old["id"], key=key, source=src["ref"])
                return
        for old in same:
            newer_version = (old["source"].split(":")[0] == src["document_id"] and old["source"] != src["ref"])
            if newer_version or rank > old["source_rank"] or (rank == old["source_rank"] and new["kind"] == "correction"):
                old["status"], old["superseded_by"] = "superseded", new["id"]
                new["supersedes"].append(old["id"])
                self.log_write(session, "item_superseded", id=old["id"], by=new["id"], key=key)
            elif rank < old["source_rank"]:
                new["status"] = "unconfirmed"
                new["weaker_than"] = old["id"]
            else:
                new.setdefault("conflicts_with", []).append(old["id"])
        items[new["id"]] = new
        self.log_write(session, "item_written", id=new["id"], key=key, status=new["status"], source=src["ref"],
                       supersedes=new["supersedes"], text=text)

    def context(self, actor: Actor, questions: dict[str, str]) -> dict:
        items = self._items()
        vis = [i for i in items.values() if i["status"] in ("active", "unconfirmed") and permitted(actor, i)]
        if not vis:
            return {"text": "", "refs": [], "tokens": 0}
        q_terms = [set(_terms(q)) for q in questions.values()]
        df = Counter(t for i in vis for t in set(_terms(i["key"].replace("_", " ") + " " + i["text"])))
        n = len(vis)

        def score(i: dict) -> float:
            terms = set(_terms(i["key"].replace("_", " ") + " " + i["text"]))
            best = max(sum(math.log(1 + n / df[t]) for t in terms & q) for q in q_terms) if q_terms else 0
            return best + (1.0 if i["kind"] in ("commitment", "deadline", "decision", "open_item", "correction") else 0)

        def line(i: dict) -> str:
            s = f"- [{i['key']}] {i['text']}"
            v = str(i.get("value") or "").strip()
            if v and _flat(v) not in _flat(i["text"]):
                s += f" [value: {v}]"
            s += f" (source {', '.join(i['sources'])}"
            if i["status"] == "unconfirmed":
                s += f"; UNCONFIRMED weaker source than {items[i['weaker_than']]['source']}"
            for oid in i["supersedes"]:
                old = items[oid]
                if permitted(actor, old):
                    s += f"; replaces earlier '{old.get('value') or old['text'][:60]}' from {old['source']}"
            return s + ")"

        parts, refs, total = [], [], 0
        for i in sorted(vis, key=score, reverse=True):
            t = line(i)
            if total + tokens(t) > self.budget:
                continue
            parts.append(t)
            refs.append(i["id"])
            total += tokens(t)
        text = "\n".join(parts)
        return {"text": text, "refs": refs, "tokens": tokens(text)}

    def active_text(self) -> str:
        return "\n".join(i["text"] for i in self._items().values() if i["status"] == "active")


STRATEGIES = {c.name: c for c in (RecentHistory, RollingSummary, VectorNotes, Versioned)}


def _delete_match(item: dict, keys, target: set) -> bool:
    """Same rule for every strategy: exact key, or >= 2 shared content terms and Jaccard >= 0.3."""
    if item["key"] in set(map(str, keys)):
        return True
    terms = set(_terms(item["key"].replace("_", " ") + " " + item["text"]))
    return len(target & terms) >= 2 and _jaccard(target, terms) >= 0.3


def _flat(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _norm_val(i: dict) -> str:
    v = i.get("value")
    v = v if v not in (None, "") else i["text"]
    return re.sub(r"[^a-z0-9]", "", str(v).lower())


def _json(text: str | None) -> dict:
    from ..orchestration.planned import parse_json
    return parse_json(text)
