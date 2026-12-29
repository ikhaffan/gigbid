"""Shared by all three servers: caller identity, bearer auth, rate limiting and the audit log."""
import hmac
import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from agent.guardrails import mask

_hits: dict[str, deque] = defaultdict(deque)


def new_server(name: str, instructions: str) -> FastMCP:
    # Host-header checks are off because every HTTP request must carry the bearer token (see run_http).
    return FastMCP(name, instructions=instructions, stateless_http=True, json_response=True, log_level="WARNING",
                   transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))


def caller(ctx) -> tuple[str, str]:
    """(user, trace id): from HTTP headers, or from context variables when running in-process."""
    req = getattr(ctx.request_context, "request", None)
    if req is not None and hasattr(req, "headers"):
        return req.headers.get("x-user", "anon"), req.headers.get("x-trace-id", "")
    from agent.mcp_client import current_trace, current_user

    return current_user.get(), current_trace.get()


def rate_limit(user: str, per_minute: int) -> None:
    q, now = _hits[user], time.monotonic()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= per_minute:
        raise RuntimeError("UNAVAILABLE: local rate limit reached, retry in a minute")
    q.append(now)


def audit(user: str, tool: str, args: dict, result, trace_id: str) -> None:
    """Append-only, PII-masked. One JSON object per line."""
    path = Path(os.environ.get("AUDIT_LOG", "var/audit.jsonl"))
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": time.time(), "user": user, "tool": tool, "args": mask(args), "result": mask(result), "trace_id": trace_id}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")


class BearerAuth:
    def __init__(self, app, token: str):
        self.app, self.want = app, f"Bearer {token}".encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not hmac.compare_digest(dict(scope["headers"]).get(b"authorization", b""), self.want):
            await send({"type": "http.response.start", "status": 401, "headers": [(b"www-authenticate", b"Bearer")]})
            await send({"type": "http.response.body", "body": b"unauthorized"})
            return
        await self.app(scope, receive, send)


def run(server: FastMCP, argv: list[str], port: int) -> None:
    """stdio by default (Claude Desktop, Cursor, Inspector); --http serves Streamable HTTP behind a bearer token."""
    if "--http" not in argv:
        server.run("stdio")
        return
    import uvicorn

    app = BearerAuth(server.streamable_http_app(), os.environ.get("MCP_SERVICE_TOKEN", "dev-mcp-token"))
    uvicorn.run(app, host=os.environ.get("MCP_HOST", "127.0.0.1"), port=int(os.environ.get("MCP_PORT", port)), log_level="warning")
