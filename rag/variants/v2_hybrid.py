"""V2: V1 plus BM25 with reciprocal rank fusion, so exact tool names ("Celery", "dbt") survive."""
from rag.pipeline import run

FLAGS = dict(decompose=True, hybrid=True)


def retrieve(query, index, k=5, requirements=None):
    return run(query, index, k, requirements, **FLAGS)
