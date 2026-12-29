"""V3: V2 plus a cross-encoder over the fused candidates."""
from rag.pipeline import run

FLAGS = dict(decompose=True, hybrid=True, rerank=True)


def retrieve(query, index, k=5, requirements=None):
    return run(query, index, k, requirements, **FLAGS)
