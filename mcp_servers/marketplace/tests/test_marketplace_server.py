import json
import os

from mcp.shared.memory import create_connected_server_and_client_session as connect

from agent import mcp_client
from mcp_servers.marketplace.server import mcp

P = {"job_id": "live-0000", "cover_letter": "Hello, mail me at a@b.com", "screening_answers": [], "bid_amount": 500, "connects_cost": 8}


async def call(tool, **args):
    async with connect(mcp) as c:
        return await c.call_tool(tool, args)


async def test_annotations_tell_reads_from_sends():
    async with connect(mcp) as c:
        t = {x.name: x for x in (await c.list_tools()).tools}
    assert t["search_jobs"].annotations.readOnlyHint and not t["search_jobs"].annotations.destructiveHint
    for w in ("submit_proposal", "send_message"):
        assert t[w].annotations.destructiveHint and t[w].annotations.idempotentHint and "idempotency_key" in t[w].inputSchema["required"] and t[w].outputSchema


async def test_retried_writes_spend_connects_once(gigsim):
    mcp_client.current_user.set("retry-user")
    before = json.loads((await call("get_connects_balance")).content[0].text)["connects"]
    d1 = (await call("create_proposal_draft", proposal=P, idempotency_key="key-1")).structuredContent
    d2 = (await call("create_proposal_draft", proposal=P, idempotency_key="key-1")).structuredContent
    assert d1["proposal_id"] == d2["proposal_id"] and d2["replayed"]
    for _ in range(3):
        r = (await call("submit_proposal", proposal_id=str(d1["proposal_id"]), idempotency_key="key-1")).structuredContent
    assert r["replayed"] and json.loads((await call("get_connects_balance")).content[0].text)["connects"] == before - r["connects_spent"]


async def test_dry_run_sends_nothing(gigsim):
    r = (await call("create_proposal_draft", proposal=P, idempotency_key="key-2", dry_run=True)).structuredContent
    assert r["dry_run"] and r["would_send"]["bid_amount"] == 500 and r["connects_cost"] == 8
    assert not gigsim.state.sim._q("SELECT * FROM proposals")


async def test_invalid_input_is_refused_by_the_schema(gigsim):
    assert (await call("create_proposal_draft", proposal={**P, "bid_amount": -1}, idempotency_key="key-3")).isError


async def test_outage_is_reported_and_audit_log_is_masked(gigsim):
    await call("create_proposal_draft", proposal=P, idempotency_key="key-4")
    gigsim.state.down = True
    r = await call("get_connects_balance")
    assert r.isError and "UNAVAILABLE" in r.content[0].text
    with open(os.environ["AUDIT_LOG"], encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    assert all("a@b.com" not in json.dumps(x) for x in rows) and rows[-1]["tool"] == "get_connects_balance"


async def test_bearer_token_is_required():
    import httpx

    from mcp_servers.common import BearerAuth

    async def ok(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=BearerAuth(ok, "t")), base_url="http://x") as c:
        assert (await c.get("/mcp")).status_code == 401
        assert (await c.get("/mcp", headers={"Authorization": "Bearer t"})).status_code == 200


async def test_background_reads_leave_room_for_approved_actions(gigsim):
    mcp_client.current_user.set("busy-user")
    reads = [await call("get_connects_balance") for _ in range(71)]
    assert not reads[69].isError and reads[70].isError and "rate limit" in reads[70].content[0].text
    assert not (await call("create_proposal_draft", proposal=P, idempotency_key="busy-1")).isError
    assert (await call("create_proposal_draft", proposal=P, idempotency_key="busy-2", dry_run=True)).isError  # a preview is background work
