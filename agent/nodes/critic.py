"""Critic: grounding, personalisation, length. At most two revisions (enforced in the graph)."""
import re

from agent.config import load_config
from agent.handoffs import Critique, JobSpec, ProposalDraft
from agent.llm import parse_json, run_node

GENERIC = re.compile(r"(?i)(i am writing to (apply|express)|dear (sir|hiring|client)|(motivated|passionate|excited)|perfect (fit|candidate))")


def review(draft: ProposalDraft, spec: JobSpec, claim_stats: dict, revision: int) -> Critique:
    th, reasons, text = load_config()["thresholds"], [], draft.cover_letter
    if len(text.split()) > th["max_cover_letter_words"]:
        reasons.append("length: over the word limit")
    if len(text.split()) < 25:
        reasons.append("length: too little left after claim removal")
    if GENERIC.search(text):
        reasons.append("generic opening")
    terms = {w.lower() for w in spec.required_skills} | {w.lower().strip(":") for w in spec.title.split() if len(w) > 4}
    if not any(t in text.lower() for t in terms):
        reasons.append("personalisation: does not mention the job's specifics")
    if claim_stats.get("after", 0) > 0:
        reasons.append("grounding: unsupported claims remain")
    if not draft.evidence_ids:
        reasons.append("grounding: no evidence cited")
    if spec.screening_questions and len(draft.screening_answers) < len(spec.screening_questions[:3]):
        reasons.append("screening: a question has no answer")
    return Critique(passed=not reasons, reasons=reasons, revision=revision)


async def review_with_model(draft, spec, claim_stats, revision):
    """Rules decide pass/fail; the model may add one reason. A small model's approval never overrides a rule."""
    c = review(draft, spec, claim_stats, revision)
    res = await run_node("critic", f"JOB: {spec.title}\n\nDRAFT\n{draft.cover_letter}", json_mode=True, max_tokens=120) if c.passed and revision == 0 else None
    d = parse_json(res.text) if res else None
    if d and d.get("pass") is False and isinstance(d.get("reason"), str):
        c = Critique(passed=False, reasons=["model: " + d["reason"][:200]], revision=revision)
    return c, res
