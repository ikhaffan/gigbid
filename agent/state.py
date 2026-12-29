"""C2: state (this job, right now) is separate from the execution trace and long-term memory.

Long-term memory is not here at all: it lives in the LangGraph store and changes only in agent/memory/.
"""
import operator
from typing import Annotated, Any, TypedDict


class GigBidState(TypedDict, total=False):
    # --- state: what this job needs right now ---
    job: dict[str, Any]
    freelancer: dict[str, Any]
    strategy: str                      # writing strategy, set by the A/B experiment (extension X2)
    connects_left: int | None
    job_spec: dict[str, Any]
    risk_report: dict[str, Any]
    fit_report: dict[str, Any]
    price_stats: dict[str, Any]
    decision: dict[str, Any]
    evidence: list[dict[str, Any]]
    price_quote: dict[str, Any]
    proposal_draft: dict[str, Any]
    claim_stats: dict[str, Any]        # unsupported-claim rate before/after verification
    critique: dict[str, Any]
    compliance_verdict: dict[str, Any]
    approval: dict[str, Any]
    outcome: dict[str, Any]
    status: str                        # running|skipped|watching|awaiting_approval|approved|submitted|rejected|blocked|needs_attention
    revisions: int
    # --- budgets: summed across parallel branches ---
    steps: Annotated[int, operator.add]
    tokens: Annotated[int, operator.add]
    cost: Annotated[float, operator.add]
    # --- execution trace: append-only ---
    trace: Annotated[list[dict[str, Any]], operator.add]
    errors: Annotated[list[str], operator.add]


class ConversationState(TypedDict, total=False):
    conversation_id: str
    freelancer: dict[str, Any]
    bid_amount: float | None
    message: dict[str, Any]            # the client message being answered
    intent: dict[str, Any]
    evidence: list[dict[str, Any]]
    slots: list[dict[str, Any]]
    reply: str
    violations: list[str]
    approval: dict[str, Any]
    outcome: dict[str, Any]
    status: str
    steps: Annotated[int, operator.add]
    tokens: Annotated[int, operator.add]
    cost: Annotated[float, operator.add]
    trace: Annotated[list[dict[str, Any]], operator.add]
    errors: Annotated[list[str], operator.add]
