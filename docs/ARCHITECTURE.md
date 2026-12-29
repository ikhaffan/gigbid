# Architecture
```
web (React) -> API (FastAPI) -> tasks table -> worker -> LangGraph graphs -> MCP client (allowlist per agent)
                    ^                            |            |                 |-> marketplace MCP -> GigSim | Upwork
                    |-- SSE from run_events <----|       checkpoints            |-> portfolio MCP   -> retriever
                                                          and memory            |-> workspace MCP   -> local calendar
```
| Agent | Why it exists | Tools |
|---|---|---|
| Scout | Finds jobs, drops reposts by content fingerprint | search_jobs, get_job |
| Job Analyst | Turns a post into a JobSpec, including needs that are only implied | none |
| Risk Assessor | Flags scams and injected instructions | get_client_history |
| Fit Matcher | Maps each requirement to evidence | search_evidence |
| Pricing Strategist | Decides and prices | get_price_stats, get_connects_balance |
| Writer, Critic, Compliance | Draft, review, enforce policy | none at run time |
| Submitter | Runs only after approval | create_proposal_draft, submit_proposal |
| Client Liaison | Drafts replies | list_messages, search_evidence, workspace tools, send_message |

- **Exactly once:** tasks are delivered at least once. Every write has an idempotency key of user and job, and GigSim stores the result with the side effect.
- **Outage:** the MCP client raises `MarketplaceUnavailable`, the worker requeues the task without using an attempt, and the UI shows a banner.
- **Storage:** SQLite files in `var/` by default, Postgres when `DATABASE_URL` is set. The Postgres and Redis paths have not been run yet.
