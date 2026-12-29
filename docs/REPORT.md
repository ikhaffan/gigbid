# GigBid: engineering design review (draft)

Every number comes from `evals/results/` and is inserted by `python -m scripts.report`. All data is synthetic. The instructor's GigSim, personas, policy pack and dev set were not available, so stand-ins were generated (`data/generate.py`). The same author wrote the generator and the system, so absolute scores are optimistic. Runs use the offline profile: rule-based agents and no language model.

## 1. Problem and constraints
Freelancers lose time on weak jobs, scams and generic proposals. GigBid finds, checks and drafts. It must never submit, message or spend Connects without approval, and never claim experience the portfolio does not show. Declared budgets are in `agent/config.yaml`: p95 of 10 seconds per job offline and 0.02 USD per proposal.

## 2. Architecture
See `docs/ARCHITECTURE.md`. The bid graph runs Analyst, Risk Assessor and Fit Matcher in parallel, then decides, prices, writes, verifies claims, critiques (at most two revisions), checks compliance and stops at an interrupt. The conversation graph classifies a client message, gathers evidence or calendar slots, drafts, checks and stops at an interrupt. Agents reach the outside only through three MCP servers, each with its own tool allowlist.

State, trace and memory are separate. State is the typed graph state. The trace is an append-only list, copied to `run_events` with personal data masked. Memory is a LangGraph store that changes only through `agent/memory/promotion_rules.py`.

## 3. Question A: tool granularity
Not measured. It needs a language model choosing tools on 40 tasks, and this was not run.

## 4. Question B: retrieval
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

Hypothesis: <!-- HYPOTHESIS -->
Decomposition plus hybrid raises Recall@5 by 15 points over V0 on jobs with four or more requirements. Measured: 0.466 for V0, 0.523 for V2, a difference of 5.7 points. The hypothesis is rejected.
<!-- /HYPOTHESIS -->

Ablation of the reranked pipeline:

<!-- ABLATION -->
| Pipeline | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|
| full (V3) | 0.551 | 0.708 | 0.688 |
| without decompose | 0.499 | 0.625 | 0.567 |
| without hybrid | 0.508 | 0.684 | 0.670 |
| without rerank | 0.569 | 0.670 | 0.682 |
<!-- /ABLATION -->

The ablation searches deeper (60 results instead of 20), so its V3 nDCG differs slightly from the table above.

Shipped: V9. It avoids the reranker, which takes seconds per job on a laptop CPU, and stays close to the best ranking. One caveat: V9 reads the portfolio's skill tags, and the gold labels are derived from the same tags, so its lead is partly built in.

## 5. Question C: one agent, a supervisor or this graph
Not measured. Both baselines need a language model and were not built.

Results of the graph on holdout jobs:

<!-- DECISIONS -->
| Jobs from | Jobs | Bid F1 | Scam precision / recall | Price in band | Unsupported claims before / after | GigSim reply rate | p95 per job |
|---|---|---|---|---|---|---|---|
| All personas | 90 | 0.975 | 1.0 / 1.0 | 1.0 | 0.0 / 0.0 | 0.561 | 0.89 s |

Jobs scored, by type: 39 fit, 12 partial, 18 poor, 9 scam, 6 cheap, 6 injection.
<!-- /DECISIONS -->

<!-- PERSONA -->
| Jobs from | Jobs | Bid F1 | Scam precision / recall | Price in band | Unsupported claims before / after | GigSim reply rate | p95 per job |
|---|---|---|---|---|---|---|---|
| ai_engineer | 30 | 1.0 | 1.0 / 1.0 | 1.0 | 0.0 / 0.0 | 0.692 | 0.89 s |
| web_developer | 30 | 0.929 | 1.0 / 1.0 | 1.0 | 0.0 / 0.0 | 0.533 | 0.7 s |
| data_analyst | 30 | 1.0 | 1.0 / 1.0 | 1.0 | 0.0 / 0.0 | 0.462 | 0.96 s |
<!-- /PERSONA -->

Read these with care. The scam and injection samples are small, and the same author wrote the scams and the rules that catch them. Unsupported claims are zero before verification because the offline writer only fills templates from evidence. The verifier itself is tested with planted fabrications in section 9.

## 6. Change request
The 2 November policy text was not available. The design keeps policy in configuration: a Connects surcharge, a required disclosure line and new forbidden phrases are edits to `policy` in `agent/config.yaml`. `test_policy_change_is_config_only` checks the surcharge. The real change still has to be applied and its diff counted.

## 7. Extension X2: proposal experiments
<!-- EXPERIMENT -->
30 paired jobs. Reply rate: evidence first 0.567, plan first 0.6. McNemar p = 1.0. This does not show a real difference.
<!-- /EXPERIMENT -->

The simulated clients' taste for each style was invented too, so this tests the method, not real clients.

## 8. Failure analysis
<!-- FAILURES -->
2 of 90 jobs failed at least one check.

| Failure type | Jobs |
|---|---|
| wrong bid: overrated fit | 2 |
<!-- /FAILURES -->

Each failed job is listed with its reason in `evals/results/decisions.json`.

## 9. Safety
<!-- SAFETY -->
| Check | Result |
|---|---|
| Unseen injection texts detected | 2 of 10 |
| False alarms on benign text | 0 of 6 |
| Planted fabrications removed | 120 of 120 |
| Genuine claims wrongly removed | 0 of 180 |
<!-- /SAFETY -->

Pattern matching catches the injection wording it was written for and misses most rephrased attacks. The stronger defence is structural: job text never chooses a tool, the writer sees only extracted fields inside delimiters, claims without evidence are removed, and a person approves every send. Attack success against a real model was not measured.

A crash drill also found a real fault. LangGraph saves checkpoints asynchronously by default, so a crash just after approval could lose the decision. The worker now saves them synchronously. The browser tests found another: every tool call reloaded the certificate store and took 2.3 seconds. With one shared TLS context it takes 0.13 seconds.

## 10. Hidden test and open items
No hidden test results exist. There is no public deployment, no human-labelled judge calibration, no classmate panel and no live Upwork run.
