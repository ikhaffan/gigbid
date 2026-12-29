"""Runs the graphs on behalf of users. Used by the worker; the API only reads state through it."""
import difflib
import hashlib
import time
import uuid

from langgraph.types import Command
from sqlalchemy import func, insert, select, update

from agent import mcp_client, tracing
from agent.config import load_config
from agent.graphs.bid_graph import Deps, build_bid_graph
from agent.graphs.conversation_graph import build_conversation_graph
from agent.guardrails import mask
from agent.marketplace_port import MarketplaceUnavailable
from agent.memory.promotion_rules import label_edit, promote_outcome, promote_style
from agent.nodes.scout import scout
from apps.api import db

SNAPSHOT = ("job_spec", "risk_report", "fit_report", "decision", "evidence", "price_quote", "proposal_draft", "claim_stats", "critique", "compliance_verdict", "approval", "outcome", "errors")
STAGE = {"viewed": 1, "replied": 2, "interview": 3, "hired": 4, "lost": 5}


class Engine:
    def __init__(self, checkpointer, store, deps: Deps | None = None):
        self.store = store
        self.deps = deps or Deps(store=store)
        self.graphs = {"bid": build_bid_graph(self.deps, checkpointer), "message": build_conversation_graph(self.deps, checkpointer)}

    def _as(self, user: dict, trace: str = ""):
        mcp_client.current_user.set(user["profile"]["freelancer_id"])
        mcp_client.current_trace.set(trace)

    # ------------------------------------------------------------ tasks
    async def handle(self, t: dict) -> None:
        user = db.one(select(db.users).where(db.users.c.id == t["user_id"]))
        await getattr(self, "do_" + t["kind"])(user, t["payload"])

    async def do_scout(self, user, p) -> None:
        self._as(user)
        known = {r["fingerprint"] for r in db.rows(select(db.jobs.c.fingerprint).where(db.jobs.c.user_id == user["id"]))}
        for job in await scout(self.deps.port("scout"), user["settings"]["searches"], known):
            fp, now = job.pop("_fingerprint"), time.time()
            strategy = "evidence_first"
            if user["settings"].get("experiment"):  # extension X2: a stable 50/50 split by job id
                strategy = ["evidence_first", "plan_first"][int(hashlib.md5(job["job_id"].encode()).hexdigest(), 16) % 2]
            with db.engine().begin() as c:  # the job row and its analysis task commit together
                if c.execute(select(db.jobs.c.id).where(db.jobs.c.user_id == user["id"], db.jobs.c.fingerprint == fp)).first():
                    continue
                rid = c.execute(insert(db.jobs).values(user_id=user["id"], job_id=job["job_id"], fingerprint=fp, job=job, status="queued", strategy=strategy,
                                                       flags=[], state={}, created=now, updated=now)).inserted_primary_key[0]
                db.enqueue(user["id"], "analyze", f"analyze:{rid}:1", {"row": rid, "n": 1}, c)

    async def do_analyze(self, user, p) -> None:
        row = db.one(select(db.jobs).where(db.jobs.c.id == p["row"], db.jobs.c.user_id == user["id"]))
        run_id = f"bid-{user['id']}-{row['id']}-{p['n']}"
        week = db.one(select(func.sum(db.jobs.c.connects).label("s")).where(db.jobs.c.user_id == user["id"], db.jobs.c.proposal_id.is_not(None), db.jobs.c.updated > time.time() - 7 * 86400))["s"] or 0
        db.run(update(db.jobs).where(db.jobs.c.id == row["id"]).values(status="analyzing", run_id=run_id))
        await self._run(user, "bid", run_id, str(row["id"]), {"job": row["job"], "freelancer": user["profile"], "strategy": row["strategy"],
                        "connects_left": user["settings"]["weekly_connects"] - week, "trace": [], "errors": [], "steps": 0, "tokens": 0, "cost": 0.0})

    async def do_reply(self, user, p) -> None:
        m = db.one(select(db.messages).where(db.messages.c.user_id == user["id"], db.messages.c.message_id == p["message_id"]))
        job = db.one(select(db.jobs).where(db.jobs.c.user_id == user["id"], db.jobs.c.proposal_id == int(m["conversation_id"].split("-")[-1])))
        await self._run(user, "message", f"msg-{user['id']}-{m['message_id']}", m["conversation_id"], {
            "conversation_id": m["conversation_id"], "freelancer": user["profile"], "bid_amount": job["price"] if job else None,
            "message": {"message_id": m["message_id"], "text": m["text"]}, "trace": [], "errors": [], "steps": 0, "tokens": 0, "cost": 0.0})

    async def do_resume(self, user, p) -> None:
        a = db.one(select(db.approvals).where(db.approvals.c.id == p["approval_id"], db.approvals.c.user_id == user["id"]))
        await self._run(user, a["kind"], a["run_id"], a["ref"], Command(resume=a["decision"]), resume=True)
        if a["decision"].get("action") == "edit" and a["kind"] == "proposal":
            original, edited = a["payload"]["draft"]["cover_letter"], a["decision"]["cover_letter"]
            if not db.one(select(db.edits.c.id).where(db.edits.c.run_id == a["run_id"])):
                diff = "\n".join(difflib.unified_diff(original.splitlines(), edited.splitlines(), "draft", "edited", lineterm="", n=0))
                db.run(insert(db.edits).values(user_id=user["id"], run_id=a["run_id"], labels=label_edit(original, edited), diff=mask(diff), ts=time.time()))
            await promote_style(self.store, user["profile"]["freelancer_id"], [e["labels"] for e in db.rows(select(db.edits).where(db.edits.c.user_id == user["id"]).order_by(db.edits.c.id))])

    async def do_replay(self, user, p) -> None:
        r = db.one(select(db.runs).where(db.runs.c.id == p["run_id"], db.runs.c.user_id == user["id"]))
        db.run(update(db.approvals).where(db.approvals.c.run_id == r["id"], db.approvals.c.status == "pending").values(status="superseded"))
        await self._run(user, r["kind"], r["id"], r["ref"], None, checkpoint=p["checkpoint_id"])

    async def do_sync(self, user, p) -> None:
        """Pull marketplace events and client messages. The cursor moves only after the rows are stored."""
        self._as(user)
        port, cur = self.deps.port("sync"), dict(user["cursors"] or {"event": 0, "message": 0})
        for e in await port.list_events(cur["event"]):
            job = db.one(select(db.jobs).where(db.jobs.c.user_id == user["id"], db.jobs.c.proposal_id == e["proposal_id"]))
            if job and STAGE.get(e["type"], 0) > STAGE.get(job["status"], 0):
                db.run(update(db.jobs).where(db.jobs.c.id == job["id"]).values(status=e["type"], updated=time.time()))
                await promote_outcome(self.store, user["profile"]["freelancer_id"], job["job"].get("category", "other"), e["type"])
            cur["event"] = e["event_id"]
        for m in await port.list_messages(None, cur["message"]):
            with db.engine().begin() as c:
                if not c.execute(select(db.messages.c.id).where(db.messages.c.user_id == user["id"], db.messages.c.message_id == m["message_id"])).first():
                    c.execute(insert(db.messages).values(user_id=user["id"], **m))
                    if m["sender"] == "client":
                        db.enqueue(user["id"], "reply", f"reply:{user['id']}:{m['message_id']}", {"message_id": m["message_id"]}, c)
            cur["message"] = m["message_id"]
        if cur != user["cursors"]:
            db.run(update(db.users).where(db.users.c.id == user["id"]).values(cursors=cur))

    # ------------------------------------------------------------ graph execution
    async def _run(self, user, kind, run_id, ref, payload, resume=False, checkpoint=None) -> None:
        kind = "bid" if kind == "proposal" else kind
        r = db.one(select(db.runs).where(db.runs.c.id == run_id))
        trace = r["trace_id"] if r else uuid.uuid4().hex
        if not r:
            db.run(insert(db.runs).values(id=run_id, user_id=user["id"], kind=kind, ref=ref, trace_id=trace, status="running", tokens=0, cost=0, ms=0, created=time.time()))
        self._as(user, trace)
        g, cfg = self.graphs[kind], {"configurable": {"thread_id": run_id}, "recursion_limit": 60}
        if checkpoint:
            cfg["configurable"]["checkpoint_id"] = checkpoint
        else:
            snap = await g.aget_state(cfg)
            waiting = snap.next == ("approval",)
            if resume and not waiting:
                payload = None  # the crash happened after the decision was recorded: continue, do not decide again
            elif not resume and snap.next:
                payload = None  # half-finished analysis: continue from the last checkpoint
            if payload is None and (not snap.next or (waiting and not resume)):
                return await self._save(user, kind, run_id, ref, snap, 0)  # nothing left to run, only our own tables to bring up to date
        db.run(update(db.runs).where(db.runs.c.id == run_id).values(status="running", error=None))
        t = time.perf_counter()
        try:
            with tracing.span(f"{kind}_graph", trace, run_id=run_id):
                async for upd in g.astream(payload, cfg, stream_mode="updates", durability="sync"):
                    for node, out in upd.items():
                        for e in (out or {}).get("trace", []) if isinstance(out, dict) else []:
                            tracing.event(node, trace, e)
                            db.run(insert(db.run_events).values(run_id=run_id, node=node, data=mask(e), ts=time.time()))
        except MarketplaceUnavailable as e:
            db.run(update(db.runs).where(db.runs.c.id == run_id).values(status="queued", error=str(e)))
            if kind == "bid" and not resume:
                db.run(update(db.jobs).where(db.jobs.c.id == int(ref)).values(status="queued"))
            raise
        cfg["configurable"].pop("checkpoint_id", None)
        await self._save(user, kind, run_id, ref, await g.aget_state(cfg), round((time.perf_counter() - t) * 1000))

    async def _save(self, user, kind, run_id, ref, snap, ms) -> None:
        v, now = snap.values, time.time()
        status = v.get("status", "needs_attention")
        db.run(update(db.runs).where(db.runs.c.id == run_id).values(status=status, tokens=v.get("tokens", 0), cost=v.get("cost", 0.0), ms=db.runs.c.ms + ms, error="; ".join(v.get("errors", [])) or None))
        if snap.interrupts and not db.one(select(db.approvals.c.id).where(db.approvals.c.run_id == run_id, db.approvals.c.status == "pending")):
            p = snap.interrupts[0].value
            db.run(insert(db.approvals).values(user_id=user["id"], run_id=run_id, kind=p["kind"], ref=ref, payload=p, status="pending", created=now))
        if kind != "bid":
            return
        job = db.one(select(db.jobs).where(db.jobs.c.id == int(ref)))
        if job["proposal_id"]:
            return  # already submitted: marketplace events own the status from here on
        if status == "skipped" and user["settings"].get("autonomy") == "ask_all" and not (v.get("risk_report") or {}).get("injection_detected"):
            status = "skip_suggested"
        q, pid = v.get("price_quote") or {}, (v.get("outcome") or {}).get("proposal_id")
        db.run(update(db.jobs).where(db.jobs.c.id == job["id"]).values(
            status=status, fit=(v.get("fit_report") or {}).get("score"), risk=(v.get("risk_report") or {}).get("score"), flags=(v.get("risk_report") or {}).get("flags", []),
            action=(v.get("decision") or {}).get("action"), reason=(v.get("decision") or {}).get("reason"), price=q.get("amount"), connects=q.get("connects_cost"),
            proposal_id=pid, state={k: v[k] for k in SNAPSHOT if k in v}, updated=now))
        if pid:
            await promote_outcome(self.store, user["profile"]["freelancer_id"], job["job"].get("category", "other"), "submitted")


def due(user: dict, last: dict) -> list[tuple[str, dict]]:
    """Periodic work for one user. Live mode polls far less often (docs/RUNBOOK.md)."""
    cfg, now, out = load_config(), time.time(), []
    every = 60 * cfg["scout"]["every_minutes"].get(cfg["marketplace"]["mode"], 60)
    for kind, gap in (("scout", every), ("sync", 3 if cfg["marketplace"]["mode"] != "upwork_live" else 900)):
        if now - last.get((user["id"], kind), 0) >= gap:
            last[(user["id"], kind)] = now
            out.append((kind, {}))
    return out
