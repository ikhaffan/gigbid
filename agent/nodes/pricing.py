"""Pricing Strategist: decide bid/skip/watch and price from market statistics, the budget and the user's floor."""
from agent.config import load_config
from agent.handoffs import BidDecision, FitReport, JobSpec, PriceQuote, RiskReport


def connects_cost(job: dict) -> int:
    rule = load_config()["policy"]["connects_surcharge"]
    extra = rule["extra"] if rule["min_budget"] is not None and (job.get("budget") or {}).get("max", 0) >= rule["min_budget"] else 0
    return int(job.get("connects_cost", 0)) + extra


def decide(risk: RiskReport, fit: FitReport, spec: JobSpec, freelancer: dict, stats: dict | None = None, connects_left: int | None = None, cost: int = 0) -> BidDecision:
    th = load_config()["thresholds"]
    if risk.injection_detected or risk.score > th["maximum_risk_score"]:
        return BidDecision(action="skip", reason=f"Risk {risk.score}. {risk.explanation}")
    if fit.score < th["watch_fit_score"]:
        return BidDecision(action="skip", reason=f"Fit {fit.score} is too low. {'; '.join(fit.reasons)}")
    hi, floor, med = spec.budget_max or 0, freelancer.get("minimum_project_budget_usd", 0), (stats or {}).get("median")
    if hi < floor or (med and hi < th["minimum_budget_ratio"] * med):
        return BidDecision(action="skip", reason=f"Budget ceiling ${hi:.0f} is below your floor ${floor} or far below the market median {med or 'n/a'}")
    if fit.score < th["minimum_fit_score"]:
        return BidDecision(action="watch", reason=f"Fit {fit.score} is borderline. {'; '.join(fit.reasons)}")
    if connects_left is not None and cost > connects_left:
        return BidDecision(action="watch", reason=f"Costs {cost} Connects but only {connects_left} are left in this week's budget")
    return BidDecision(action="bid", reason=f"Fit {fit.score}, risk {risk.score}")


def price(spec: JobSpec, freelancer: dict, job: dict, stats: dict | None = None) -> PriceQuote:
    floor, lo, hi = float(freelancer.get("minimum_project_budget_usd", 0)), spec.budget_min or 0.0, spec.budget_max or 0.0
    med = (stats or {}).get("median")
    mid = (lo + hi) / 2 if hi else floor
    target = 0.5 * med + 0.5 * mid if med else mid
    amount = float(round(max(floor, min(target, hi) if hi else target)))
    cost = connects_cost(job)
    src = f"market median ${med:.0f} over {stats['n']} similar jobs" if med else "no market data"
    return PriceQuote(amount=amount, connects_cost=cost, worth_connects=amount >= 10 * cost,
                      rationale=f"Client budget ${lo:.0f}-{hi:.0f}; {src}; your floor ${floor:.0f}. Bid ${amount:.0f} for {cost} Connects.")
