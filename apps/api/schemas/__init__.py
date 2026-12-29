"""Request and response models. The TypeScript client is generated from these."""
from typing import Any, Literal

from pydantic import BaseModel, Field


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=200)


class Session(BaseModel):
    token: str


class Search(BaseModel):
    query: str = Field(default="", max_length=200)
    category: Literal["ai", "web", "data"] | None = None


class Settings(BaseModel):
    hourly_rate: float = Field(ge=1, le=1000)
    minimum_budget: float = Field(ge=0, le=1_000_000)
    weekly_connects: int = Field(ge=0, le=1000)
    searches: list[Search] = Field(max_length=10)
    autonomy: Literal["ask_all", "auto_skip"] = "auto_skip"
    experiment: bool = False


class Onboarding(BaseModel):
    persona: Literal["ai_engineer", "web_developer", "data_analyst", "own"]
    display_name: str | None = Field(default=None, max_length=100)
    skills: list[str] = Field(default_factory=list, max_length=60)
    settings: Settings


class Me(BaseModel):
    email: str
    onboarded: bool
    profile: dict[str, Any] | None
    settings: Settings | None
    marketplace_mode: str
    model_profile: str


class JobCard(BaseModel):
    id: int
    title: str
    category: str
    budget_min: float | None
    budget_max: float | None
    status: str
    fit: float | None
    risk: float | None
    flags: list[str]
    action: str | None
    reason: str | None
    price: float | None
    connects: int | None
    strategy: str | None
    run_id: str | None
    updated: float


class JobDetail(JobCard):
    job: dict[str, Any]
    state: dict[str, Any]
    approval_id: int | None


class Approval(BaseModel):
    id: int
    run_id: str
    kind: str
    ref: str
    payload: dict[str, Any]
    status: str
    created: float


class Decision(BaseModel):
    action: Literal["approve", "edit", "reject"]
    cover_letter: str | None = Field(default=None, max_length=5000)
    screening_answers: list[str] | None = None
    reason: str | None = Field(default=None, max_length=500)


class Paragraph(BaseModel):
    text: str


class Regenerate(BaseModel):
    index: int = Field(ge=0, le=30)
    current: str = Field(max_length=5000)


class Message(BaseModel):
    message_id: int
    sender: str
    text: str
    ts: float


class Thread(BaseModel):
    conversation_id: str
    job_title: str | None
    job_row: int | None
    messages: list[Message]
    approval: Approval | None


class Run(BaseModel):
    id: str
    kind: str
    ref: str
    trace_id: str
    status: str
    tokens: int
    cost: float
    ms: int
    error: str | None
    created: float


class RunEvent(BaseModel):
    id: int
    node: str
    data: dict[str, Any]
    ts: float


class RunDetail(Run):
    events: list[RunEvent]


class Checkpoint(BaseModel):
    checkpoint_id: str
    next: list[str]
    created: str | None


class Health(BaseModel):
    marketplace_up: bool
    detail: str
    queued: int
    connects: int | None


class MemoryItem(BaseModel):
    namespace: str
    key: str
    value: dict[str, Any]


class PortfolioItem(BaseModel):
    evidence_id: str
    type: str
    title: str
    skills: list[str]
    outcome: str | None = None


class CategoryStats(BaseModel):
    category: str
    bids: int
    replies: int
    hires: int
    connects: int


class Analytics(BaseModel):
    by_category: list[CategoryStats]
    by_strategy: list[CategoryStats]
    by_status: dict[str, int]
    connects_spent: int
    proposals: int
    p50_ms: int
    p95_ms: int
    cost_per_proposal: float
    tokens_per_proposal: float
    rejection_reasons: list[tuple[str, int]]


class Ok(BaseModel):
    ok: bool = True
