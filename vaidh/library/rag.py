"""Retrieval over the two supplied profiles (plain, metadata) plus a lexical BM25 index.

Dense search uses the saved bge-m3 vectors with cosine similarity. New queries need the
compatible encoder (BAAI/bge-m3 at the pinned revision); encoded queries are cached on disk.
Chunk offsets belong to the profile's own text version (rag_plain / rag_metadata) and are
never transferred to clean_v1. The metadata profile's generated prefix is not court text.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from functools import cached_property
from pathlib import Path

import numpy as np

from .. import config

PROFILES = ("plain", "metadata")
_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set("the a an of and or to in on for by with is was be as at that this it from are were "
            "which has have had not no any all its their his her they he she been shall may".split())


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


class Encoder:
    _model = None

    def __init__(self, data: Path | None = None):
        self.data = data or config.DATA
        self.settings = json.loads((self.data / "rag/encoder.json").read_text(encoding="utf-8"))
        self.cache_dir = config.CACHE / "query_vectors"

    def encode(self, query: str) -> np.ndarray:
        key = hashlib.sha256(query.encode()).hexdigest()
        p = self.cache_dir / f"{key}.npy"
        if p.exists():
            return np.load(p)
        if Encoder._model is None:
            from sentence_transformers import SentenceTransformer
            Encoder._model = SentenceTransformer(self.settings["model_id"],
                                                 revision=self.settings["compatible_query_encoder_revision"],
                                                 device="cpu")
        v = Encoder._model.encode(query, normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        np.save(p, v)
        return v


class DenseIndex:
    def __init__(self, profile: str, data: Path | None = None):
        assert profile in PROFILES
        self.profile = profile
        self.dir = (data or config.DATA) / "rag" / profile

    @cached_property
    def chunks(self) -> list[dict]:
        rows = [json.loads(l) for l in (self.dir / "chunks.jsonl").open(encoding="utf-8") if l.strip()]
        rows.sort(key=lambda r: int(r["row_index"]))
        return rows

    @cached_property
    def vectors(self) -> np.ndarray:
        v = np.load(self.dir / "embeddings.npy", allow_pickle=False)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    @cached_property
    def documents(self) -> dict[str, dict]:
        return {r["document_id"]: r for r in
                (json.loads(l) for l in (self.dir / "documents.jsonl").open(encoding="utf-8") if l.strip())}

    def search(self, query_vec: np.ndarray, k: int = 5, document_ids: set[str] | None = None) -> list[dict]:
        q = query_vec / np.linalg.norm(query_vec)
        scores = self.vectors @ q
        order = np.argsort(-scores)
        out = []
        for i in order:
            c = self.chunks[int(i)]
            if document_ids and c["document_id"] not in document_ids:
                continue
            out.append(self._hit(c, float(scores[i])))
            if len(out) >= k:
                break
        return out

    def _hit(self, c: dict, score: float) -> dict:
        return {"chunk_id": c["chunk_id"], "document_id": c["document_id"], "profile": self.profile,
                "source_version": c["source_version"], "source_start": int(c["source_start"]),
                "source_end": int(c["source_end"]), "score": round(score, 4), "text": c["text"],
                "generated_context": c.get("context_text")}


class BM25Index:
    """Lexical search over the plain-profile chunks (no encoder needed)."""

    def __init__(self, dense: DenseIndex, k1: float = 1.5, b: float = 0.75):
        self.dense, self.k1, self.b = dense, k1, b
        self.docs = [Counter(tokenize(c["text"])) for c in dense.chunks]
        self.lens = np.array([sum(d.values()) for d in self.docs], dtype=np.float32)
        self.avg = float(self.lens.mean())
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 5, document_ids: set[str] | None = None) -> list[dict]:
        terms = tokenize(query)
        scores = np.zeros(len(self.docs), dtype=np.float32)
        for i, d in enumerate(self.docs):
            s = 0.0
            for t in terms:
                f = d.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg))
            scores[i] = s
        out = []
        for i in np.argsort(-scores):
            if scores[i] <= 0:
                break
            c = self.dense.chunks[int(i)]
            if document_ids and c["document_id"] not in document_ids:
                continue
            out.append({**self.dense._hit(c, float(scores[i])), "profile": "bm25_plain"})
            if len(out) >= k:
                break
        return out


class Retriever:
    """Facade: dense (plain|metadata, needs encoder) or lexical BM25 search."""

    def __init__(self, data: Path | None = None):
        self.data = data or config.DATA
        self.indexes = {p: DenseIndex(p, self.data) for p in PROFILES}
        self.encoder = Encoder(self.data)
        self._bm25: BM25Index | None = None

    def bm25(self) -> BM25Index:
        if self._bm25 is None:
            self._bm25 = BM25Index(self.indexes["plain"])
        return self._bm25

    def search(self, query: str, profile: str = "plain", k: int = 5,
               document_ids: set[str] | None = None) -> list[dict]:
        if profile == "bm25":
            return self.bm25().search(query, k, document_ids)
        return self.indexes[profile].search(self.encoder.encode(query), k, document_ids)
