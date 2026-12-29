"""Shared retrieval steps. Each file in rag/variants/ is one setting of these switches, so ablation is a config change."""
import numpy as np

from rag.embeddings import embed, rerank_scores, tokens

OUTCOME_BOOST = {"won": 0.35, "replied": 0.2, "ignored": -0.35}


def _rrf(rankings: list[np.ndarray], n: int, c: int = 60) -> np.ndarray:
    s = np.zeros(n)
    for order in rankings:
        s[order] += 1.0 / (c + 1 + np.arange(len(order)))
    return s


def search_one(query: str, index, pool: int, *, hybrid=False, rerank=False, outcome=False, multivector=False, graph=False) -> list[dict]:
    if not index.chunks:
        return []
    dense = index.vectors @ embed(query)
    score = dense
    if hybrid:
        sparse = index.bm25.get_scores(tokens(query) or ["_"])
        rankings = [np.argsort(-dense), np.argsort(-sparse)[: int((sparse > 0).sum())]]
        if graph:
            hit = {i for node, ids in index.graph.items() if node in query.lower() for i in ids}
            if hit:
                ids = np.array(sorted(hit))
                rankings.append(ids[np.argsort(-dense[ids])])
        score = _rrf(rankings, len(dense))
    top = np.argsort(-score)[:pool]
    out = [{**index.chunks[i], "score": float(score[i]), "similarity": float(dense[i])} for i in top]
    if rerank:
        for h, s in zip(out, rerank_scores(query, [h["text"] for h in out])):
            h["score"] = float(1 / (1 + np.exp(-s)))
    if outcome:
        for h in out:
            h["score"] *= 1 + OUTCOME_BOOST.get(h.get("outcome"), 0.0)
    if multivector:  # README, code, review and case chunks of a project support each other
        by: dict[str, float] = {}
        for h in sorted(out, key=lambda h: -h["score"]):
            by[h["project"]] = by.get(h["project"], 0.0) + h["score"] * (1.0 if h["project"] not in by else 0.3)
        for h in out:
            h["score"] = by[h["project"]] + 1e-6 * h["score"]
    return sorted(out, key=lambda h: -h["score"])


def run(query: str, index, k: int, requirements: list[str] | None = None, *, decompose=False, corrective=False, pool: int = 20, **flags) -> list[dict]:
    queries = requirements if decompose and requirements else [query]
    fused: dict[str, dict] = {}
    for q in queries:
        hits = search_one(q, index, pool, **flags)
        if corrective:  # V8: grade the evidence, re-query once, and claim nothing when it is still weak
            if hits and max(h["similarity"] for h in hits) < 0.62:
                hits = search_one(f"project where I delivered {q}", index, pool, **flags)
            hits = [h for h in hits if h["similarity"] >= 0.55]
        for r, h in enumerate(hits):
            cur = fused.setdefault(h["chunk_id"], {**h, "score": 0.0, "matched_requirement": q, "_best": -1})
            cur["score"] += h["score"] if len(queries) == 1 else 1.0 / (10 + r)
            if h["similarity"] > cur["_best"]:
                cur.update(_best=h["similarity"], matched_requirement=q, similarity=h["similarity"])
    return [{a: b for a, b in h.items() if a != "_best"} for h in sorted(fused.values(), key=lambda h: -h["score"])[:k]]
