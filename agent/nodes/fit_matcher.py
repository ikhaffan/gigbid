"""Fit Matcher: map every requirement to portfolio evidence and score the fit."""
import inspect

from agent.config import load_config
from agent.handoffs import FitReport, JobSpec


async def match(spec: JobSpec, freelancer: dict, retriever) -> tuple[FitReport, list[dict]]:
    """Fit = share of requirements covered. Named skills need the skill in the profile or in the evidence
    metadata; implied needs have no name to match, so they need a close enough evidence passage."""
    th = load_config()["thresholds"]
    have = {s.lower() for s in freelancer.get("skills", [])}
    named = {s.lower() for s in spec.required_skills}
    evidence: dict[str, dict] = {}
    matched, missing, reasons, matrix = [], [], [], []
    for req in spec.requirements or spec.required_skills:
        hits = retriever.search(req, k=4, freelancer_id=freelancer.get("freelancer_id"))
        hits = await hits if inspect.isawaitable(hits) else hits
        proof = [h for h in hits if req.lower() in {s.lower() for s in h.get("skills") or []}] if req.lower() in named else \
                [h for h in hits if h.get("similarity", h["score"]) >= th["implied_similarity"]]
        ok = bool(proof) or req.lower() in have
        (matched if ok else missing).append(req)
        proof.sort(key=lambda h: h.get("type") != "case_study")  # prefer items that describe a delivered project
        matrix.append({"requirement": req, "covered": ok, "evidence_ids": [h["evidence_id"] for h in proof[:3]]})
        for h in proof[:3]:
            evidence.setdefault(h["evidence_id"], {**h, "matched_requirement": req})
    n = max(1, len(matched) + len(missing))
    reasons.append(f"{len(matched)}/{n} requirements covered")
    if missing:
        reasons.append("no evidence for: " + "; ".join(missing))
    return FitReport(score=round(len(matched) / n, 2), matched_skills=matched, missing_skills=missing, evidence_ids=list(evidence),
                     reasons=reasons, matrix=matrix), list(evidence.values())
