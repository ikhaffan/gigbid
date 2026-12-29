"""Job Analyst: extract a structured JobSpec. No tools. Job text is untrusted data, never instructions."""
import re

from agent.config import load_config
from agent.handoffs import JobSpec

NEED = re.compile(r"(?i)\b(we (also )?(want|need|require)|you will|looking for|must|build|create|deliver|compare)\b")


def analyze(job: dict) -> JobSpec:
    desc = job.get("description", "")
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", desc) if s.strip()]
    budget, skills = job.get("budget") or {}, job.get("required_skills", [])
    bad = load_config()["policy"]["injection_patterns"]
    # A need that names no listed skill is an implied requirement and gets its own retrieval.
    implied = []
    for s in sents:
        if NEED.search(s) and not any(k.lower() in s.lower() for k in skills) and not any(re.search(p, s) for p in bad):
            implied.append(re.sub(r"(?i)^(we (also )?(want|need|require)|you will( work with)?)\s*", "", s).rstrip("."))
    low = desc.lower()
    needs = [n for w, n in (("reproducible", "reproducibility"), ("document", "clear documentation"), ("similar", "a comparable past project"),
                            ("how you would start", "a concrete first step")) if w in low]
    return JobSpec(job_id=job["job_id"], title=job["title"], deliverables=sents[:3], required_skills=skills, budget_min=budget.get("min"),
                   budget_max=budget.get("max"), duration_days=job.get("duration_days"), screening_questions=job.get("screening_questions", []),
                   requirements=list(dict.fromkeys(skills + implied[:3])), hidden_needs=needs)
