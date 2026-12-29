"""Open embedding model and cross-encoder on CPU (fastembed/ONNX), with a hashed fallback for CI."""
import hashlib
import re
from functools import lru_cache

import numpy as np

from agent.config import load_config

TOKEN = re.compile(r"[a-z0-9\+#\.]+")
STOP = set(["a", "an", "the", "and", "or", "of", "to", "in", "for", "with", "on", "at", "by", "is", "are", "was", "were", "be", "this", "that", "it", "as", "from", "i", "we", "you", "our", "your", "my"])
_cache: dict[str, np.ndarray] = {}


def tokens(text: str) -> list[str]:
    out = []
    for t in TOKEN.findall(text.lower()):
        t = t.strip(".")
        if t and t not in STOP:
            out.append(t)
    return out


def _hash_embed(text: str, dim: int = 384) -> np.ndarray:
    v = np.zeros(dim, dtype=np.float32)
    for t in tokens(text):
        v[int(hashlib.md5(t.encode()).hexdigest(), 16) % dim] += 1.0
    return v / (np.linalg.norm(v) or 1.0)


@lru_cache
def _model():
    name = load_config()["models"]["embeddings"]
    if name == "hash":
        return None
    from fastembed import TextEmbedding

    return TextEmbedding(name)


def embed_many(texts: list[str]) -> np.ndarray:
    todo = [t for t in dict.fromkeys(texts) if t not in _cache]
    if todo:
        m = _model()
        for t, v in zip(todo, m.embed(todo) if m else map(_hash_embed, todo)):
            _cache[t] = np.asarray(v, dtype=np.float32) / (np.linalg.norm(v) or 1.0)
    return np.stack([_cache[t] for t in texts])


def embed(text: str) -> np.ndarray:
    return embed_many([text])[0]


@lru_cache
def _reranker():
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(load_config()["models"]["reranker"])


_rr: dict[tuple[str, str], float] = {}


def rerank_scores(query: str, docs: list[str]) -> list[float]:
    if load_config()["models"]["embeddings"] == "hash":  # CI: lexical overlap stands in for the cross-encoder
        q = set(tokens(query))
        return [len(q & set(tokens(d))) / (len(q) or 1) for d in docs]
    todo = [d for d in dict.fromkeys(docs) if (query, d) not in _rr]
    if todo:
        for d, s in zip(todo, _reranker().rerank(query, todo)):
            _rr[(query, d)] = float(s)
    return [_rr[(query, d)] for d in docs]
