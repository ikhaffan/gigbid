"""B3 claim verification: split into claims, label each against evidence, remove what is not supported.

A claim is supported only if (1) enough of its words appear in one evidence item, (2) every number in it
appears there and (3) every known tool it names appears there. Rules 2 and 3 catch the usual fabrications,
which reuse the vocabulary of the evidence and change a figure or add a technology.
"""
import json
import re
from functools import lru_cache

from agent.config import load_config
from agent.handoffs import Claim
from rag.embeddings import tokens

FIRST_PERSON = re.compile(r"(?i)\b(i|we|my|our)\b|\d")
INTENT = re.compile(r"(?i)\b(i|we)( can| will| would|'ll|'d)\b|\bhappy to\b|\bmy (bid|price|plan)\b")
PAST = re.compile(r"(?i)\b(built|delivered|led|shipped|worked|years|experience|certified|have (used|done|built)|did)\b")
CITE = re.compile(r"\s*\[[\w-]+\]")
FILLER = set(["have", "has", "had", "did", "done", "used", "using", "also", "work", "worked", "project", "similar", "client", "clients", "which", "result", "delivered", "built", "experience"])


@lru_cache
def _tools() -> list[str]:
    from rag.ingest.loaders import load_items

    names = {s for it in load_items() for s in it.get("skills") or []}
    return sorted(names | {"Kubernetes", "TensorFlow", "Salesforce", "Rust", "Kafka", "Hadoop"}, key=len, reverse=True)


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?!\[)|\n+", text) if s.strip()]


def is_claim(s: str) -> bool:
    bare = CITE.sub("", s)
    if bare.endswith("?") or (INTENT.search(bare) and not PAST.search(bare)):
        return False  # plans and questions are not statements about past experience
    return bool(FIRST_PERSON.search(bare))


def _text(ev: dict) -> str:
    return " ".join([ev["title"], ev.get("text") or ev.get("snippet") or ev.get("summary") or "", ev.get("outcome") or "",
                     ev.get("client_industry") or "", " ".join(ev.get("skills") or [])])


def score_claim(claim: str, ev: dict) -> float:
    bare, body = CITE.sub("", claim), _text(ev)
    low = body.lower()
    ct = {t for t in tokens(bare) if t not in FILLER}
    base = len(ct & set(tokens(body))) / len(ct) if ct else 1.0
    if any(n not in re.findall(r"\d+", body) for n in re.findall(r"\d+", bare)):
        base = min(base, 0.2)
    named = [t for t in _tools() if re.search(rf"(?<!\w){re.escape(t.lower())}(?!\w)", bare.lower())]
    if any(t.lower() not in low for t in named):
        base = min(base, 0.3)
    return base


def verify_claims(draft: str, evidence: list[dict]) -> list[Claim]:
    th, out = load_config()["thresholds"], []
    for text in filter(is_claim, split_sentences(draft)):
        score, ev = max(((score_claim(text, e), e) for e in evidence), key=lambda x: x[0], default=(0.0, None))
        label = "supported" if score >= th["claim_supported"] else "partly_supported" if score >= th["claim_partial"] else "unsupported"
        out.append(Claim(text=text, label=label, score=round(score, 3), evidence_ids=[ev["evidence_id"]] if ev and label != "unsupported" else []))
    return out


def remove_unsupported(text: str, claims: list[Claim]) -> str:
    for c in claims:
        if c.label == "unsupported":
            text = text.replace(c.text, "")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{2,}", " ", text)).strip()


def unsupported_rate(claims: list[Claim]) -> float:
    return sum(c.label == "unsupported" for c in claims) / len(claims) if claims else 0.0


def dumps(claims: list[Claim]) -> str:
    return json.dumps([c.model_dump() for c in claims])
