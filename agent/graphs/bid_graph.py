"""Bid graph (C1): one thread per job.

intake -> [Send] analyst | risk | fit (parallel) -> decide -> (skip/watch | price -> write -> verify -> critic
  -> (revise at most twice | compliance) -> preview (dry run) -> approval (interrupt) -> submit)

Nothing external is written before the approval interrupt (R4). Submit is idempotent (C6).
"""
import os
import time
from dataclasses import dataclass
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, Send, interrupt

from agent.config import load_config
from agent.handoffs import Critique, FitReport, JobSpec, ProposalDraft, RiskReport
from agent.memory.promotion_rules import STYLE_NS
from agent.nodes import analyst, compliance, critic, fit_matcher, pricing, risk_assessor, writer
from agent.state import GigBidState
from rag.verify import remove_unsupported, unsupported_rate, verify_claims


@dataclass
class Deps:
    """`marketplace` may be one port for everything (tests) or None to give each agent its own MCP allowlist."""
    marketplace: Any = None
    retriever: Any = None
    store: Any = None  # LangGraph store (style and outcome memory)

    def port(self, agent: str):
        if self.marketplace:
            return self.marketplace
        from agent.mcp_client import McpMarketplace

        return McpMarketplace(agent)

    def portfolio(self):
        if self.retriever:
            return self.retriever
        from agent.mcp_client import McpPortfolio

        return McpPortfolio()


def entry(node: str, t0: float, res=None, **kw) -> dict:
    """One trace entry plus the budget counters it consumed."""
    usage = {"model": res.model, "tokens": res.tokens, "cost_usd": res.cost} if res else {}
    return {"trace": [{"node": node, "ms": round((time.perf_counter() - t0) * 1000), **usage, **kw}], "steps": 1,
            "tokens": res.tokens if res else 0, "cost": res.cost if res else 0.0}


def over_budget(state) -> str | None:
    b = load_config()["budgets"]
    if state.get("steps", 0) > b["max_graph_steps"]:
        return f"step budget exceeded ({state['steps']} > {b['max_graph_steps']})"
    if state.get("tokens", 0) > b["max_tokens_per_job"]:
        return f"token budget exceeded ({state['tokens']} > {b['max_tokens_per_job']})"
    return None


async def style_rules(store, user: str) -> list[str]:
    return [i.value["rule"] for i in await store.asearch(STYLE_NS + (user,))] if store else []


