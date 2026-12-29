"""Application tables and the durable task queue (SQLAlchemy Core: SQLite in dev, Postgres in Docker)."""
import os
import time

from sqlalchemy import JSON, Boolean, Column, Float, Integer, MetaData, String, Table, Text, UniqueConstraint, and_, create_engine, event, insert, or_, select, update

md = MetaData()
users = Table("users", md, Column("id", Integer, primary_key=True), Column("email", String(200), unique=True), Column("password", String(300)),
              Column("profile", JSON), Column("settings", JSON), Column("onboarded", Boolean, default=False), Column("cursors", JSON), Column("created", Float))
oauth_tokens = Table("oauth_tokens", md, Column("user_key", String(100), primary_key=True), Column("provider", String(50), primary_key=True), Column("blob", Text))
jobs = Table("jobs", md, Column("id", Integer, primary_key=True), Column("user_id", Integer, index=True), Column("job_id", String(100)), Column("fingerprint", String(64)),
             Column("job", JSON), Column("status", String(40)), Column("fit", Float), Column("risk", Float), Column("flags", JSON), Column("action", String(10)),
             Column("reason", Text), Column("price", Float), Column("connects", Integer), Column("strategy", String(30)), Column("run_id", String(200)),
             Column("proposal_id", Integer), Column("state", JSON), Column("created", Float), Column("updated", Float),
             UniqueConstraint("user_id", "fingerprint"))
runs = Table("runs", md, Column("id", String(200), primary_key=True), Column("user_id", Integer, index=True), Column("kind", String(20)), Column("ref", String(100)),
             Column("trace_id", String(40)), Column("status", String(40)), Column("tokens", Integer, default=0), Column("cost", Float, default=0),
             Column("ms", Integer, default=0), Column("error", Text), Column("created", Float))
run_events = Table("run_events", md, Column("id", Integer, primary_key=True), Column("run_id", String(200), index=True), Column("node", String(40)), Column("data", JSON), Column("ts", Float))
approvals = Table("approvals", md, Column("id", Integer, primary_key=True), Column("user_id", Integer, index=True), Column("run_id", String(200)), Column("kind", String(20)),
                  Column("ref", String(100)), Column("payload", JSON), Column("status", String(20)), Column("decision", JSON), Column("created", Float), Column("decided", Float))
messages = Table("messages", md, Column("id", Integer, primary_key=True), Column("user_id", Integer, index=True), Column("conversation_id", String(100)), Column("message_id", Integer),
                 Column("sender", String(20)), Column("text", Text), Column("ts", Float), UniqueConstraint("user_id", "message_id"))
edits = Table("edits", md, Column("id", Integer, primary_key=True), Column("user_id", Integer, index=True), Column("run_id", String(200)), Column("labels", JSON), Column("diff", Text), Column("ts", Float))
tasks = Table("tasks", md, Column("id", Integer, primary_key=True), Column("user_id", Integer), Column("kind", String(20)), Column("key", String(250), unique=True), Column("payload", JSON),
              Column("status", String(20), index=True), Column("attempts", Integer, default=0), Column("not_before", Float, default=0), Column("lease", Float, default=0), Column("error", Text))

_engine = None


def engine():
    global _engine
    if _engine is None:
        base = os.environ.get("GIGBID_VAR", "var")
        os.makedirs(base, exist_ok=True)
        _engine = create_engine(os.environ.get("DATABASE_URL") or f"sqlite:///{base}/app.db", pool_pre_ping=True)
        if _engine.dialect.name == "sqlite":
            @event.listens_for(_engine, "connect")
            def _pragma(c, _):
                c.execute("PRAGMA journal_mode=WAL")
                c.execute("PRAGMA busy_timeout=8000")
        md.create_all(_engine)
    return _engine


def rows(q) -> list[dict]:
    with engine().connect() as c:
        return [dict(r._mapping) for r in c.execute(q)]


def one(q) -> dict | None:
    r = rows(q)
    return r[0] if r else None


def run(stmt) -> int:
    with engine().begin() as c:
        return c.execute(stmt).rowcount


# ---- task queue: at-least-once delivery. Every handler is idempotent, so a repeat is harmless.
MAX_ATTEMPTS, LEASE_S = 5, 600


def enqueue(user_id: int, kind: str, key: str, payload: dict | None = None, conn=None) -> bool:
    """The unique key makes this idempotent: the same work is never queued twice."""
    def do(c):
        if c.execute(select(tasks.c.id).where(tasks.c.key == key)).first():
            return False
        c.execute(insert(tasks).values(user_id=user_id, kind=kind, key=key, payload=payload or {}, status="pending", attempts=0, not_before=0, lease=0))
        return True
    if conn is not None:
        return do(conn)
    with engine().begin() as c:
        return do(c)


def claim() -> dict | None:
    """Take one due task. A task whose worker died is taken again when its lease ends."""
    now = time.time()
    free = or_(and_(tasks.c.status == "pending", tasks.c.not_before <= now), and_(tasks.c.status == "running", tasks.c.lease < now))
    t = one(select(tasks).where(free).order_by(tasks.c.kind != "resume", tasks.c.id).limit(1))  # approvals first: a person is waiting
    if not t:
        return None
    ok = run(update(tasks).where(tasks.c.id == t["id"], tasks.c.status == t["status"], tasks.c.lease == t["lease"]).values(status="running", lease=now + LEASE_S, attempts=t["attempts"] + 1))
    return {**t, "attempts": t["attempts"] + 1} if ok else None


def finish(task_id: int) -> None:
    run(update(tasks).where(tasks.c.id == task_id).values(status="done", error=None))


def retry(t: dict, error: str, outage: bool = False) -> bool:
    """Outages do not use up attempts. Other errors go to the dead-letter state after MAX_ATTEMPTS. True = dead."""
    dead = not outage and t["attempts"] >= MAX_ATTEMPTS
    wait = 5 if outage else 2 ** t["attempts"]
    run(update(tasks).where(tasks.c.id == t["id"]).values(status="dead" if dead else "pending", not_before=time.time() + wait, error=error[:500],
                                                          attempts=t["attempts"] - 1 if outage else t["attempts"]))
    return dead


def release_running() -> int:
    """On worker start: this is a single-worker deployment, so any running task belongs to a dead worker."""
    return run(update(tasks).where(tasks.c.status == "running").values(status="pending", lease=0))
