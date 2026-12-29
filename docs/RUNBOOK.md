# Runbook
- **Start:** `python -m scripts.dev`. Data is in `var/`.
- **Stop the marketplace (demo):** end the process whose pid is printed for `mcp_servers.marketplace.server`. The banner appears, work queues, and it recovers after `python -m mcp_servers.marketplace.server --http`.
- **Crash drill:** `pytest tests/integration/test_crash_resume.py`.
- **Dead tasks:** rows in `tasks` with status `dead`. The job shows "Needs attention". Use "Analyse again".
- **Rate limit:** each user gets 100 marketplace calls a minute. 30 are reserved for approved actions, so background analysis cannot hold them up. Work over the limit stays queued.
- **Schedules:** GigSim every 5 minutes. Live mode every 4 hours: a few reads per day per search, far below a person's browsing.
- **Models:** `MODEL_PROFILE=open` uses Ollama. On a CPU laptop expect minutes per proposal.
- **Connect Upwork:** `python -m apps.api.auth.oauth u1`, then `MARKETPLACE_MODE=upwork_live`. Untested against the real server.
