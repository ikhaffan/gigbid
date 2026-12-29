"""API + worker + MCP servers + GigSim in one process: the full journey, an outage and tenant isolation."""
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from sqlalchemy import select

from agent.config import load_config
from apps.api import db
from worker.engine import Engine
from worker.main import periodic, work_one

SETTINGS = {"hourly_rate": 45, "minimum_budget": 300, "weekly_connects": 200, "searches": [{"category": "ai"}]}


@pytest.fixture
def client():
    from apps.api.main import app

    with TestClient(app) as c:
        yield c


def signup(c, email):
    h = {"Authorization": "Bearer " + c.post("/api/auth/register", json={"email": email, "password": "long-enough"}).json()["token"]}
    assert c.post("/api/auth/onboard", json={"persona": "ai_engineer", "settings": SETTINGS}, headers=h).status_code == 200
    return h


def stuck() -> list[dict]:
    """Shown when an assertion fails: the tasks that did not finish, and why."""
    return db.rows(select(db.tasks.c.kind, db.tasks.c.status, db.tasks.c.attempts, db.tasks.c.error).where(db.tasks.c.status != "done"))


async def drain(engine, uid):
    """Run everything this user has queued."""
    db.run(db.tasks.update().where(db.tasks.c.user_id == uid).values(not_before=0))
    db.run(db.tasks.update().where(db.tasks.c.user_id != uid, db.tasks.c.status == "pending").values(status="done"))
    while await work_one(engine):
        pass


async def test_inbox_to_client_reply(client, gigsim, monkeypatch):
    monkeypatch.setitem(load_config()["marketplace"], "max_requests_per_minute", 10**6)  # minutes of work run in seconds here
    h = signup(client, "flow@example.com")
    user = db.one(select(db.users).where(db.users.c.email == "flow@example.com"))
    engine = Engine(InMemorySaver(), InMemoryStore())
    await engine.do_scout(user, {})
    n = len(client.get("/api/jobs", headers=h).json())
    await engine.do_scout(user, {})
    assert n > 10 and len(client.get("/api/jobs", headers=h).json()) == n  # a second scout adds nothing
    await drain(engine, user["id"])
    assert all(j["status"] != "queued" for j in client.get("/api/jobs", headers=h).json())
    assert not gigsim.state.sim._q("SELECT * FROM proposals")  # R4

    waiting = client.get("/api/approvals", headers=h).json()
    assert waiting
    for a in waiting:
        assert client.post(f"/api/approvals/{a['id']}/decide", json={"action": "approve"}, headers=h).status_code == 200
    assert client.post(f"/api/approvals/{waiting[0]['id']}/decide", json={"action": "approve"}, headers=h).status_code == 409
    await drain(engine, user["id"])
    assert len(gigsim.state.sim._q("SELECT * FROM proposals WHERE status='submitted'")) == len(waiting), stuck()

    await engine.do_sync(db.one(select(db.users).where(db.users.c.id == user["id"])), {})
    await drain(engine, user["id"])
    replies = [a for a in client.get("/api/approvals", headers=h).json() if a["kind"] == "message"]
    assert replies and not gigsim.state.sim._q("SELECT * FROM messages WHERE sender='freelancer'")
    client.post(f"/api/approvals/{replies[0]['id']}/decide", json={"action": "approve"}, headers=h)
    await drain(engine, user["id"])
    assert len(gigsim.state.sim._q("SELECT * FROM messages WHERE sender='freelancer'")) == 1
    a = client.get("/api/analytics", headers=h).json()
    assert a["proposals"] == len(waiting) and sum(c["replies"] for c in a["by_category"]) == len(replies)

    other = signup(client, "other@example.com")  # another tenant sees none of it
    assert client.get("/api/jobs", headers=other).json() == [] and client.get(f"/api/approvals/{waiting[0]['id']}", headers=other).status_code == 404
    run = client.get("/api/runs", headers=h).json()[0]["id"]
    assert client.get(f"/api/runs/{run}", headers=other).status_code == 404 and client.get(f"/api/runs/{run}/stream", headers=other).status_code == 404
    assert "event: status" in client.get(f"/api/runs/{run}/stream", headers=h).text


async def test_outage_queues_work_and_recovers(client, gigsim):
    h = signup(client, "outage@example.com")
    user = db.one(select(db.users).where(db.users.c.email == "outage@example.com"))
    engine = Engine(InMemorySaver(), InMemoryStore())
    await engine.do_scout(user, {})
    db.run(db.tasks.update().where(db.tasks.c.status == "pending").values(status="done"))
    row = client.get("/api/jobs", headers=h).json()[0]["id"]
    db.enqueue(user["id"], "analyze", f"analyze:{row}:9", {"row": row, "n": 9})
    gigsim.state.down = True
    assert client.get("/api/marketplace/health", headers=h).json()["marketplace_up"] is False
    await work_one(engine)
    assert client.get(f"/api/jobs/{row}", headers=h).json()["status"] == "queued"
    t = db.one(select(db.tasks).where(db.tasks.c.key == f"analyze:{row}:9"))
    assert t["status"] == "pending" and t["attempts"] == 0  # an outage does not use up attempts
    await periodic(engine, {})  # must not raise
    gigsim.state.down = False
    await drain(engine, user["id"])
    assert client.get(f"/api/jobs/{row}", headers=h).json()["status"] != "queued"
