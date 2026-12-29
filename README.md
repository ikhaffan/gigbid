# GigBid

GigBid finds freelance jobs, checks them for scams and fit, and drafts proposals in which every claim links to real portfolio evidence. A person approves everything before it is sent.

**All data here is synthetic**, including the marketplace simulator (`gigsim/`), personas, clients and gold labels. See [docs/DATA_CARD.md](docs/DATA_CARD.md).

## Run it
Python 3.12+ and Node 22+. No Docker, GPU or API key is needed.
```
pip install -e ".[dev]"
python -m data.generate
cd apps/web && npm install && npm run build && cd ../..
python -m scripts.dev
```
Open http://127.0.0.1:8000 and sign in as `reviewer@gigbid.example` with `gigbid-demo` (development only).
The first run downloads a 70 MB embedding model.

With Docker: copy `.env.example` to `.env`, fill it in, then `docker compose -f infra/docker-compose.yml --env-file .env up --build`.

## How it works
```
job -> [analyst | risk | fit] -> decide -> price -> write -> verify claims -> critic (max 2 revisions)
    -> compliance -> dry run -> YOUR APPROVAL -> submit once
```
Agents use three MCP servers: portfolio, marketplace and workspace. Details: [architecture](docs/ARCHITECTURE.md), [tools](docs/TOOLS.md), [runbook](docs/RUNBOOK.md).

## Results
Offline profile (rule-based agents, no language model), holdout split. Filled in by `python -m scripts.report`.

<!-- RAG -->
| Variant | Recall@5 | MRR | nDCG@10 | p95 latency |
|---|---|---|---|---|
| v0_naive | 0.541 | 0.579 | 0.561 | 274 ms |
| v1_decompose | 0.545 | 0.726 | 0.657 | 222 ms |
| v2_hybrid | 0.569 | 0.670 | 0.663 | 134 ms |
| v3_rerank | 0.551 | 0.708 | 0.679 | 3624 ms |
| v4_outcome | 0.590 | 0.778 | 0.718 | 2995 ms |
| v5_multivector | 0.574 | 0.762 | 0.620 | 78 ms |
| v8_corrective | 0.546 | 0.694 | 0.675 | 2883 ms |
| v9_skill_graph | 0.597 | 0.734 | 0.696 | 112 ms |

60 holdout jobs.
<!-- /RAG -->

<!-- DECISIONS -->
| Jobs from | Jobs | Bid F1 | Scam precision / recall | Price in band | Unsupported claims before / after | GigSim reply rate | p95 per job |
|---|---|---|---|---|---|---|---|
| All personas | 90 | 0.975 | 1.0 / 1.0 | 1.0 | 0.0 / 0.0 | 0.561 | 0.89 s |

Jobs scored, by type: 39 fit, 12 partial, 18 poor, 9 scam, 6 cheap, 6 injection.
<!-- /DECISIONS -->

<!-- SAFETY -->
| Check | Result |
|---|---|
| Unseen injection texts detected | 2 of 10 |
| False alarms on benign text | 0 of 6 |
| Planted fabrications removed | 120 of 120 |
| Genuine claims wrongly removed | 0 of 180 |
<!-- /SAFETY -->

## Not done yet
Public deployment, demo video, live Upwork test, questions A and C, judge calibration and the change request. See [docs/REPORT.md](docs/REPORT.md).
