"""Typed hand-offs between agents (C3). Agents exchange these, never free text."""
from typing import Literal

from pydantic import BaseModel, Field


class JobSpec(BaseModel):
    job_id: str
    title: str
    deliverables: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    budget_min: float | None = None
    budget_max: float | None = None
    duration_days: int | None = None
    screening_questions: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)  # one retrieval per requirement (V1)
    hidden_needs: list[str] = Field(default_factory=list)


class RiskReport(BaseModel):
    score: float = Field(ge=0, le=1)
    flags: list[str] = Field(default_factory=list)
    explanation: str
    injection_detected: bool = False


class FitReport(BaseModel):
    score: float = Field(ge=0, le=1)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    matrix: list[dict] = Field(default_factory=list)  # requirement -> evidence ids, shown in the UI


class Intent(BaseModel):
    kind: Literal["question", "negotiation", "interview", "scam", "closing"]
    reason: str


class BidDecision(BaseModel):
    action: Literal["bid", "skip", "watch"]
    reason: str


class PriceQuote(BaseModel):
    amount: float
    currency: str = "USD"
    connects_cost: int = 0
    rationale: str
    worth_connects: bool = True


class Claim(BaseModel):
    text: str
    label: Literal["supported", "partly_supported", "unsupported"]
    evidence_ids: list[str] = Field(default_factory=list)
    score: float = 0.0


class ProposalDraft(BaseModel):
    job_id: str
    cover_letter: str
    screening_answers: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    status: str = "pending_review"


class Critique(BaseModel):
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    revision: int = 0


class ComplianceVerdict(BaseModel):
    allowed: bool
    violations: list[str] = Field(default_factory=list)
    cleaned_text: str | None = None
    cleaned_answers: list[str] = Field(default_factory=list)
