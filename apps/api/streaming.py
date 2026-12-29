"""Server-Sent Events. The worker writes each LangGraph update to `run_events`; this tails that table, so a stream
survives an API restart and a page refresh resumes from the last event id."""
import asyncio
import json
import time

from sqlalchemy import select

from apps.api import db

LIVE = {"running", "queued"}


async def run_stream(run_id: str, after: int, limit_s: float = 600):
    t0 = time.time()
    while time.time() - t0 < limit_s:
        status = db.one(select(db.runs.c.status).where(db.runs.c.id == run_id))["status"]  # read first, so no late event is missed
        for e in db.rows(select(db.run_events).where(db.run_events.c.run_id == run_id, db.run_events.c.id > after).order_by(db.run_events.c.id)):
            after = e["id"]
            yield f"id: {e['id']}\nevent: node\ndata: {json.dumps({k: e[k] for k in ('id', 'node', 'data', 'ts')})}\n\n"
        yield f"event: status\ndata: {json.dumps({'status': status})}\n\n"
        if status not in LIVE:
            return
        await asyncio.sleep(0.4)
