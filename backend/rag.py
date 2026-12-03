"""Policy RAG over data/guidelines.md.

Hybrid retrieval: own BM25 + dense embeddings (MiniLM, TF-IDF fallback when the model
can't load), fused with Reciprocal Rank Fusion, then intent-aware boosting and
must-include guardrail clauses. Scores are on a FIXED scale (not per-query normalised)
so the retrieval term in the confidence blend actually carries signal.
"""
from __future__ import annotations

import hashlib
import os
import math
import pickle
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .config import CACHE_DIR, DATA_DIR

HEAD_RE = re.compile(r"^###\s*\[([A-Z]+-\d+\.\d+)\]\s*(.+?)\s*$")
SECTION_RE = re.compile(r"^##\s+(.+?)\s*$")
TOKEN_RE = re.compile(r"[a-z0-9₹]+")
STOP = set("""a an the and or of to in on for is are was be it this that with as at by from i you your we our
my me can will not do does did have has had if so but what when where how which who please pls hi hello""".split())

# Clauses that must reach the LLM for a given intent group / label (guardrails first).
MUST_INCLUDE_GROUP = {
    "REF": ["REF-5.1", "REF-5.2"],
    "ORD": ["ORD-3.3"],
    "CAN": ["CAN-7.1", "CAN-7.2"],
    "RET": ["RET-4.1"],
    "FRD": ["FRD-10.1"],
    "PAY": [],
    "ACC": ["FRD-10.1"],
    "ESC": ["ESC-11.4"],
}
MUST_INCLUDE_LABEL = {
    "Delayed": ["CMP-6.1", "CMP-6.3"],
    "Damaged": ["ORD-3.7"],
    "Wrong": ["ORD-3.6"],
    "Missing": ["ORD-3.6"],
    "Reverse Pickup Enquiry": ["RET-4.3"],
    "Return request": ["RET-4.2"],
    "COD Refund Details": ["REF-5.4"],
}
# Retrieval-group boost: policy groups related to each intent group.
RELATED = {"ORD": {"ORD", "CMP"}, "REF": {"REF", "CMP"}, "RET": {"RET"}, "CAN": {"CAN"},
           "PAY": {"PAY"}, "ACC": {"ACC"}, "FRD": {"FRD"}, "ESC": {"ESC"}, "POL": {"POL", "BOT"},
           "BOT": {"BOT"}}


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOP and len(t) > 1]


@dataclass
class Chunk:
    id: str
    title: str
    section: str
    body: str

    @property
    def group(self) -> str:
        return self.id.split("-")[0]

    @property
    def text(self) -> str:
        return f"{self.title}. {self.body}"


@dataclass
class Hit:
    chunk: Chunk
    score: float          # fixed-scale relevance 0..1
    rrf: float = 0.0
    forced: bool = False

    def public(self) -> dict[str, Any]:
        return {"id": self.chunk.id, "title": self.chunk.title, "score": round(self.score, 3)}


def load_chunks() -> list[Chunk]:
    path = DATA_DIR / "guidelines.md"
    if not path.exists():
        path = DATA_DIR / "_dev_guidelines.md"
    chunks: list[Chunk] = []
    section, cur, buf = "", None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if (m := HEAD_RE.match(line)):
            if cur:
                chunks.append(Chunk(cur[0], cur[1], section, "\n".join(buf).strip()))
            cur, buf = (m.group(1), m.group(2)), []
        elif (s := SECTION_RE.match(line)) and not line.startswith("###"):
            if cur:
                chunks.append(Chunk(cur[0], cur[1], section, "\n".join(buf).strip()))
                cur, buf = None, []
            section = s.group(1)
        elif cur:
            buf.append(line)
    if cur:
        chunks.append(Chunk(cur[0], cur[1], section, "\n".join(buf).strip()))
    return chunks


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.4, b: float = 0.75) -> None:
        self.docs, self.k1, self.b = docs, k1, b
        self.avg = sum(map(len, docs)) / max(1, len(docs))
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.tfs = [Counter(d) for d in docs]

    def scores(self, q: list[str]) -> np.ndarray:
        out = np.zeros(len(self.docs))
        for i, (tf, d) in enumerate(zip(self.tfs, self.docs)):
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avg))
            out[i] = s
        return out


