import asyncio
import re
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update

from agent import mcp_client
from agent.nodes.writer import _line
from apps.api import db
from apps.api.auth.security import current_user
from apps.api.schemas import Health, JobCard, JobDetail, Ok, Paragraph, Regenerate

router = APIRouter(tags=["jobs"])
_health: dict[int, tuple[float, Health]] = {}


def card(r: dict) -> dict:
    b = r["job"].get("budget") or {}
    return {**r, "title": r["job"]["title"].strip(), "category": r["job"].get("category", "other"), "budget_min": b.get("min"), "budget_max": b.get("max"), "flags": r["flags"] or []}


def mine(row_id: int, u: dict) -> dict:
    r = db.one(select(db.jobs).where(db.jobs.c.id == row_id, db.jobs.c.user_id == u["id"]))
    if not r:
        raise HTTPException(404, "Job not found")
    return r


@router.get("/jobs")
def list_jobs(u: dict = Depends(current_user)) -> list[JobCard]:
    """Inbox and pipeline share this list, best fit first."""
    q = select(db.jobs).where(db.jobs.c.user_id == u["id"]).order_by(func.coalesce(db.jobs.c.fit, -1).desc(), db.jobs.c.risk, db.jobs.c.id)
    return [JobCard(**card(r)) for r in db.rows(q)]


@router.get("/jobs/{row_id}")
def get_job(row_id: int, u: dict = Depends(current_user)) -> JobDetail:
    r = mine(row_id, u)
    a = db.one(select(db.approvals.c.id).where(db.approvals.c.run_id == r["run_id"], db.approvals.c.status == "pending")) if r["run_id"] else None
    return JobDetail(**card(r), approval_id=a["id"] if a else None)


@router.post("/jobs/{row_id}/skip")
def skip(row_id: int, u: dict = Depends(current_user)) -> Ok:
    r = mine(row_id, u)
    if r["proposal_id"]:
        raise HTTPException(409, "This proposal has already been submitted")
    db.run(update(db.approvals).where(db.approvals.c.run_id == r["run_id"], db.approvals.c.status == "pending").values(status="superseded"))
    db.run(update(db.jobs).where(db.jobs.c.id == row_id).values(status="skipped", reason="Skipped by you", updated=time.time()))
    return Ok()


@router.post("/jobs/{row_id}/analyze")
def analyze(row_id: int, u: dict = Depends(current_user)) -> Ok:
    """Analyse again as a new run, for example after adding portfolio evidence."""
    r = mine(row_id, u)
    if r["proposal_id"]:
        raise HTTPException(409, "This proposal has already been submitted")
    n = int(r["run_id"].split("-")[-1]) + 1 if r["run_id"] else 1
    db.run(update(db.approvals).where(db.approvals.c.run_id == r["run_id"], db.approvals.c.status == "pending").values(status="superseded"))
    db.run(update(db.jobs).where(db.jobs.c.id == row_id).values(status="queued", updated=time.time()))
    db.enqueue(u["id"], "analyze", f"analyze:{row_id}:{n}", {"row": row_id, "n": n})
    return Ok()


@router.post("/jobs/{row_id}/paragraph")
def regenerate(row_id: int, body: Regenerate, u: dict = Depends(current_user)) -> Paragraph:
    """Offer another evidence-backed paragraph, using an item the draft does not cite yet."""
    s = mine(row_id, u)["state"]
    used = set(re.findall(r"\[([\w-]+)\]", (s.get("proposal_draft") or {}).get("cover_letter", ""))) | set(re.findall(r"\[([\w-]+)\]", body.current))
    options = [e for e in s.get("evidence", []) if e["evidence_id"] not in used] or s.get("evidence", [])
    if not options:
        raise HTTPException(409, "There is no portfolio evidence to write from")
    return Paragraph(text=_line(options[body.index % len(options)]))


@router.get("/marketplace/health")
async def marketplace_health(u: dict = Depends(current_user)) -> Health:
    """Drives the degraded-mode banner. Cached for 4 seconds so open tabs do not eat the rate limit."""
    hit = _health.get(u["id"])
    if hit and time.time() - hit[0] < 4:
        return hit[1]
    queued = db.one(select(func.count().label("n")).where(db.tasks.c.user_id == u["id"], db.tasks.c.status.in_(["pending", "running"])))["n"]
    up, detail, connects = True, "ok", None
    if u["profile"]:
        mcp_client.current_user.set(u["profile"]["freelancer_id"])
        try:
            connects = (await asyncio.wait_for(mcp_client.McpMarketplace("sync").get_connects_balance(), 8))["connects"]
        except Exception as e:  # noqa: BLE001 - any failure here means "show the banner"
            up, detail = False, str(e)[:200] or type(e).__name__
    h = Health(marketplace_up=up, detail=detail, queued=queued, connects=connects)
    _health[u["id"]] = (time.time(), h)
    return h
