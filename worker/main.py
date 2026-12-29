"""Background worker (E1): python -m worker.main

The `tasks` table is the source of truth, so a restart loses nothing and repeats nothing. With REDIS_URL set,
`arq worker.main.WorkerSettings` runs the same loop body under Arq; without Redis this loop runs alone.
"""
import asyncio
import logging
import os
import traceback

from sqlalchemy import select, update

from agent.guardrails import mask
from agent.marketplace_port import MarketplaceUnavailable
from agent.memory.store import open_memory
from apps.api import db
from worker.engine import Engine, due

log = logging.getLogger("gigbid.worker")


async def work_one(engine: Engine) -> bool:
    t = db.claim()
    if not t:
        return False
    try:
        await engine.handle(t)
        db.finish(t["id"])
    except MarketplaceUnavailable as e:
        db.retry(t, str(e), outage=True)
    except Exception as e:  # noqa: BLE001 - a bad task must not stop the worker
        log.error("task %s failed: %s", t["key"], mask(traceback.format_exc()[-1500:]))
        if db.retry(t, repr(e)) and t["kind"] in ("analyze", "resume"):  # dead letter: visible in the UI
            row = t["payload"].get("row") or (db.one(select(db.approvals.c.ref).where(db.approvals.c.id == t["payload"]["approval_id"])) or {}).get("ref")
            if str(row).isdigit():
                db.run(update(db.jobs).where(db.jobs.c.id == int(row), db.jobs.c.user_id == t["user_id"]).values(status="needs_attention", reason=mask(repr(e))[:300]))
    return True


async def periodic(engine: Engine, last: dict) -> None:
    """Scouting and syncing. They are skipped quietly in an outage because the next round repeats them."""
    for u in db.rows(select(db.users).where(db.users.c.onboarded.is_(True))):
        for kind, payload in due(u, last):
            try:
                await getattr(engine, "do_" + kind)(u, payload)
            except MarketplaceUnavailable:
                last.pop((u["id"], kind), None)
            except Exception:  # noqa: BLE001
                log.error("%s failed: %s", kind, mask(traceback.format_exc()[-1500:]))


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    async with open_memory() as (cp, store):
        engine, last = Engine(cp, store), {}
        log.info("worker started, %d unfinished task(s) recovered", db.release_running())

        async def ticker():
            while True:
                await periodic(engine, last)
                await asyncio.sleep(1)

        async def consumer():
            while True:
                if not await work_one(engine):
                    await asyncio.sleep(0.3)

        await asyncio.gather(ticker(), *(consumer() for _ in range(int(os.environ.get("WORKER_CONCURRENCY", "2")))))


# ---- Arq entry point (Redis)
async def _startup(ctx):
    ctx["mem"] = open_memory()
    cp, store = await ctx["mem"].__aenter__()
    ctx["engine"], ctx["last"] = Engine(cp, store), {}
    db.release_running()


async def _shutdown(ctx):
    await ctx["mem"].__aexit__(None, None, None)


async def drain(ctx):
    """Runs every second: periodic work, then every task that is due."""
    await periodic(ctx["engine"], ctx["last"])
    while await work_one(ctx["engine"]):
        pass


def _arq_settings():
    from arq import cron
    from arq.connections import RedisSettings

    class WorkerSettings:
        redis_settings = RedisSettings.from_dsn(os.environ["REDIS_URL"])
        cron_jobs = [cron(drain, second=set(range(60)), unique=True, timeout=900, max_tries=1)]
        on_startup, on_shutdown, max_jobs = _startup, _shutdown, 1

    return WorkerSettings


if os.environ.get("REDIS_URL") and __name__ != "__main__":
    WorkerSettings = _arq_settings()

if __name__ == "__main__":
    asyncio.run(main())
