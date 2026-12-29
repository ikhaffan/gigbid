"""Factory: the variant is chosen by config (R6), never hard-coded. Every search is scoped to one freelancer."""
from importlib import import_module

from agent.config import load_config
from rag.index.store import Index
from rag.ingest.loaders import build_chunks, load_items

VARIANTS = ["v0_naive", "v1_decompose", "v2_hybrid", "v3_rerank", "v4_outcome", "v5_multivector", "v8_corrective", "v9_skill_graph"]


class Retriever:
    def __init__(self, items: list[dict] | None = None, variant: str | None = None):
        cfg = load_config()["rag"]
        self.variant, self.k = variant or cfg["variant"], cfg["k"]
        self.items = items if items is not None else load_items()
        self._index: dict[str, Index] = {}

    def index_for(self, freelancer_id: str | None) -> Index:
        key = freelancer_id or "*"
        if key not in self._index:  # one index per tenant: another user's evidence is never even scored
            mine = [i for i in self.items if not freelancer_id or i["freelancer_id"] == freelancer_id]
            self._index[key] = Index.build(build_chunks(mine))
        return self._index[key]

    def reload(self) -> None:
        self.items, self._index = load_items(), {}

    def search(self, query: str, k: int | None = None, freelancer_id: str | None = None, requirements: list[str] | None = None) -> list[dict]:
        want = k or self.k
        fn = import_module(f"rag.variants.{self.variant}").retrieve
        hits = fn(query, self.index_for(freelancer_id), k=want * 6, requirements=requirements)
        seen, out = set(), []
        for h in hits:  # one hit per evidence item
            if h["evidence_id"] not in seen:
                seen.add(h["evidence_id"])
                out.append(h)
        return out[:want]
