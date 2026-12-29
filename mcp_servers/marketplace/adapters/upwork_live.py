"""Live Upwork adapter (A4): the official MCP server over Streamable HTTP with OAuth 2.1.

STATUS: tested only against a fake MCP server (tests/unit/test_upwork_adapter.py). It has never been
connected to a real Upwork account, and `upwork_tool_map` in config.yaml holds assumed tool names:
`check_tools()` fails loudly if the real server names them differently. No scraping, no browser automation.
"""
import json
from typing import Any

from agent.config import load_config
from agent.marketplace_port import MarketplaceRejected, MarketplaceUnavailable


class UpworkLiveAdapter:
    def __init__(self, user: str = "anon", session_factory=None):
        cfg = load_config()["marketplace"]
        self.user, self.url, self.map = user, cfg["upwork_url"], cfg["upwork_tool_map"]
        self.session_factory = session_factory or self._session

    def _session(self):
        from langchain_mcp_adapters.client import MultiServerMCPClient

        from apps.api.auth.oauth import upwork_provider

        client = MultiServerMCPClient({"upwork": {"transport": "streamable_http", "url": self.url, "auth": upwork_provider(self.user, self.url)}})
        return client.session("upwork")

    async def check_tools(self) -> list[str]:
        async with self.session_factory() as s:
            have = {t.name for t in (await s.list_tools()).tools}
        missing = sorted(set(self.map.values()) - have)
        if missing:
            raise MarketplaceRejected(f"Upwork MCP does not offer {missing}; update marketplace.upwork_tool_map")
        return sorted(have)

    async def _call(self, op: str, **args) -> Any:
        try:
            async with self.session_factory() as s:
                r = await s.call_tool(self.map[op], args)
        except Exception as e:
            raise MarketplaceUnavailable(f"Upwork MCP unavailable: {type(e).__name__}") from e
        if r.isError:
            raise MarketplaceRejected(r.content[0].text if r.content else op)
        data = r.structuredContent if r.structuredContent is not None else json.loads(r.content[0].text)
        return data["result"] if isinstance(data, dict) and set(data) == {"result"} else data

    async def search_jobs(self, query="", category=None, limit=50):
        return await self._call("search_jobs", query=query, limit=limit)

    async def get_job(self, job_id):
        return await self._call("get_job", job_id=job_id)

    async def get_client_history(self, client_id):
        return await self._call("get_client_history", client_id=client_id)

    async def get_price_stats(self, category, duration_days):
        return {"category": category, "duration_days": duration_days, "n": 0, "p25": None, "median": None, "p75": None}

    async def get_connects_balance(self):
        return await self._call("get_connects_balance")

    async def list_messages(self, conversation_id=None, after=0):
        return await self._call("list_messages", conversation_id=conversation_id)

    async def list_events(self, after=0):
        return []

    async def create_proposal_draft(self, payload, idempotency_key, dry_run=False):
        if dry_run:
            return {"dry_run": True, "would_send": payload, "connects_cost": payload.get("connects_cost", 0)}
        return await self._call("create_proposal_draft", idempotency_key=idempotency_key, **payload)

    async def submit_proposal(self, proposal_id, idempotency_key):
        # The user confirms on Upwork itself; GigBid stops at the draft.
        return {"proposal_id": proposal_id, "status": "awaiting_confirmation_on_upwork", "connects_spent": 0}

    async def send_message(self, conversation_id, text, idempotency_key):
        return await self._call("send_message", conversation_id=conversation_id, text=text, idempotency_key=idempotency_key)
