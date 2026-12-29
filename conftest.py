"""Tests run offline: hashed embeddings, no model, in-process MCP servers and a temporary data folder."""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="gigbid-test-")
os.environ.update(GIGBID_EMBEDDINGS="hash", MODEL_PROFILE="offline", MCP_TRANSPORT="inproc", GIGBID_VAR=_tmp, AUDIT_LOG=f"{_tmp}/audit.jsonl", WORKSPACE_DB=f"{_tmp}/workspace.db", APP_ENV="development")
os.environ.pop("DATABASE_URL", None)

import httpx
import pytest


@pytest.fixture
def gigsim():
    """A fresh in-process GigSim behind the real adapter and MCP server."""
    from gigsim.app import create_app
    from gigsim.sim import Sim
    from mcp_servers import common
    from mcp_servers.marketplace.adapters.gigsim import GigSimAdapter

    common._hits.clear()
    app = create_app(Sim(), rate_per_min=10**6)
    GigSimAdapter.transport = httpx.ASGITransport(app=app)
    yield app
    GigSimAdapter.transport = None
