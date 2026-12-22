"""Crash-safe JSON documents on disk. Each write replaces the file atomically, so a process
killed mid-write leaves the previous complete version rather than a torn file."""
from __future__ import annotations

import copy
import json
import os
import threading
import time
from pathlib import Path
from typing import Any


class JsonDoc:
    def __init__(self, path: Path, default: Any = None):
        self.path = path
        self.data = copy.deepcopy(default) if default is not None else {}
        if path.exists():
            self.data = json.loads(path.read_text(encoding="utf-8"))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f"{self.path.suffix}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        # Windows: antivirus/indexer can briefly lock a just-written file; retry the atomic swap.
        for attempt in range(40):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(0.025 * (attempt + 1))

    def exists(self) -> bool:
        return self.path.exists()
