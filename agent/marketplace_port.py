"""R1: the single marketplace interface. Adapters: GigSim, live Upwork, sample (switched by config).

The adapters are used by the Marketplace MCP server only. Agents reach the same interface through
`agent.mcp_client.McpMarketplace`, so they always go through an MCP tool.
"""
from typing import Any, Protocol


class MarketplaceUnavailable(RuntimeError):
    """The marketplace cannot be reached: the UI shows a banner and the work is queued (A6)."""


class MarketplaceRejected(RuntimeError):
    """The marketplace answered and refused (for example not enough Connects). Retrying will not help."""


class MarketplacePort(Protocol):
    async def search_jobs(self, query: str = "", category: str | None = None, limit: int = 50) -> list[dict[str, Any]]: ...
    async def get_job(self, job_id: str) -> dict[str, Any]: ...
    async def get_client_history(self, client_id: str) -> dict[str, Any]: ...
    async def get_price_stats(self, category: str, duration_days: int) -> dict[str, Any]: ...
    async def get_connects_balance(self) -> dict[str, Any]: ...
    async def list_messages(self, conversation_id: str | None = None, after: int = 0) -> list[dict[str, Any]]: ...
    async def list_events(self, after: int = 0) -> list[dict[str, Any]]: ...
    async def create_proposal_draft(self, payload: dict[str, Any], idempotency_key: str, dry_run: bool = False) -> dict[str, Any]: ...
    async def submit_proposal(self, proposal_id: int | str, idempotency_key: str) -> dict[str, Any]: ...
    async def send_message(self, conversation_id: str, text: str, idempotency_key: str) -> dict[str, Any]: ...


def get_marketplace(mode: str | None = None, user: str = "anon") -> MarketplacePort:
    from agent.config import load_config

    mode = mode or load_config()["marketplace"]["mode"]
    if mode == "sample":
        from mcp_servers.marketplace.adapters.sample import SampleAdapter

        return SampleAdapter()
    if mode == "gigsim":
        from mcp_servers.marketplace.adapters.gigsim import GigSimAdapter

        return GigSimAdapter(user=user)
    if mode == "upwork_live":
        from mcp_servers.marketplace.adapters.upwork_live import UpworkLiveAdapter

        return UpworkLiveAdapter(user=user)
    raise ValueError(f"unknown marketplace mode {mode}")
