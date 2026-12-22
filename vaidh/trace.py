"""Append-only, timestamped execution trace shared by every worker process of a run."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any


class Tracer:
    def __init__(self, path: Path | None, worker: str = "w0"):
        self.path = path
        self.worker = worker
        self.memory_only: list[dict] = []
        self._seq = 0
        self._lock = threading.Lock()   # parallel steps emit from several threads
        self.malformed_lines = 0
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                self._seq = sum(1 for _ in path.open(encoding="utf-8"))

    def emit(self, kind: str, name: str, status: str = "ok", **fields: Any) -> dict:
        """kind: plan | task | tool | memory | action | access | event | model | worker | result."""
        with self._lock:
            self._seq += 1
            rec = {"seq": self._seq, "ts": round(time.time(), 3), "worker": self.worker,
                   "kind": kind, "name": name, "status": status}
            rec.update({k: v for k, v in fields.items() if v is not None})
            if self.path is None:
                self.memory_only.append(rec)
            else:
                line = json.dumps(rec, ensure_ascii=False, default=str) + "\n"
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(line)
        return rec

    def read_all(self) -> list[dict]:
        if self.path is None:
            return list(self.memory_only)
        if not self.path.exists():
            return []
        out, bad = [], 0
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    bad += 1   # keep going: a damaged line must not lose the whole result
        self.malformed_lines = bad
        if bad:
            out.append({"kind": "worker", "name": "trace_malformed_lines", "status": "warning", "count": bad})
        return out
