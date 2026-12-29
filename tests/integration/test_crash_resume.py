"""C6: a real process dies around the submit step; a second process finishes the job. Submitted exactly once."""
import os
import subprocess
import sys

import pytest

SCRIPT = """
import asyncio, httpx, sys
from langgraph.types import Command
from agent.graphs.bid_graph import Deps, build_bid_graph
from agent.memory.store import open_memory
from gigsim.app import create_app
from gigsim.sim import Sim
from mcp_servers.marketplace.adapters.gigsim import GigSimAdapter
from evals.common import dev, profile

async def main(phase):
    sim = Sim(db=sys.argv[2])
    GigSimAdapter.transport = httpx.ASGITransport(app=create_app(sim))
    async with open_memory() as (cp, store):
        g, cfg = build_bid_graph(Deps(store=store), cp), {"configurable": {"thread_id": "crash"}}
        if phase == "approve":
            for job, gold in dev("tune", persona="ai_engineer", where=lambda x: x["bid"]):
                cfg["configurable"]["thread_id"] = "crash"
                s = await g.ainvoke({"job": job, "freelancer": profile("ai_engineer"), "trace": [], "errors": [], "steps": 0, "tokens": 0, "cost": 0.0}, cfg)
                if s["status"] == "awaiting_approval":
                    break
            await g.ainvoke(Command(resume={"action": "approve"}), cfg, durability="sync")
        else:
            s = await g.ainvoke(None, cfg)
            print("STATUS", s["status"], "PROPOSALS", sim._q("SELECT COUNT(*) FROM proposals WHERE status='submitted'")[0][0], "SPENDS", sim._q("SELECT COUNT(*) FROM spend")[0][0])
asyncio.run(main(sys.argv[1]))
"""


@pytest.mark.parametrize("moment", ["before_submit", "after_submit"])
def test_submitted_exactly_once_after_a_crash(tmp_path, moment):
    env = {**os.environ, "GIGBID_VAR": str(tmp_path), "PYTHONPATH": "."}
    run = lambda phase, **kw: subprocess.run([sys.executable, "-c", SCRIPT, phase, str(tmp_path / "sim.db")], env={**env, **kw}, capture_output=True, text=True, timeout=100)
    assert run("approve", GIGBID_CRASH=moment).returncode == 42
    out = run("resume")
    assert "STATUS submitted PROPOSALS 1 SPENDS 1" in out.stdout, out.stderr[-800:]
