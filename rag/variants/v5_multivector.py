"""V5: V2 with case study, README, code and review chunks of one project pooled into a project score."""
from rag.pipeline import run

FLAGS = dict(decompose=True, hybrid=True, multivector=True)


def retrieve(query, index, k=5, requirements=None):
    return run(query, index, k, requirements, **FLAGS)
