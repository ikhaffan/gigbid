"""Risk Assessor: scam, free-work, off-platform and prompt-injection detection. Patterns come from config.

The optional model can only ADD flags. It reads attacker-controlled text, so it may never clear one.
"""
import re

from agent.config import load_config
from agent.guardrails import untrusted
from agent.handoffs import RiskReport
from agent.llm import parse_json, run_node

HARD = 0.6


def scan(text: str) -> tuple[set[str], bool]:
    pol = load_config()["policy"]
    flags = {name for name, pat in pol["scam_signals"].items() if re.search(pat, text)}
    return flags, any(re.search(p, text) for p in pol["injection_patterns"])


def assess(job: dict, client: dict | None = None, extra: set[str] | None = None) -> RiskReport:
    flags, injected = scan(f"{job.get('title', '')}\n{job.get('description', '')}")
    flags |= set(job.get("warning_signals", [])) | (extra or set())
    injected = injected or "prompt_injection" in flags
    score = HARD + 0.15 * (len(flags) - 1) if flags else 0.0
    if injected:
        flags.add("prompt_injection")
        score = max(score, 0.9)
    client = client or {}
    for bad, name, w in ((client.get("payment_verified") is False, "payment_unverified", 0.25), (client.get("average_rating", 5) < 3.5, "low_client_rating", 0.25),
                         (client.get("completed_projects", 1) == 0, "new_client", 0.1)):
        if bad:
            flags.add(name)
            score += w
    expl = "Flags: " + ", ".join(sorted(flags)) if flags else "No risk signals found."
    return RiskReport(score=round(min(1.0, score), 2), flags=sorted(flags), explanation=expl, injection_detected=injected)


async def assess_with_model(job: dict, client: dict | None):
    res = await run_node("risk_assessor", untrusted(job.get("description", "")), json_mode=True, max_tokens=80)
    allowed = set(load_config()["policy"]["scam_signals"]) | {"prompt_injection"}
    found = (parse_json(res.text) or {}).get("flags", []) if res else []
    extra = {f for f in found if isinstance(f, str) and f in allowed} if isinstance(found, list) else set()
    return assess(job, client, extra), res
