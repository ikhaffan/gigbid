"""Portfolio MCP server (A1): read-only evidence search over the freelancer's portfolio.

Run: python -m mcp_servers.portfolio.server            (stdio, for Claude Desktop / Cursor)
     python -m mcp_servers.portfolio.server --http     (streamable HTTP)
"""
import json
import os
import sys
from pathlib import Path
from typing import Annotated

from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from mcp_servers.common import new_server, run
from rag.ingest.loaders import USER_ITEMS, load_items
from rag.retriever import Retriever

mcp = new_server("gigbid-portfolio", "Search a freelancer's own past work for evidence. Cite evidence_id for every claim.")
_R: Retriever | None = None
_stamp: float = 0.0
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


def retriever() -> Retriever:
    """Rebuilt when a portfolio file changes. Embeddings are cached by text, so only new chunks cost anything."""
    global _R, _stamp
    own = os.environ.get("PORTFOLIO_FILE")  # another freelancer can point the server at their own JSON file
    newest = max((f.stat().st_mtime for f in USER_ITEMS.glob("*.json")), default=0.0)
    if _R is None or newest != _stamp:
        _R, _stamp = Retriever(items=load_items(Path(own)) if own else None), newest
    return _R


class EvidenceItem(BaseModel):
    evidence_id: str
    type: str | None
    title: str
    snippet: str
    skills: list[str] = Field(default_factory=list)
    date: str | None = None
    outcome: str | None = None
    project: str | None = None
    client_industry: str | None = None
    source: str | None = None
    similarity: float = 0.0
    score: float


class EvidenceResult(BaseModel):
    requirement: str
    items: list[EvidenceItem]


@mcp.tool(annotations=READ_ONLY)
def search_evidence(
    requirement: Annotated[str, Field(description="A single job requirement, e.g. 'Celery task queues'")],
    k: Annotated[int, Field(ge=1, le=10, description="Max items to return")] = 5,
    freelancer_id: Annotated[str | None, Field(description="Restrict to one freelancer's portfolio")] = None,
    type: Annotated[str | None, Field(description="case_study | repo_readme | past_proposal | review | cv")] = None,
) -> EvidenceResult:
    """Find portfolio evidence (case studies, repos, past proposals) that proves a requirement."""
    hits = retriever().search(requirement, k=k * 4 if type else k, freelancer_id=freelancer_id)
    if type:
        hits = [h for h in hits if h.get("type") == type][:k]
    return EvidenceResult(requirement=requirement, items=[
        EvidenceItem(evidence_id=h["evidence_id"], type=h.get("type"), title=h["title"], snippet=h["text"][:600],
                     skills=h.get("skills") or [], date=h.get("date"), outcome=h.get("outcome"), project=h.get("project"),
                     client_industry=h.get("client_industry"), source=h.get("source"), similarity=h["similarity"], score=h["score"])
        for h in hits])


@mcp.tool(annotations=READ_ONLY)
def get_case_study(id: Annotated[str, Field(description="evidence_id, e.g. 'evidence-001'")]) -> dict:
    """Return one full portfolio item."""
    for it in retriever().items:
        if it["evidence_id"] == id:
            return it
    raise ValueError(f"no portfolio item {id!r}")


@mcp.tool(annotations=READ_ONLY)
def list_skills(freelancer_id: str | None = None) -> list[str]:
    """List every skill that appears in the portfolio, with at least one evidence item."""
    skills = {s for it in retriever().items if not freelancer_id or it.get("freelancer_id") == freelancer_id
              for s in it.get("skills", [])}
    return sorted(skills, key=str.lower)


@mcp.resource("portfolio://case/{id}")
def case_resource(id: str) -> str:
    """Full case study as JSON so a host can load it into context."""
    return json.dumps(get_case_study(id), indent=2)


@mcp.resource("portfolio://proposal/{id}")
def proposal_resource(id: str) -> str:
    """A past proposal (with its outcome) as JSON."""
    item = get_case_study(id)
    if item.get("type") != "past_proposal":
        raise ValueError(f"{id!r} is not a past proposal")
    return json.dumps(item, indent=2)


@mcp.prompt()
def answer_screening_question(question: str, job_title: str) -> str:
    """Answer a client's screening question using only portfolio evidence."""
    return (f"A client posted '{job_title}' and asks: {question}\n"
            "1. Call search_evidence with the key requirement in the question.\n"
            "2. Answer in 3-4 sentences using ONLY returned items; cite each as [evidence_id].\n"
            "3. If nothing supports an answer, say so honestly instead of inventing experience.")


@mcp.prompt()
def draft_cover_letter(job_title: str, requirements: str) -> str:
    """Draft a short, evidence-grounded cover letter."""
    return (f"Write a cover letter (<=200 words) for '{job_title}'. Requirements: {requirements}.\n"
            "Call search_evidence per requirement. Every claim of experience must cite [evidence_id]. "
            "Never claim skills or results the evidence does not show.")


if __name__ == "__main__":
    run(mcp, sys.argv, 8102)
