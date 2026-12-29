# MCP tools
Over HTTP every server needs a bearer token (`MCP_SERVICE_TOKEN`). Over stdio they run locally without one.

| Tool | Server | Access | Annotations |
|---|---|---|---|
| search_evidence, get_case_study, list_skills | portfolio | read | readOnly, idempotent |
| search_jobs, get_job, get_client_history, get_price_stats, get_connects_balance, list_messages, list_events | marketplace | read | readOnly, idempotent, openWorld |
| create_proposal_draft | marketplace | write, dry_run | idempotent |
| submit_proposal | marketplace | write, spends Connects | destructive, idempotent |
| send_message | marketplace | write, dry_run | destructive, idempotent |
| find_free_slots | workspace | read | readOnly |
| create_interview_hold | workspace | write | idempotent |
| create_email_draft | workspace | write | none |

Portfolio resources: `portfolio://case/{id}`, `portfolio://proposal/{id}`. Prompts: `answer_screening_question`, `draft_cover_letter`.

Use your own portfolio in Claude Desktop: run `python -m mcp_servers.portfolio.server` with `PORTFOLIO_FILE=/path/to/items.json`.

Third party: **Upwork MCP** is the platform's own server, so it is the only permitted automation path. The adapter is tested against a fake server only, and its tool names are assumptions. **GitHub MCP** ingestion is not implemented.
