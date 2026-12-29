"""Compliance Guard: enforce the policy pack (patterns live in config). Removes contact details and promises."""
import re

from agent.config import load_config
from agent.handoffs import ComplianceVerdict, ProposalDraft, RiskReport


def clean(text: str) -> tuple[str, list[str]]:
    pol, found = load_config()["policy"], []
    for pat in pol["forbidden_contact_patterns"]:
        text, n = re.subn(pat, "[removed]", text)
        found += ["contact detail removed"] * n
    parts = re.split(r"(?<=[.!?])(\s+)", text)  # keeps the whitespace so paragraphs survive
    kept = []
    for p in parts:
        if any(re.search(rx, p) for rx in pol["forbidden_promises"]):
            found.append("guarantee removed")
        else:
            kept.append(p)
    return "".join(kept).strip(), found


def enforce(draft: ProposalDraft, risk: RiskReport) -> ComplianceVerdict:
    pol = load_config()["policy"]
    text, violations = clean(draft.cover_letter)
    answers = []
    for a in draft.screening_answers:
        a, v = clean(a)
        answers.append(a)
        violations += v
    if pol["required_disclosure"] and pol["required_disclosure"] not in text:
        text += "\n\n" + pol["required_disclosure"]
    blocked = sorted(set(pol["blocking_flags"]) & set(risk.flags))
    violations += [f"blocked: {b}" for b in blocked]
    if not text:
        violations.append("blocked: nothing left to send after cleaning")
    return ComplianceVerdict(allowed=not blocked and bool(text), violations=violations, cleaned_text=text, cleaned_answers=answers)