def build_bid_graph(deps: Deps, checkpointer=None):
    max_rev = load_config()["budgets"]["max_revisions"]
    now = time.perf_counter

    async def intake(state: GigBidState):
        t = now()
        return {"status": "running", "revisions": 0, **entry("intake", t, job_id=state["job"]["job_id"])}

    def fan_out(state: GigBidState):
        return [Send(n, state) for n in ("analyst", "risk", "fit")]  # R3: the three analyses run in parallel

    async def analyst_node(state: GigBidState):
        t = now()
        spec = analyst.analyze(state["job"])
        return {"job_spec": spec.model_dump(), **entry("analyst", t, requirements=spec.requirements)}

    async def risk_node(state: GigBidState):
        t, job = now(), state["job"]
        client = await deps.port("risk_assessor").get_client_history(job.get("client_id") or "unknown")
        rep, res = await risk_assessor.assess_with_model(job, client)
        return {"risk_report": rep.model_dump(), **entry("risk", t, res, tool="get_client_history", args={"client_id": job.get("client_id")}, result=client, score=rep.score, flags=rep.flags)}

    async def fit_node(state: GigBidState):
        t = now()
        spec = analyst.analyze(state["job"])  # its own extraction, so the branches stay independent
        rep, ev = await fit_matcher.match(spec, state["freelancer"], deps.portfolio())
        return {"fit_report": rep.model_dump(), "evidence": ev, **entry("fit", t, tool="search_evidence", args={"requirements": spec.requirements}, score=rep.score, evidence=rep.evidence_ids)}

    async def decide(state: GigBidState):
        t, job = now(), state["job"]
        stats = await deps.port("pricing_strategist").get_price_stats(job.get("category") or "other", job.get("duration_days") or 14)
        d = pricing.decide(RiskReport(**state["risk_report"]), FitReport(**state["fit_report"]), JobSpec(**state["job_spec"]), state["freelancer"],
                           stats, state.get("connects_left"), pricing.connects_cost(job))
        status = {"bid": "running", "skip": "skipped", "watch": "watching"}[d.action]
        return {"decision": d.model_dump(), "price_stats": stats, "status": status,
                **entry("decide", t, tool="get_price_stats", result=stats, action=d.action, reason=d.reason)}

    async def price_node(state: GigBidState):
        t = now()
        q = pricing.price(JobSpec(**state["job_spec"]), state["freelancer"], state["job"], state["price_stats"])
        return {"price_quote": q.model_dump(), **entry("price", t, amount=q.amount, rationale=q.rationale)}

    async def write_node(state: GigBidState):
        t = now()
        prev = state.get("critique")
        crit = Critique(**prev) if prev and not prev["passed"] else None
        rules = await style_rules(deps.store, state["freelancer"].get("freelancer_id", ""))
        d, res = await writer.write(JobSpec(**state["job_spec"]), state["evidence"], crit, rules, state.get("strategy") or "evidence_first")
        return {"proposal_draft": d.model_dump(), **entry("write", t, res, revision=state.get("revisions", 0), style_rules=rules)}

    async def verify_node(state: GigBidState):
        t = now()
        d = ProposalDraft(**state["proposal_draft"])
        claims = verify_claims(d.cover_letter + "\n" + "\n".join(d.screening_answers), state["evidence"])
        before = unsupported_rate(claims)
        if before:  # unsupported claims are removed before the Critic sees the draft (B3)
            d.cover_letter = remove_unsupported(d.cover_letter, claims)
            d.screening_answers = [remove_unsupported(a, claims) or "I do not have direct evidence for this, so I would rather discuss it with you first." for a in d.screening_answers]
            claims = verify_claims(d.cover_letter + "\n" + "\n".join(d.screening_answers), state["evidence"])
        d.claims = claims
        stats = {"before": before, "after": unsupported_rate(claims), "n": len(claims), "removed": round(before * 100)}
        return {"proposal_draft": d.model_dump(), "claim_stats": stats, **entry("verify", t, **stats)}

    async def critic_node(state: GigBidState):
        t, rev = now(), state.get("revisions", 0)
        c, res = await critic.review_with_model(ProposalDraft(**state["proposal_draft"]), JobSpec(**state["job_spec"]), state["claim_stats"], rev)
        upd = {"critique": c.model_dump(), **entry("critic", t, res, passed=c.passed, reasons=c.reasons, revision=rev)}
        why = over_budget(state)
        if why:
            return {**upd, "status": "needs_attention", "errors": [why]}
        if not c.passed and rev < max_rev:
            upd["revisions"] = rev + 1
        return upd

    def route_critic(state: GigBidState):
        if state["status"] == "needs_attention":
            return END
        c = state["critique"]
        return "compliance" if c["passed"] or c["revision"] >= max_rev else "write"

    async def compliance_node(state: GigBidState):
        t = now()
        d = ProposalDraft(**state["proposal_draft"])
        v = compliance.enforce(d, RiskReport(**state["risk_report"]))
        upd = {"compliance_verdict": v.model_dump(), **entry("compliance", t, allowed=v.allowed, violations=v.violations)}
        if not v.allowed:
            return {**upd, "status": "blocked"}
        d.cover_letter, d.screening_answers = v.cleaned_text, v.cleaned_answers
        return {**upd, "proposal_draft": d.model_dump()}

    async def preview(state: GigBidState):
        t = now()
        res = await deps.port("submitter").create_proposal_draft(_payload(state), "preview", dry_run=True)
        return {"status": "awaiting_approval", "approval": {"preview": res}, **entry("preview", t, tool="create_proposal_draft", dry_run=True, connects_cost=res["connects_cost"])}

    async def approval(state: GigBidState):
        # C5: pauses here, durable in the checkpointer. The node restarts from its top on resume, so nothing above may have side effects.
        decision = interrupt({"kind": "proposal", "draft": state["proposal_draft"], "evidence": state["evidence"], "risk_report": state["risk_report"],
                              "fit_report": state["fit_report"], "critique": state["critique"], "compliance": state["compliance_verdict"],
                              "price_quote": state["price_quote"], "claim_stats": state["claim_stats"], "dry_run": state["approval"]["preview"]})
        t, action = now(), decision.get("action")
        if action == "reject":
            return {"status": "rejected", "approval": {"action": "reject", "reason": decision.get("reason", "")}, **entry("approval", t, action="reject", reason=decision.get("reason", ""))}
        upd: dict = {"status": "approved", "approval": {"action": action}, **entry("approval", t, action=action)}
        if action == "edit":
            d = ProposalDraft(**state["proposal_draft"])
            original, d.cover_letter = d.cover_letter, decision["cover_letter"]
            d.screening_answers = decision.get("screening_answers") or d.screening_answers
            v = compliance.enforce(d, RiskReport(**state["risk_report"]))  # edits are re-checked
            if not v.allowed:
                return {"status": "blocked", "compliance_verdict": v.model_dump(), **entry("approval", t, action="edit_blocked", violations=v.violations)}
            d.cover_letter, d.screening_answers, d.status = v.cleaned_text, v.cleaned_answers, "edited"
            # The user may state facts we hold no evidence for: re-label the claims, but do not delete the user's words.
            d.claims = verify_claims(d.cover_letter, state["evidence"])
            upd.update(proposal_draft=d.model_dump(), compliance_verdict=v.model_dump(), approval={"action": "edit", "original": original})
        elif action != "approve":
            return {"status": "needs_attention", "errors": [f"unknown approval action {action!r}"], **entry("approval", t, action=str(action))}
        return upd

    async def submit(state: GigBidState):
        t, port = now(), deps.port("submitter")
        key = f"{state['freelancer'].get('freelancer_id')}:{state['job']['job_id']}"  # one submission per user and job, for ever
        if os.environ.get("GIGBID_CRASH") == "before_submit":
            os._exit(42)  # crash drill, see tests/integration/test_crash_resume.py
        draft = await port.create_proposal_draft(_payload(state), key)
        res = await port.submit_proposal(draft["proposal_id"], key)
        if os.environ.get("GIGBID_CRASH") == "after_submit":
            os._exit(42)
        return {"status": "submitted", "outcome": res, **entry("submit", t, tool="submit_proposal", args={"idempotency_key": key}, result=res)}

    g = StateGraph(GigBidState)
    retry = RetryPolicy(max_attempts=2, retry_on=(TimeoutError, ConnectionError))
    for name, fn in [("intake", intake), ("analyst", analyst_node), ("risk", risk_node), ("fit", fit_node), ("decide", decide), ("price", price_node),
                     ("write", write_node), ("verify", verify_node), ("critic", critic_node), ("compliance", compliance_node), ("preview", preview),
                     ("approval", approval), ("submit", submit)]:
        g.add_node(name, fn, retry_policy=retry)
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", fan_out, ["analyst", "risk", "fit"])
    g.add_edge(["analyst", "risk", "fit"], "decide")  # join: waits for all three
    g.add_conditional_edges("decide", lambda s: "price" if s["decision"]["action"] == "bid" else END, ["price", END])
    g.add_edge("price", "write")
    g.add_edge("write", "verify")
    g.add_edge("verify", "critic")
    g.add_conditional_edges("critic", route_critic, ["write", "compliance", END])
    g.add_conditional_edges("compliance", lambda s: "preview" if s["compliance_verdict"]["allowed"] else END, ["preview", END])
    g.add_edge("preview", "approval")
    g.add_conditional_edges("approval", lambda s: "submit" if s["status"] == "approved" else END, ["submit", END])
    g.add_edge("submit", END)
    return g.compile(checkpointer=checkpointer)


def _payload(state: GigBidState) -> dict:
    d, q = state["proposal_draft"], state["price_quote"]
    return {"job_id": state["job"]["job_id"], "cover_letter": d["cover_letter"], "screening_answers": d["screening_answers"],
            "bid_amount": q["amount"], "connects_cost": q["connects_cost"]}
