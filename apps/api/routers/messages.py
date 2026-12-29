from fastapi import APIRouter, Depends
from sqlalchemy import select

from apps.api import db
from apps.api.auth.security import current_user
from apps.api.schemas import Approval, Message, Thread

router = APIRouter(prefix="/messages", tags=["messages"])


@router.get("")
def threads(u: dict = Depends(current_user)) -> list[Thread]:
    by: dict[str, list] = {}
    for m in db.rows(select(db.messages).where(db.messages.c.user_id == u["id"]).order_by(db.messages.c.message_id)):
        by.setdefault(m["conversation_id"], []).append(m)
    waiting = {a["ref"]: a for a in db.rows(select(db.approvals).where(db.approvals.c.user_id == u["id"], db.approvals.c.kind == "message", db.approvals.c.status == "pending"))}
    jobs = {f"conv-{j['proposal_id']}": j for j in db.rows(select(db.jobs).where(db.jobs.c.user_id == u["id"], db.jobs.c.proposal_id.is_not(None)))}
    out = [Thread(conversation_id=c, job_title=jobs[c]["job"]["title"] if c in jobs else None, job_row=jobs[c]["id"] if c in jobs else None,
                  messages=[Message(**m) for m in ms], approval=Approval(**waiting[c]) if c in waiting else None) for c, ms in by.items()]
    return sorted(out, key=lambda t: (t.approval is None, -t.messages[-1].ts))
