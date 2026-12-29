"""The live adapter against a fake MCP server. The real Upwork server has not been tested."""
import pytest
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session as connect

from agent.marketplace_port import MarketplaceRejected
from mcp_servers.marketplace.adapters.upwork_live import UpworkLiveAdapter

fake = FastMCP("fake-upwork")


@fake.tool()
def search_jobs(query: str, limit: int) -> list[dict]:
    return [{"job_id": "1", "title": query}]


async def test_port_maps_to_mcp_tools():
    a = UpworkLiveAdapter("u1", session_factory=lambda: connect(fake))
    assert await a.search_jobs("react") == [{"job_id": "1", "title": "react"}]


async def test_unknown_tool_names_fail_loudly():
    with pytest.raises(MarketplaceRejected, match="upwork_tool_map"):
        await UpworkLiveAdapter("u1", session_factory=lambda: connect(fake)).check_tools()


async def test_live_mode_never_submits_by_itself():
    r = await UpworkLiveAdapter("u1", session_factory=lambda: connect(fake)).submit_proposal(1, "key")
    assert r["status"] == "awaiting_confirmation_on_upwork"


async def test_oauth_tokens_are_encrypted():
    from mcp.shared.auth import OAuthToken

    from apps.api import db
    from apps.api.auth.oauth import EncryptedStorage

    s = EncryptedStorage("u1")
    await s.set_tokens(OAuthToken(access_token="super-secret", token_type="Bearer"))
    assert "super-secret" not in db.one(db.oauth_tokens.select())["blob"]
    assert (await s.get_tokens()).access_token == "super-secret" and await EncryptedStorage("u2").get_tokens() is None
