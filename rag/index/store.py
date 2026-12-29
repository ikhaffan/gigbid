"""In-memory vector + BM25 index. Vectors are cached by text, so re-indexing only embeds new chunks."""
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from rank_bm25 import BM25Okapi

from rag.embeddings import embed_many, tokens


@dataclass
class Index:
    chunks: list[dict]
    vectors: np.ndarray | None = None
    bm25: BM25Okapi | None = None
    graph: dict[str, set[int]] = field(default_factory=dict)  # V9: skill / industry node -> chunk indices

    @classmethod
    def build(cls, chunks: list[dict]) -> "Index":
        # Only chunk text is indexed. Skill tags stay metadata, otherwise retrieval would read the answers.
        idx = cls(chunks=chunks)
        if chunks:
            idx.vectors = embed_many([c["text"] for c in chunks])
            idx.bm25 = BM25Okapi([tokens(c["text"]) or ["_"] for c in chunks])
        g = defaultdict(set)
        for i, c in enumerate(chunks):
            for node in [*(c.get("skills") or []), c.get("client_industry")]:
                if node:
                    g[node.lower()].add(i)
        idx.graph = dict(g)
        return idx
