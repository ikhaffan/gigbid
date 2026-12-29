"""V8: V3 plus corrective RAG: grade evidence, re-query once when weak, return nothing when still weak."""
from rag.pipeline import run

FLAGS = dict(decompose=True, hybrid=True, rerank=True, corrective=True)


def retrieve(query, index, k=5, requirements=None):
    return run(query, index, k, requirements, **FLAGS)
