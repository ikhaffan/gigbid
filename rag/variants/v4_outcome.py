"""V4: V3 plus a boost for evidence from proposals that won or got replies."""
from rag.pipeline import run

FLAGS = dict(decompose=True, hybrid=True, rerank=True, outcome=True)


def retrieve(query, index, k=5, requirements=None):
    return run(query, index, k, requirements, **FLAGS)
