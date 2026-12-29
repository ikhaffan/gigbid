"""Retrieval table and ablation: python -m evals.runners.rag_eval [jobs per persona, default 30]

Relevance is judged per project (a project's case study, README, code and review all count as that project).
Jobs come from the holdout half of the dev set. Writes evals/results/rag_table.json and rag_ablation.json.
"""
import math
import sys
import time

from agent.nodes.analyst import analyze
from evals.common import PERSONAS, dev, percentile, save
from rag import embeddings
from rag.pipeline import run
from rag.retriever import VARIANTS, Retriever


def metrics(ranked: list[str], gold: list[str], k5=5, k10=10) -> dict:
    g = set(gold)
    rr = next((1 / (i + 1) for i, p in enumerate(ranked) if p in g), 0.0)
    dcg = sum(1 / math.log2(i + 2) for i, p in enumerate(ranked[:k10]) if p in g)
    return {"recall5": len(g & set(ranked[:k5])) / len(g), "mrr": rr, "ndcg10": dcg / sum(1 / math.log2(i + 2) for i in range(min(len(g), k10)))}


def projects(hits: list[dict]) -> list[str]:
    return list(dict.fromkeys(h["project"] for h in hits))


def mean(rows, key):
    return round(sum(r[key] for r in rows) / len(rows), 4) if rows else None


def summarise(rows):
    return {m: mean(rows, m) for m in ("recall5", "mrr", "ndcg10")} | {"n": len(rows)}


def evaluate(search, cases) -> tuple[list[dict], list[float]]:
    rows, times = [], []
    for job, g in cases:
        spec = analyze(job)
        t = time.perf_counter()
        ranked = projects(search(f"{job['title']}. {job['description']}", g["persona"], spec.requirements))
        times.append(time.perf_counter() - t)
        rows.append({**metrics(ranked, g["evidence_projects"]), "persona": g["persona"], "many": g["n_requirements"] >= 4, "job_id": job["job_id"]})
    return rows, times


def cold_latency(r, cases) -> list[float]:
    """Variants share cached reranker scores, so latency is timed separately with the caches emptied before every job."""
    out = []
    for job, g in cases:
        spec, idx = analyze(job), r._index[g["persona"]]
        embeddings._rr.clear()
        for q in [*spec.requirements, f"{job['title']}. {job['description']}"]:
            embeddings._cache.pop(q, None)
        t = time.perf_counter()
        r.search(f"{job['title']}. {job['description']}", k=5, freelancer_id=g["persona"], requirements=spec.requirements)
        out.append(time.perf_counter() - t)
        assert idx is r._index[g["persona"]]
    return out


def main(n: int = 30) -> None:
    cases = [(j, g) for p in PERSONAS for j, g in dev("holdout", persona=p, n=n, where=lambda g: g["kind"] == "fit" and g["evidence_projects"])]
    base = Retriever()
    for p in PERSONAS:
        base.index_for(p)
    table, detail = [], {}
    for v in VARIANTS:
        r = Retriever(variant=v)
        r._index = base._index
        rows, times = evaluate(lambda q, p, reqs: r.search(q, k=20, freelancer_id=p, requirements=reqs), cases)
        detail[v] = rows
        times = cold_latency(r, cases[::max(1, len(cases) // 6)])
        table.append({"variant": v, **summarise(rows), "p50_ms": round(percentile(times, .5) * 1000), "p95_ms": round(percentile(times, .95) * 1000),
                      "by_persona": {p: summarise([x for x in rows if x["persona"] == p]) for p in PERSONAS},
                      "four_or_more_requirements": summarise([x for x in rows if x["many"]]), "under_four": summarise([x for x in rows if not x["many"]])})
        print(v, {k: table[-1][k] for k in ("recall5", "mrr", "ndcg10", "p95_ms")}, flush=True)
    best = max(table, key=lambda t: t["ndcg10"])
    v0, v2 = (next(t for t in table if t["variant"] == v)["four_or_more_requirements"]["recall5"] for v in ("v0_naive", "v2_hybrid"))
    save("rag_table", {"split": "holdout", "jobs": len(cases), "table": table, "best_by_ndcg": best["variant"],
                       "hypothesis": {"text": "Decomposition plus hybrid raises Recall@5 by 15 points over V0 on jobs with four or more requirements", "v0": v0, "v2": v2, "difference": round(v2 - v0, 4), "confirmed": v2 - v0 >= .15}})
    full = dict(decompose=True, hybrid=True, rerank=True)
    ab = []
    for name, flags in [("full (V3)", full), *[(f"without {k}", {**full, k: False}) for k in full]]:
        rows, _ = evaluate(lambda q, p, reqs: run(q, base.index_for(p), 60, reqs, **flags), cases)
        ab.append({"pipeline": name, **summarise(rows)})
    save("rag_ablation", {"split": "holdout", "jobs": len(cases), "rows": ab})
    save("rag_detail", detail)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 30)