class Embedder:
    """MiniLM sentence embeddings; TF-IDF fallback when the model can't be loaded."""

    def __init__(self) -> None:
        self.kind = "tfidf"
        self.model = None
        self.vec = None
        try:
            if os.getenv("EMBEDDINGS", "auto").lower() == "tfidf":   # serverless: no torch in the bundle
                raise ImportError("embeddings disabled")
            from sentence_transformers import SentenceTransformer  # heavy import
            self.model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
            self.kind = "minilm"
        except Exception:  # noqa: BLE001 - offline / missing weights
            self.model = None

    def fit(self, texts: list[str]) -> None:
        if self.model is None:
            from sklearn.feature_extraction.text import TfidfVectorizer
            self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1).fit(texts)

    def encode(self, texts: list[str]) -> np.ndarray:
        if self.model is not None:
            return np.asarray(self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False))
        assert self.vec is not None
        m = self.vec.transform(texts).toarray()
        n = np.linalg.norm(m, axis=1, keepdims=True)
        return m / np.where(n == 0, 1, n)

    # map raw cosine to a fixed 0..1 relevance scale (different per backend)
    def calibrate(self, cos: float) -> float:
        lo, hi = (0.15, 0.60) if self.kind == "minilm" else (0.10, 0.28)   # char-n-gram TF-IDF range, measured
        return float(min(1.0, max(0.0, (cos - lo) / (hi - lo))))


@dataclass
class PolicyIndex:
    chunks: list[Chunk] = field(default_factory=list)
    by_id: dict[str, Chunk] = field(default_factory=dict)
    bm25: BM25 | None = None
    emb: Embedder | None = None
    mat: np.ndarray | None = None

    def build(self) -> "PolicyIndex":
        self.chunks = load_chunks()
        self.by_id = {c.id: c for c in self.chunks}
        self.bm25 = BM25([tokenize(c.text) for c in self.chunks])
        self.emb = Embedder()
        texts = [c.text for c in self.chunks]
        self.emb.fit(texts)
        digest = hashlib.sha1(("\n".join(texts) + self.emb.kind).encode()).hexdigest()[:12]
        cache = CACHE_DIR / f"policy_emb_{self.emb.kind}.pkl"
        if cache.exists():
            try:
                blob = pickle.loads(cache.read_bytes())
                if blob["digest"] == digest:
                    self.mat = blob["mat"]
            except Exception:  # noqa: BLE001
                self.mat = None
        if self.mat is None:
            self.mat = self.emb.encode(texts)
            cache.write_bytes(pickle.dumps({"digest": digest, "mat": self.mat}))
        return self

    def search(self, query: str, *, group: str | None = None, label: str | None = None,
               k: int = 5, extra_ids: list[str] | None = None) -> list[Hit]:
        assert self.bm25 is not None and self.emb is not None and self.mat is not None
        q_tokens = tokenize(query)
        bm = self.bm25.scores(q_tokens)
        qv = self.emb.encode([query])[0]
        cos = self.mat @ qv
        # Reciprocal Rank Fusion (k=60)
        rrf = np.zeros(len(self.chunks))
        for arr in (bm, cos):
            for rank, idx in enumerate(np.argsort(-arr)):
                rrf[idx] += 1.0 / (60 + rank + 1)
        related = RELATED.get(group or "", set())
        for i, c in enumerate(self.chunks):
            if c.group in related:
                rrf[i] *= 1.25
        # fixed-scale relevance: calibrated cosine blended with saturating BM25
        bm_sat = bm / (bm + 6.0)
        rel = np.array([0.7 * self.emb.calibrate(float(cos[i])) + 0.3 * float(bm_sat[i])
                        for i in range(len(self.chunks))])
        order = list(np.argsort(-rrf))[:k]
        hits = [Hit(self.chunks[i], float(rel[i]), float(rrf[i])) for i in order]
        want = list(MUST_INCLUDE_GROUP.get(group or "", [])) + list(MUST_INCLUDE_LABEL.get(label or "", []))
        want += extra_ids or []
        have = {h.chunk.id for h in hits}
        for cid in want:
            if cid in self.by_id and cid not in have:
                i = self.chunks.index(self.by_id[cid])
                hits.append(Hit(self.by_id[cid], float(rel[i]), float(rrf[i]), forced=True))
                have.add(cid)
        return hits

    def encode_query(self, text: str) -> np.ndarray:
        assert self.emb is not None
        return self.emb.encode([text])[0]


def context_block(hits: list[Hit]) -> str:
    return "\n\n".join(f"[{h.chunk.id}] {h.chunk.title}\n{h.chunk.body}" for h in hits)


_INDEX: PolicyIndex | None = None


def get_index() -> PolicyIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = PolicyIndex().build()
    return _INDEX
