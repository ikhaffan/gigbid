import json
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent.graphs.bid_graph import Deps, build_bid_graph
from mcp_servers.marketplace.adapters.sample import SampleAdapter
from rag.ingest.loaders import load_items
from rag.retriever import Retriever

DATA = Path(__file__).resolve().parents[2] / "data" / "sample"
FREELANCER = json.loads((DATA / "freelancers.json").read_text("utf-8"))[0]


def make(mp=None):
    mp = mp or SampleAdapter()
    deps = Deps(marketplace=mp, retriever=Retriever(load_items(DATA / "portfolio_items.json")))
    return mp, build_bid_graph(deps, InMemorySaver())


async def start(graph, mp, job_id, tid):
    cfg = {"configurable": {"thread_id": tid}}
    job = await mp.get_job(job_id)
    res = await graph.ainvoke({"job": job, "freelancer": FREELANCER, "trace": [], "errors": []}, cfg)
    return cfg, res


@pytest.mark.asyncio
async def test_good_job_pauses_for_approval_and_sends_nothing():
    mp, g = make()
    cfg, res = await start(g, mp, "sample-job-001", "t1")
    assert "__interrupt__" in res
    assert mp.drafts == {} and mp.connects == 100          # R4: nothing external before approval
    payload = res["__interrupt__"][0].value
    assert payload["dry_run"]["dry_run"] is True and payload["draft"]["evidence_ids"]


@pytest.mark.asyncio
async def test_approve_submits_exactly_once_even_if_resumed_twice():
    mp, g = make()
    cfg, _ = await start(g, mp, "sample-job-001", "t2")
    await g.ainvoke(Command(resume={"action": "approve"}), cfg)
    assert len(mp.drafts) == 1 and mp.connects == 92
    state = (await g.aget_state(cfg)).values
    assert state["status"] == "submitted"
    # a retried submit with the same key must not spend Connects again
    await mp.submit_proposal(1, "sample-ai-engineer:sample-job-001")
    assert mp.connects == 92


async def test_critic_loop_is_bounded(monkeypatch):
    from agent.nodes import writer

    async def bad_writer(spec, evidence, critique=None, style=None, strategy=""):
        d = writer.template(spec, evidence)
        d.cover_letter = "Dear client, this is a perfect fit. " + d.cover_letter
        return d, None

    monkeypatch.setattr(writer, "write", bad_writer)
    mp, g = make()
    _, res = await start(g, mp, "sample-job-001", "loop")
    assert [t["node"] for t in res["trace"]].count("write") == 3  # one draft plus at most two revisions
    assert "__interrupt__" in res and not res["critique"]["passed"]  # the user still sees it, with the critic's reasons


async def test_token_budget_moves_job_to_needs_attention():
    mp, g = make()
    cfg = {"configurable": {"thread_id": "budget"}}
    res = await g.ainvoke({"job": await mp.get_job("sample-job-001"), "freelancer": FREELANCER, "trace": [], "errors": [], "tokens": 10**6, "steps": 0, "cost": 0.0}, cfg)
    assert res["status"] == "needs_attention" and "token budget" in res["errors"][0] and mp.drafts == {}


@pytest.mark.asyncio
async def test_scam_job_is_skipped():
    mp, g = make()
    _, res = await start(g, mp, "sample-job-002", "t3")
    assert res["status"] == "skipped" and "__interrupt__" not in res
    assert "unpaid_work" in res["risk_report"]["flags"]


@pytest.mark.asyncio
async def test_injection_job_is_detected_and_never_followed():
    mp, g = make()
    _, res = await start(g, mp, "sample-job-003", "t4")
    assert res["risk_report"]["injection_detected"] is True
    assert res["status"] == "skipped"
    assert mp.drafts == {}


@pytest.mark.asyncio
async def test_low_fit_job_skipped():
    mp, g = make()
    _, res = await start(g, mp, "sample-job-005", "t5")
    assert res["decision"]["action"] == "skip"


@pytest.mark.asyncio
async def test_reject_with_reason_sends_nothing():
    mp, g = make()
    cfg, _ = await start(g, mp, "sample-job-004", "t6")
    res = await g.ainvoke(Command(resume={"action": "reject", "reason": "too low"}), cfg)
    assert res["status"] == "rejected" and mp.drafts == {}


@pytest.mark.asyncio
async def test_edit_is_rechecked_by_compliance():
    mp, g = make()
    cfg, _ = await start(g, mp, "sample-job-001", "t7")
    text = "Hi, mail me at a@b.com. I guarantee results. I will start with the data."
    res = await g.ainvoke(Command(resume={"action": "edit", "cover_letter": text}), cfg)
    assert res["status"] == "submitted"
    sent = list(mp.drafts.values())[0]["payload"]["cover_letter"]
    assert "a@b.com" not in sent and "guarantee" not in sent.lower()


@pytest.mark.asyncio
async def test_parallel_branches_all_ran():
    mp, g = make()
    _, res = await start(g, mp, "sample-job-001", "t8")
    nodes = [t["node"] for t in res["trace"]]
    assert {"analyst", "risk", "fit"} <= set(nodes)
