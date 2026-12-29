import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update

from apps.api import db
from apps.api.auth.security import current_user
from apps.api.schemas import Approval, Decision, Ok

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("")
def pending(u: dict = Depends(current_user)) -> list[Approval]:
    """Pending approvals live in the database, so a refresh or restart never loses one."""
    return [Approval(**r) for r in db.rows(select(db.approvals).where(db.approvals.c.user_id == u["id"], db.approvals.c.status == "pending").order_by(db.approvals.c.id))]


@router.get("/{approval_id}")
def get_approval(approval_id: int, u: dict = Depends(current_user)) -> Approval:
    r = db.one(select(db.approvals).where(db.approvals.c.id == approval_id, db.approvals.c.user_id == u["id"]))
    if not r:
        raise HTTPException(404, "Approval not found")
    return Approval(**r)


@router.post("/{approval_id}/decide")
def decide(approval_id: int, d: Decision, u: dict = Depends(current_user)) -> Ok:
    if d.action == "edit" and not (d.cover_letter or "").strip():
        raise HTTPException(422, "An edit needs text")
    if d.action == "reject" and not (d.reason or "").strip():
        raise HTTPException(422, "Please give a reason, GigBid reports the most common ones")
    a = db.approvals
    with db.engine().begin() as c:  # the decision and the resume task commit together, and only the first decision counts
        n = c.execute(update(a).where(a.c.id == approval_id, a.c.user_id == u["id"], a.c.status == "pending").values(status="decided", decision=d.model_dump(), decided=time.time())).rowcount
        if not n:
            raise HTTPException(409, "This was already decided")
        db.enqueue(u["id"], "resume", f"resume:{approval_id}", {"approval_id": approval_id}, c)
    return Ok()
