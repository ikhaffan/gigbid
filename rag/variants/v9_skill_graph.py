"""V9: V2 plus a skill/industry graph as a third ranking ("have I done X for a client in Y?")."""
from rag.pipeline import run

FLAGS = dict(decompose=True, hybrid=True, graph=True)


def retrieve(query, index, k=5, requirements=None):
    return run(query, index, k, requirements, **FLAGS)
