"""Fails when a tool's name, schema or annotations change. Intended change? Run: UPDATE_SNAPSHOTS=1 pytest tests/contract"""
import json
import os
from importlib import import_module
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect

SNAP = Path(__file__).parent / "snapshots"


@pytest.mark.parametrize("name", ["portfolio", "marketplace", "workspace"])
async def test_schema_snapshot(name):
    async with connect(import_module(f"mcp_servers.{name}.server").mcp) as c:
        now = {t.name: {"input": t.inputSchema, "output": t.outputSchema, "annotations": t.annotations.model_dump(exclude_none=True)} for t in (await c.list_tools()).tools}
    f = SNAP / f"{name}.json"
    if os.environ.get("UPDATE_SNAPSHOTS"):
        SNAP.mkdir(exist_ok=True)
        f.write_text(json.dumps(now, indent=1, sort_keys=True), encoding="utf-8")
    assert json.loads(f.read_text(encoding="utf-8")) == json.loads(json.dumps(now))
