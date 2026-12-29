"""V1: V0 with one retrieval per extracted requirement, then rank fusion."""
from rag.pipeline import run

FLAGS = dict(decompose=True)


def retrieve(query, index, k=5, requirements=None):
    return run(query, index, k, requirements, **FLAGS)
