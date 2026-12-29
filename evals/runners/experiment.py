"""Extension X2: two proposal strategies as an A/B test in GigSim: python -m evals.runners.experiment

Paired design: every job gets both strategies from separate users, and GigSim uses the same hidden random draw for
both, so only the letter differs. McNemar's exact test compares the pairs; a two-proportion z-test is also reported
because the live app splits jobs between strategies instead of pairing them.
"""
import asyncio
import math
import sys

from langgraph.checkpoint.memory import InMemorySaver

from agent.graphs.bid_graph import Deps, build_bid_graph
from evals.common import PERSONAS, dev, save, use_inprocess_gigsim
from evals.runners.decision_eval import run_job


def mcnemar(b: int, c: int) -> float:
    n = b + c
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2**n) if n else 1.0


def two_prop(x1, n1, x2, n2) -> float:
    p = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    return math.erfc(abs(x1 / n1 - x2 / n2) / se / math.sqrt(2)) if se else 1.0


async def main(n: int) -> None:
    sim = use_inprocess_gigsim()
    graph = build_bid_graph(Deps(), InMemorySaver())
    pairs = []
    for p in PERSONAS:
        for j, g in dev("holdout", persona=p, n=n, where=lambda g: g["bid"]):
            a = await run_job(graph, sim, j, g, "evidence_first", ":a")
            b = await run_job(graph, sim, j, g, "plan_first", ":b")
            if a["replied"] is not None and b["replied"] is not None:
                pairs.append((a["replied"], b["replied"], sim.prefs[j["job_id"]]["likes"]))
    m = len(pairs)
    ra, rb = sum(a for a, _, _ in pairs), sum(b for _, b, _ in pairs)
    only_a, only_b = sum(a and not b for a, b, _ in pairs), sum(b and not a for a, b, _ in pairs)
    seg = {s: {"n": sum(x[2] == s for x in pairs), "evidence_first": sum(x[0] for x in pairs if x[2] == s), "plan_first": sum(x[1] for x in pairs if x[2] == s)} for s in ("evidence", "plan")}
    res = {"pairs": m, "reply_rate": {"evidence_first": round(ra / m, 3), "plan_first": round(rb / m, 3)}, "only_evidence_first_replied": only_a, "only_plan_first_replied": only_b,
           "mcnemar_p": round(mcnemar(only_a, only_b), 4), "two_proportion_p": round(two_prop(ra, m, rb, m), 4), "replies_by_hidden_client_preference": seg}
    save("experiment", res)
    print(res)


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 40))
