from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from apps.api import db
from apps.api.auth.security import current_user
from apps.api.schemas import Checkpoint, Ok, Run, RunDetail, RunEvent
from apps.api.streaming import run_stream

router = APIRouter(prefix="/runs", tags=["runs"])


def mine(run_id: str, u: dict) -> dict:
    r = db.one(select(db.runs).where(db.runs.c.id == run_id, db.runs.c.user_id == u["id"]))
    if not r:
        raise HTTPException(404, "Run not found")
    return r


@router.get("")
def list_runs(u: dict = Depends(current_user)) -> list[Run]:
    return [Run(**r) for r in db.rows(select(db.runs).where(db.runs.c.user_id == u["id"]).order_by(db.runs.c.created.desc()).limit(100))]


@router.get("/{run_id}")
def get_run(run_id: str, u: dict = Depends(current_user)) -> RunDetail:
    ev = db.rows(select(db.run_events).where(db.run_events.c.run_id == run_id).order_by(db.run_events.c.id))
    return RunDetail(**mine(run_id, u), events=[RunEvent(**e) for e in ev])


@router.get("/{run_id}/stream")
def stream(run_id: str, after: int = 0, u: dict = Depends(current_user)) -> StreamingResponse:
    mine(run_id, u)
    return StreamingResponse(run_stream(run_id, after), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/{run_id}/checkpoints")
async def checkpoints(run_id: str, request: Request, u: dict = Depends(current_user)) -> list[Checkpoint]:
    g = request.app.state.engine.graphs[mine(run_id, u)["kind"]]
    return [Checkpoint(checkpoint_id=s.config["configurable"]["checkpoint_id"], next=list(s.next), created=s.created_at)
            async for s in g.aget_state_history({"configurable": {"thread_id": run_id}}) if s.next]


@router.post("/{run_id}/replay/{checkpoint_id}")
def replay(run_id: str, checkpoint_id: str, u: dict = Depends(current_user)) -> Ok:
    """Run again from any node. It stops at the approval again, and submission stays idempotent per job."""
    r = mine(run_id, u)
    if r["kind"] == "bid" and (db.one(select(db.jobs.c.proposal_id).where(db.jobs.c.id == int(r["ref"]))) or {}).get("proposal_id"):
        raise HTTPException(409, "This proposal has already been submitted")
    if not db.enqueue(u["id"], "replay", f"replay:{run_id}:{checkpoint_id}", {"run_id": run_id, "checkpoint_id": checkpoint_id}):
        raise HTTPException(409, "This checkpoint was already replayed")
    return Ok()
