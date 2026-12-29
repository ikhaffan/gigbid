"""V0 baseline: dense top-k cosine on the whole job post."""
from rag.pipeline import run

FLAGS = dict()


def retrieve(query, index, k=5, requirements=None):
    return run(query, index, k, requirements, **FLAGS)
