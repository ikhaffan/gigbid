"""Proposal Writer: draft from evidence only. A model when the profile names one, else a deterministic template."""
import re

from agent.guardrails import untrusted
from agent.handoffs import Critique, JobSpec, ProposalDraft
from agent.llm import run_node


def _summary(ev: dict) -> str:
    return ev.get("text") or ev.get("snippet") or ev.get("summary") or ""


def _line(ev: dict) -> str:
    skills = " and ".join((ev.get("skills") or [])[:4])
    if ev.get("type") == "case_study":
        got = f", and it {ev['outcome']}" if ev.get("outcome") and re.search(r"\d", ev["outcome"]) else ""
        return f"I delivered {ev['title'][0].lower() + ev['title'][1:]} using {skills}{got} [{ev['evidence_id']}]."
    return f"I worked with {skills} on {ev['title'][0].lower() + ev['title'][1:]} [{ev['evidence_id']}]."


def apply_style(text: str, rules: list[str]) -> str:
    """Style memory is applied by code, so a learned rule holds whichever model wrote the draft."""
    for r in rules:
        if r == "cut_first_sentence":
            text = re.sub(r"^.*?[.!?]\s+", "", text, count=1, flags=re.DOTALL)
        elif r.startswith("ban:"):
            text = re.sub(rf"(?i)\b{re.escape(r[4:])}\b ?", "", text)
        elif r == "shorter":
            parts = text.split("\n\n")
            text = "\n\n".join(parts[:2] + parts[-1:]) if len(parts) > 3 else text
    return text.strip()


def template(spec: JobSpec, evidence: list[dict], critique: Critique | None = None, strategy: str = "evidence_first") -> ProposalDraft:
    reasons = " ".join(critique.reasons).lower() if critique else ""
    seen, use = set(), []
    for ev in sorted(evidence, key=lambda e: e.get("type") != "case_study"):
        if ev.get("project") not in seen:  # one line per project
            seen.add(ev.get("project"))
            use.append(ev)
    use = use[: 2 if "length" in reasons else 3]
    subject = spec.title.split(":")[0].lower()
    skills = ", ".join(spec.required_skills[:3])
    plan = f"My plan for your {subject}: first I will confirm the scope with you, then build the {spec.required_skills[0] if spec.required_skills else 'core'} part and review it with you before the rest."
    proof = [_line(e) for e in use]
    lines = [plan, *proof] if strategy == "plan_first" else [f"Your {subject} needs {skills}. {proof[0] if proof else ''}".strip(), *proof[1:], plan]
    lines.append("I can start this week. Which part matters most to you?")
    answers = []
    for q in spec.screening_questions[:3]:
        if "start" in q.lower():
            answers.append("I can start this week.")
        else:
            best = next((e for e in use if any(s.lower() in q.lower() for s in e.get("skills") or [])), use[0] if use else None)
            answers.append(_line(best) if best else "I do not have direct evidence for this, so I would rather discuss it with you first.")
    return ProposalDraft(job_id=spec.job_id, cover_letter="\n\n".join(lines), screening_answers=answers, evidence_ids=[e["evidence_id"] for e in use])


async def write(spec: JobSpec, evidence: list[dict], critique: Critique | None = None, style: list[str] | None = None, strategy: str = "evidence_first"):
    draft, res = template(spec, evidence, critique, strategy), None
    ev = "\n".join(f"[{e['evidence_id']}] {e['title']}. {_summary(e)[:350]} Outcome: {e.get('outcome')}" for e in evidence[:4])
    res = await run_node("writer", f"JOB\n{untrusted(spec.title + '. Needs: ' + '; '.join(spec.requirements))}\n\nEVIDENCE\n{ev}", max_tokens=320,
                         strategy=strategy.replace("_", " "), feedback="; ".join(critique.reasons) if critique else "none", style="; ".join(style or []) or "none")
    if res:
        draft.cover_letter = res.text
        draft.evidence_ids = [e["evidence_id"] for e in evidence if e["evidence_id"] in res.text] or draft.evidence_ids
    draft.cover_letter = apply_style(draft.cover_letter, style or [])
    return draft, res
