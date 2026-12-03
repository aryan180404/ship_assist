"""Semantic kNN intent layer: MiniLM embeddings of the training utterances.

Blended with the TF-IDF + LogReg probabilities so paraphrases the lexical model never saw
("order not received yet") still land on the right intent. Per-label score = mean of the
top-3 cosine similarities; converted to a distribution with a temperature softmax.
"""
from __future__ import annotations

import hashlib
import json
import pickle

import numpy as np

from .config import CACHE_DIR
from .intent import load_training
from .rag import get_index

_STATE: dict[str, object] = {}


def _load() -> tuple[np.ndarray, list[str]]:
    if "mat" not in _STATE:
        rows = load_training()
        idx = get_index()
        assert idx.emb is not None
        texts = [r["text"] for r in rows]
        labels = [r["label"] for r in rows]
        digest = hashlib.sha1((json.dumps(texts) + idx.emb.kind).encode()).hexdigest()[:12]
        cache = CACHE_DIR / f"intent_emb_{idx.emb.kind}.pkl"
        mat = None
        if cache.exists():
            try:
                blob = pickle.loads(cache.read_bytes())
                mat = blob["mat"] if blob["digest"] == digest else None
            except Exception:  # noqa: BLE001
                mat = None
        if mat is None:
            mat = idx.emb.encode(texts)
            cache.write_bytes(pickle.dumps({"digest": digest, "mat": mat}))
        _STATE["mat"], _STATE["labels"] = mat, labels
    return _STATE["mat"], _STATE["labels"]  # type: ignore[return-value]


def knn_distribution(text: str, temperature: float = 0.012) -> dict[str, float]:
    mat, labels = _load()
    sims = mat @ get_index().encode_query(text)
    per: dict[str, list[float]] = {}
    for s, lab in zip(sims, labels):
        per.setdefault(lab, []).append(float(s))
    scores = {lab: float(np.mean(sorted(v, reverse=True)[:3])) for lab, v in per.items()}
    labs = list(scores)
    z = np.array([scores[l] for l in labs]) / temperature
    p = np.exp(z - z.max())
    p /= p.sum()
    return dict(zip(labs, p.tolist()))


def blend(top: list[tuple[str, float]], text: str, w_knn: float = 0.5) -> list[tuple[str, float]]:
    emb = get_index().emb
    if emb is None or emb.kind != "minilm":
        # TF-IDF fallback (e.g. on Vercel without torch): a kNN vote over the same sparse features adds
        # nothing the lexical classifier hasn't seen, so keep its distribution as-is.
        return top
    knn = knn_distribution(text)
    lex = dict(top)
    labs = set(knn) | set(lex)
    mixed = {l: (1 - w_knn) * lex.get(l, 0.0) + w_knn * knn.get(l, 0.0) for l in labs}
    return sorted(mixed.items(), key=lambda kv: -kv[1])[:5]
