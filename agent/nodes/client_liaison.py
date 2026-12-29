"""Client Liaison: classify a client message and draft a reply for approval."""
import re

from agent.guardrails import untrusted
from agent.handoffs import Intent
from agent.llm import run_node
from agent.nodes.risk_assessor import scan
from agent.nodes.writer import _line


def classify(text: str) -> Intent:
    flags, injected = scan(text)
    if flags or injected:
        return Intent(kind="scam", reason=", ".join(sorted(flags | ({"prompt_injection"} if injected else set()))))
    low = text.lower()
    if re.search(r"went with someone else|not moving forward|hire you|welcome aboard", low):
        return Intent(kind="closing", reason="client announced an outcome")
    if re.search(r"\b(interview|call|meet|schedule|zoom)\b", low):
        return Intent(kind="interview", reason="asks for a call")
    if re.search(r"\$\d+|\b(price|budget|discount|cheaper|lower|rate)\b", low):
        return Intent(kind="negotiation", reason="talks about price")
    return Intent(kind="question", reason="default: a question about the work")


async def draft_reply(intent: Intent, text: str, evidence: list[dict], slots: list[dict], floor: float, bid: float | None):
    if intent.kind == "scam":
        return "Thank you for your message. I keep all communication and payment on this platform, so I can continue only here.", None
    if intent.kind == "interview":
        lines = [f"- {s['label']}" for s in slots[:3]]
        return "Happy to talk. Any of these times work for me:\n" + "\n".join(lines) + "\nWhich one suits you?", None
    if intent.kind == "closing":
        return "Thank you for letting me know. I am glad to help whenever you need it.", None
    if intent.kind == "negotiation":
        m = re.search(r"\$(\d+)", text)
        offer = float(m.group(1)) if m else None
        if offer and offer >= floor and (not bid or offer >= 0.85 * bid):
            return f"${offer:.0f} works for me with the scope as described.", None
        counter = max(floor, 0.9 * (bid or floor))
        return f"I can do ${counter:.0f} for the full scope. If ${offer or floor:.0f} is a hard limit, we could agree on a smaller first part.", None
    base = " ".join(_line(e) for e in evidence[:2]) or "I do not have a directly comparable project, and I prefer to say so."
    res = await run_node("client_liaison", f"CLIENT MESSAGE\n{untrusted(text)}\n\nFACTS YOU MAY USE\n{base}", max_tokens=160)
    return (res.text if res else base + " Would it help if I walked you through how it applies to your project?"), res
