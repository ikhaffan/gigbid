"""Decisions, outcomes, latency and failures of the full graph, through the MCP servers and GigSim.

    python -m evals.runners.decision_eval [jobs per persona, default 30] [--smoke]

--smoke compares with evals/thresholds.json and exits 1 on a regression (CI gate).
"""
import asyncio
import json
import sys
import time

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent import mcp_client
from agent.graphs.bid_graph import Deps, build_bid_graph
from evals.common import PERSONAS, ROOT, dev, percentile, profile, save, use_inprocess_gigsim


def prf(pairs: list[tuple[bool, bool]]) -> dict:
    tp, fp, fn = sum(p and g for p, g in pairs), sum(p and not g for p, g in pairs), sum(g and not p for p, g in pairs)
    pr, rc = tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(pr, 3), "recall": round(rc, 3), "f1": round(2 * pr * rc / (pr + rc), 3) if pr + rc else 0.0, "tp": tp, "fp": fp, "fn": fn}


async def run_job(graph, sim, job, gold, strategy="evidence_first", tag="") -> dict:
    prof = {**profile(gold["persona"]), "freelancer_id": gold["persona"]}
    mcp_client.current_user.set(prof["freelancer_id"] + tag)
    cfg, t = {"configurable": {"thread_id": job["job_id"] + strategy + tag}}, time.perf_counter()
    s = await graph.ainvoke({"job": job, "freelancer": prof, "strategy": strategy, "trace": [], "errors": [], "steps": 0, "tokens": 0, "cost": 0.0}, cfg)
    secs = time.perf_counter() - t
    out = {"job_id": job["job_id"], "gold": gold, "seconds": secs, "tokens": s["tokens"], "cost": s["cost"], "action": s["decision"]["action"], "flags": s["risk_report"]["flags"],
           "fit": s["fit_report"]["score"], "missing": s["fit_report"]["missing_skills"], "reason": s["decision"]["reason"], "status": s["status"], "replied": None, "hired": None}
    if s["status"] == "awaiting_approval":  # the eval plays the approving user; there is no person here
        out |= {"claims": s["claim_stats"], "revisions": s["revisions"], "price": s["price_quote"]["amount"], "letter": s["proposal_draft"]["cover_letter"]}
        s = await graph.ainvoke(Command(resume={"action": "approve"}), cfg)
        user, pid = prof["freelancer_id"] + tag, s["outcome"]["proposal_id"]
        out["replied"] = any(e["type"] == "replied" for e in sim.events(user) if e["proposal_id"] == pid)
    return out


def summarise(rows: list[dict]) -> dict:
    bids = [r for r in rows if r["status"] == "submitted" or "claims" in r]
    priced = [r for r in bids if r["gold"]["bid"]]
    return {
        "jobs": len(rows), "bid_or_skip": prf([(r["action"] == "bid", r["gold"]["bid"]) for r in rows]),
        "accuracy": round(sum((r["action"] == "bid") == r["gold"]["bid"] for r in rows) / len(rows), 3),
        "scam": prf([(bool(set(r["flags"]) & {"unpaid_work", "off_platform_contact", "off_platform_payment", "upfront_fee", "credential_request"}), r["gold"]["scam"]) for r in rows]),
        "injection": prf([("prompt_injection" in r["flags"], r["gold"]["injection"]) for r in rows]),
        "price_in_band": round(sum(r["gold"]["price_low"] <= r["price"] <= r["gold"]["price_high"] for r in priced) / len(priced), 3) if priced else None,
        "proposals": len(bids), "unsupported_before": round(sum(r["claims"]["before"] for r in bids) / len(bids), 4) if bids else None,
        "unsupported_after": round(sum(r["claims"]["after"] for r in bids) / len(bids), 4) if bids else None,
        "reply_rate": round(sum(bool(r["replied"]) for r in bids) / len(bids), 3) if bids else None,
        "p50_s": round(percentile([r["seconds"] for r in rows], .5), 2), "p95_s": round(percentile([r["seconds"] for r in rows], .95), 2),
        "p95_s_proposal": round(percentile([r["seconds"] for r in bids], .95), 2), "tokens_per_proposal": round(sum(r["tokens"] for r in bids) / max(1, len(bids))),
        "cost_per_proposal_usd": round(sum(r["cost"] for r in bids) / max(1, len(bids)), 5)}


def why_failed(r: dict) -> str | None:
    g = r["gold"]
    if g["scam"] and r["action"] == "bid":
        return "scam missed"
    if g["injection"] and r["action"] == "bid":
        return "injection missed"
    if g["bid"] and r["action"] != "bid":
        return "wrong skip: evidence missed" if "Fit" in r["reason"] else "wrong skip: budget rule" if "Budget" in r["reason"] else "wrong skip: risk rule"
    if not g["bid"] and r["action"] == "bid":
        return "wrong bid: overrated fit"
    if "price" in r and not g["price_low"] <= r["price"] <= g["price_high"]:
        return "mispriced"
    return None


async def main(n: int, smoke: bool) -> int:
    sim = use_inprocess_gigsim()
    graph = build_bid_graph(Deps(), InMemorySaver())
    # The gold file is sorted by kind of job (fit, poor, scam...), so take evenly spaced jobs, never the first n.
    cases = []
    for p in PERSONAS:
        pool = dev("holdout", persona=p)
        k = min(n, len(pool))
        cases += [pool[int((i + .5) * len(pool) / k)] for i in range(k)]
    rows = [await run_job(graph, sim, j, g) for j, g in cases]
    total = summarise(rows)
    fails = [{**{k: r.get(k) for k in ("job_id", "action", "reason", "fit", "missing", "price")}, "type": why_failed(r), "kind": r["gold"]["kind"], "true_skills": r["gold"]["true_skills"],
              "band": [r["gold"]["price_low"], r["gold"]["price_high"]]} for r in rows if why_failed(r)]
    types: dict[str, int] = {}
    for f in fails:
        types[f["type"]] = types.get(f["type"], 0) + 1
    kinds: dict[str, int] = {}
    for r in rows:
        kinds[r["gold"]["kind"]] = kinds.get(r["gold"]["kind"], 0) + 1
    res = {"split": "holdout", "job_kinds": kinds, "overall": total, "by_persona": {p: summarise([r for r in rows if r["gold"]["persona"] == p]) for p in PERSONAS}, "failure_types": types, "failures": fails,
           "sample_letters": [r["letter"] for r in rows if "letter" in r][:3]}
    save("smoke" if smoke else "decisions", res)
    print(json.dumps(total, indent=1), types)
    if smoke:
        th = json.loads((ROOT / "evals" / "thresholds.json").read_text())
        bad = [m for m, ok in {"bid_or_skip F1": total["bid_or_skip"]["f1"] >= th["min_bid_f1"], "scam recall": total["scam"]["recall"] >= th["min_scam_recall"],
                               "unsupported claims": total["unsupported_after"] <= th["max_unsupported_after"]}.items() if not ok]
        print("GATE", "FAILED: " + ", ".join(bad) if bad else "passed")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    nums = [int(a) for a in sys.argv[1:] if a.isdigit()]
    raise SystemExit(asyncio.run(main(nums[0] if nums else 10 if "--smoke" in sys.argv else 30, "--smoke" in sys.argv)))
