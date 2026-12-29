from mcp.shared.memory import create_connected_server_and_client_session as connect

from agent import mcp_client
from mcp_servers.workspace.server import mcp


async def test_hold_takes_the_slot_once():
    mcp_client.current_user.set("cal-user")
    async with connect(mcp) as c:
        slots = (await c.call_tool("find_free_slots", {"days": 3})).structuredContent["result"]
        a = {"start": slots[0]["start"], "title": "Interview", "idempotency_key": "conv-1:1"}
        h1 = (await c.call_tool("create_interview_hold", a)).structuredContent
        h2 = (await c.call_tool("create_interview_hold", a)).structuredContent
        after = (await c.call_tool("find_free_slots", {"days": 3})).structuredContent["result"]
    assert h1["hold_id"] == h2["hold_id"] and h2["replayed"]
    assert slots[0]["start"] not in {s["start"] for s in after}
