from mcp.shared.memory import create_connected_server_and_client_session as connect

from mcp_servers.portfolio.server import mcp


async def test_tools_listed_with_annotations_and_schemas():
    async with connect(mcp) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        prompts = {p.name for p in (await c.list_prompts()).prompts}
    assert set(tools) == {"search_evidence", "get_case_study", "list_skills"}
    assert all(t.annotations.readOnlyHint and t.inputSchema for t in tools.values())
    assert {"answer_screening_question", "draft_cover_letter"} <= prompts


async def test_search_evidence_and_resource():
    async with connect(mcp) as c:
        r = await c.call_tool("search_evidence", {"requirement": "Celery", "k": 3, "freelancer_id": "ai_engineer"})
        res = await c.read_resource("portfolio://case/ai_engineer-p01-case")
        bad = await c.call_tool("search_evidence", {"requirement": "Celery", "k": 99})
    items = r.structuredContent["items"]
    assert len(items) == 3 and any("Celery" in i["skills"] for i in items)
    assert "ai_engineer-p01" in res.contents[0].text
    assert bad.isError  # k is limited by the schema
