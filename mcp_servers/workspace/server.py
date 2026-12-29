"""Workspace MCP server (A3): calendar slots, tentative interview holds and email drafts.

Backed by a local SQLite mock (the assignment allows this); no Google account is touched and no email is sent.
Run: python -m mcp_servers.workspace.server [--http]
"""
import os
import sqlite3
import sys
from datetime import datetime, time, timedelta
from typing import Annotated

from mcp.server.fastmcp import Context
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from mcp_servers.common import audit, caller, new_server, run

mcp = new_server("gigbid-workspace", "The freelancer's calendar and email drafts (local mock).")
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)


class Slot(BaseModel):
    start: str
    end: str
    label: str


class Hold(BaseModel):
    hold_id: int
    start: str
    status: str = "tentative"
    replayed: bool = False


class EmailDraft(BaseModel):
    draft_id: int
    status: str = "draft"


def _db() -> sqlite3.Connection:
    path = os.environ.get("WORKSPACE_DB", "var/workspace.db")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS holds(id INTEGER PRIMARY KEY, user TEXT, start TEXT, title TEXT, key TEXT, UNIQUE(user,key))")
    db.execute("CREATE TABLE IF NOT EXISTS emails(id INTEGER PRIMARY KEY, user TEXT, recipient TEXT, subject TEXT, body TEXT)")
    return db


@mcp.tool(annotations=READ)
def find_free_slots(ctx: Context, days: Annotated[int, Field(ge=1, le=14)] = 5) -> list[Slot]:
    """Find free 30-minute interview slots on working days, 10:00 to 16:00, that are not already held."""
    db, out = _db(), []
    taken = {r[0] for r in db.execute("SELECT start FROM holds WHERE user=?", (caller(ctx)[0],))}
    db.close()
    for d in range(1, days + 3):
        day = datetime.now().date() + timedelta(days=d)
        if day.weekday() < 5:
            for h in (10, 14, 16):
                s = datetime.combine(day, time(h))
                if s.isoformat() not in taken:
                    out.append(Slot(start=s.isoformat(), end=(s + timedelta(minutes=30)).isoformat(), label=s.strftime("%A %d %B, %H:%M")))
    return out[: days * 3]


@mcp.tool(annotations=WRITE)
def create_interview_hold(ctx: Context, start: str, title: Annotated[str, Field(max_length=200)], idempotency_key: Annotated[str, Field(min_length=3)]) -> Hold:
    """Put a tentative interview hold on the freelancer's own calendar. Invites nobody."""
    datetime.fromisoformat(start)
    user, trace = caller(ctx)
    db = _db()
    cur = db.execute("INSERT OR IGNORE INTO holds(user,start,title,key) VALUES(?,?,?,?)", (user, start, title, idempotency_key))
    row = db.execute("SELECT id,start FROM holds WHERE user=? AND key=?", (user, idempotency_key)).fetchone()
    db.commit()
    db.close()
    audit(user, "create_interview_hold", {"start": start, "title": title}, {"hold_id": row[0]}, trace)
    return Hold(hold_id=row[0], start=row[1], replayed=cur.rowcount == 0)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False))
def create_email_draft(ctx: Context, to: Annotated[str, Field(max_length=200)], subject: Annotated[str, Field(max_length=200)], body: Annotated[str, Field(max_length=5000)]) -> EmailDraft:
    """Save an email draft for the freelancer to review. Sends nothing."""
    user, trace = caller(ctx)
    db = _db()
    i = db.execute("INSERT INTO emails(user,recipient,subject,body) VALUES(?,?,?,?)", (user, to, subject, body)).lastrowid
    db.commit()
    db.close()
    audit(user, "create_email_draft", {"to": to, "subject": subject}, {"draft_id": i}, trace)
    return EmailDraft(draft_id=i)


if __name__ == "__main__":
    run(mcp, sys.argv, 8103)
