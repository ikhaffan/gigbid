"""Conversation graph (C1): one thread per client conversation, run once per new client message.

classify -> gather (evidence or calendar slots) -> draft -> check -> approval (interrupt) -> send
"""
import time

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agent.graphs.bid_graph import Deps, entry
from agent.handoffs import Intent
from agent.nodes import client_liaison, compliance
from agent.state import ConversationState
from rag.verify import remove_unsupported, verify_claims


def build_conversation_graph(deps: Deps, checkpointer=None, workspace=None):
    now = time.perf_counter

    async def ws(tool, **args):
        if workspace:
            return await workspace(tool, **args)
        from agent.mcp_client import call

        return await call("client_liaison", tool, **args)

    async def classify(state: ConversationState):
        t = now()
        i = client_liaison.classify(state["message"]["text"])
        return {"intent": i.model_dump(), "evidence": [], "slots": [], "status": "running", **entry("classify", t, intent=i.kind, reason=i.reason)}

    async def gather(state: ConversationState):
        t, kind = now(), state["intent"]["kind"]
        if kind == "interview":
            slots = await ws("find_free_slots", days=5)
            return {"slots": slots, **entry("gather", t, tool="find_free_slots", found=len(slots))}
        if kind == "question":
            hits = deps.portfolio().search(state["message"]["text"], k=3, freelancer_id=state["freelancer"]["freelancer_id"])
            hits = await hits if hasattr(hits, "__await__") else hits
            hits = sorted(hits, key=lambda h: h.get("type") != "case_study")
            return {"evidence": hits, **entry("gather", t, tool="search_evidence", evidence=[h["evidence_id"] for h in hits])}
        return entry("gather", t, skipped=True)

    async def draft(state: ConversationState):
        t = now()
        text, res = await client_liaison.draft_reply(Intent(**state["intent"]), state["message"]["text"], state["evidence"], state["slots"],
                                                     state["freelancer"].get("minimum_project_budget_usd", 0), state.get("bid_amount"))
        return {"reply": text, **entry("draft", t, res)}

    async def check(state: ConversationState):
        t, text = now(), state["reply"]
        if state["intent"]["kind"] == "question":
            text = remove_unsupported(text, verify_claims(text, state["evidence"])) or "Let me check my past work and come back to you with specifics."
        text, violations = compliance.clean(text)
        return {"reply": text, "violations": violations, "status": "awaiting_approval", **entry("check", t, violations=violations)}

    async def approval(state: ConversationState):
        d = interrupt({"kind": "message", "conversation_id": state["conversation_id"], "client_message": state["message"], "intent": state["intent"],
                       "reply": state["reply"], "evidence": state["evidence"], "slots": state["slots"], "violations": state["violations"]})
        t, action = now(), d.get("action")
        if action == "reject":
            return {"status": "rejected", "approval": {"action": "reject", "reason": d.get("reason", "")}, **entry("approval", t, action="reject")}
        if action not in ("approve", "edit"):
            return {"status": "needs_attention", "errors": [f"unknown approval action {action!r}"], **entry("approval", t, action=str(action))}
        upd = {"status": "approved", "approval": {"action": action}, **entry("approval", t, action=action)}
        if action == "edit":
            text, violations = compliance.clean(d["cover_letter"])
            if not text:
                return {**upd, "status": "blocked", "violations": violations}
            upd |= {"reply": text, "violations": violations, "approval": {"action": "edit", "original": state["reply"]}}
        return upd

    async def send(state: ConversationState):
        t, key = now(), f"{state['conversation_id']}:{state['message']['message_id']}"  # one reply per client message
        if state["slots"]:
            await ws("create_interview_hold", start=state["slots"][0]["start"], title=f"Interview {state['conversation_id']}", idempotency_key=key)
        res = await deps.port("client_liaison").send_message(state["conversation_id"], state["reply"], key)
        return {"status": "sent", "outcome": res, **entry("send", t, tool="send_message", result=res)}

    g = StateGraph(ConversationState)
    for name, fn in [("classify", classify), ("gather", gather), ("draft", draft), ("check", check), ("approval", approval), ("send", send)]:
        g.add_node(name, fn)
    for a, b in [(START, "classify"), ("classify", "gather"), ("gather", "draft"), ("draft", "check"), ("check", "approval"), ("send", END)]:
        g.add_edge(a, b)
    g.add_conditional_edges("approval", lambda s: "send" if s["status"] == "approved" else END, ["send", END])
    return g.compile(checkpointer=checkpointer)
