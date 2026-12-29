"""The only way agents reach the outside world: MCP tools, filtered per agent (A6).

MCP_TRANSPORT=inproc  servers run inside this process over in-memory MCP sessions (tests, evals)
MCP_TRANSPORT=http    MultiServerMCPClient over Streamable HTTP with a bearer token (dev, Docker)
"""
import asyncio
import json
import os
from contextlib import asynccontextmanager
from contextvars import ContextVar

from agent.config import load_config
from agent.http import mcp_http_client
from agent.marketplace_port import MarketplaceRejected, MarketplaceUnavailable

ALLOW: dict[str, set[str]] = {  # least privilege: anything not listed is refused before it leaves the client
    "scout": {"search_jobs", "get_job"},
    "job_analyst": set(),
    "risk_assessor": {"get_client_history"},
    "fit_matcher": {"search_evidence"},
    "pricing_strategist": {"get_price_stats", "get_connects_balance"},
    "proposal_writer": {"search_evidence", "get_case_study"},
    "critic": {"get_case_study"},
    "compliance_guard": set(),
    "submitter": {"create_proposal_draft", "submit_proposal"},  # runs only after the approval interrupt
    "client_liaison": {"list_messages", "search_evidence", "find_free_slots", "create_interview_hold", "create_email_draft", "send_message"},
    "sync": {"list_messages", "list_events", "get_connects_balance"},
}
SERVER_OF = {**{t: "portfolio" for t in ("search_evidence", "get_case_study", "list_skills")},
             **{t: "workspace" for t in ("find_free_slots", "create_interview_hold", "create_email_draft")}}
PORTS = {"marketplace": 8101, "portfolio": 8102, "workspace": 8103}
current_user: ContextVar[str] = ContextVar("gigbid_user", default="anon")
current_trace: ContextVar[str] = ContextVar("gigbid_trace", default="")


class ToolNotAllowed(PermissionError):
    pass


@asynccontextmanager
async def _session(server: str):
    if os.environ.get("MCP_TRANSPORT", "inproc") == "inproc":
        from importlib import import_module

        from mcp.shared.memory import create_connected_server_and_client_session

        async with create_connected_server_and_client_session(import_module(f"mcp_servers.{server}.server").mcp) as s:
            yield s
        return
    from langchain_mcp_adapters.client import MultiServerMCPClient

    url = os.environ.get(f"{server.upper()}_MCP_URL", f"http://127.0.0.1:{PORTS[server]}/mcp")
    headers = {"Authorization": f"Bearer {os.environ.get('MCP_SERVICE_TOKEN', 'dev-mcp-token')}", "X-User": current_user.get(), "X-Trace-Id": current_trace.get()}
    async with MultiServerMCPClient({server: {"transport": "streamable_http", "url": url, "headers": headers, "httpx_client_factory": mcp_http_client}}).session(server) as s:
        yield s


def _leaf(e: BaseException) -> BaseException:
    while isinstance(e, BaseExceptionGroup):
        e = e.exceptions[0]
    return e


async def call(agent: str, tool: str, **args):
    if tool not in ALLOW.get(agent, set()):
        raise ToolNotAllowed(f"{agent} may not call {tool}")
    server, cfg = SERVER_OF.get(tool, "marketplace"), load_config()["marketplace"]
    last = "no answer"
    for attempt in range(cfg["retries"]):  # every write carries an idempotency key, so a retry is safe
        try:
            async with asyncio.timeout(cfg["timeout_s"] + 20):
                async with _session(server) as s:
                    r = await s.call_tool(tool, args)
            break
        except Exception as e:  # noqa: BLE001 - transport errors arrive wrapped in exception groups
            last = type(_leaf(e)).__name__
            if attempt < cfg["retries"] - 1:
                await asyncio.sleep(0.3 * 2**attempt)
    else:
        raise MarketplaceUnavailable(f"{server} MCP server unavailable ({last})")
    if r.isError:
        msg = r.content[0].text if r.content else "tool error"
        raise (MarketplaceUnavailable if "UNAVAILABLE" in msg else MarketplaceRejected)(msg)
    data = r.structuredContent if r.structuredContent is not None else json.loads(r.content[0].text)
    return data["result"] if isinstance(data, dict) and set(data) == {"result"} else data


class McpMarketplace:
    """MarketplacePort over MCP. `agent` decides which of these calls are allowed."""

    def __init__(self, agent: str):
        self.agent = agent

    async def search_jobs(self, query="", category=None, limit=50):
        return await call(self.agent, "search_jobs", query=query, category=category, limit=limit)

    async def get_job(self, job_id):
        return await call(self.agent, "get_job", job_id=job_id)

    async def get_client_history(self, client_id):
        return await call(self.agent, "get_client_history", client_id=client_id)

    async def get_price_stats(self, category, duration_days):
        return await call(self.agent, "get_price_stats", category=category, duration_days=duration_days)

    async def get_connects_balance(self):
        return await call(self.agent, "get_connects_balance")

    async def list_messages(self, conversation_id=None, after=0):
        return await call(self.agent, "list_messages", conversation_id=conversation_id, after=after)

    async def list_events(self, after=0):
        return await call(self.agent, "list_events", after=after)

    async def create_proposal_draft(self, payload, idempotency_key, dry_run=False):
        return await call(self.agent, "create_proposal_draft", proposal=payload, idempotency_key=idempotency_key, dry_run=dry_run)

    async def submit_proposal(self, proposal_id, idempotency_key):
        return await call(self.agent, "submit_proposal", proposal_id=str(proposal_id), idempotency_key=idempotency_key)

    async def send_message(self, conversation_id, text, idempotency_key, dry_run=False):
        return await call(self.agent, "send_message", conversation_id=conversation_id, text=text, idempotency_key=idempotency_key, dry_run=dry_run)


class McpPortfolio:
    def __init__(self, agent: str = "fit_matcher"):
        self.agent = agent

    async def search(self, query, k=5, freelancer_id=None, **_):
        res = await call(self.agent, "search_evidence", requirement=query, k=k, freelancer_id=freelancer_id)
        return [{**i, "text": i["snippet"]} for i in res["items"]]
