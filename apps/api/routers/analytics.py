from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import select

from apps.api import db
from apps.api.auth.security import current_user
from apps.api.schemas import Analytics, CategoryStats

router = APIRouter(prefix="/analytics", tags=["analytics"])
REPLIED = {"replied", "interview", "hired"}


def _group(jobs: list[dict], key) -> list[CategoryStats]:
    g: dict[str, dict] = defaultdict(lambda: dict(bids=0, replies=0, hires=0, connects=0))
    conv = {}
    for j in jobs:
        s = g[key(j)]
        s["bids"] += 1
        s["replies"] += j["status"] in REPLIED or conv.get(j["id"], False) or bool(j["_replied"])
        s["hires"] += j["status"] == "hired"
        s["connects"] += j["connects"] or 0
    return [CategoryStats(category=k, **v) for k, v in sorted(g.items())]


@router.get("")
def analytics(u: dict = Depends(current_user)) -> Analytics:
    jobs = db.rows(select(db.jobs).where(db.jobs.c.user_id == u["id"]))
    talked = {m["conversation_id"] for m in db.rows(select(db.messages.c.conversation_id).where(db.messages.c.user_id == u["id"], db.messages.c.sender == "client"))}
    sent = [{**j, "_replied": f"conv-{j['proposal_id']}" in talked} for j in jobs if j["proposal_id"]]  # a job lost after an interview still counts as a reply
    runs = db.rows(select(db.runs).where(db.runs.c.user_id == u["id"], db.runs.c.kind == "bid", db.runs.c.ms > 0))
    ms = sorted(r["ms"] for r in runs) or [0]
    drafted = [r for r in runs if r["status"] in ("awaiting_approval", "submitted", "rejected")]
    n = len(drafted) or 1
    rej = db.rows(select(db.approvals.c.decision).where(db.approvals.c.user_id == u["id"], db.approvals.c.status == "decided"))
    reasons = Counter((r["decision"] or {}).get("reason") for r in rej if (r["decision"] or {}).get("action") == "reject")
    return Analytics(by_category=_group(sent, lambda j: j["job"].get("category", "other")), by_strategy=_group(sent, lambda j: j["strategy"] or "evidence_first"),
                     by_status=dict(Counter(j["status"] for j in jobs)), connects_spent=sum(j["connects"] or 0 for j in sent), proposals=len(sent),
                     p50_ms=ms[len(ms) // 2], p95_ms=ms[min(len(ms) - 1, int(len(ms) * 0.95))], cost_per_proposal=sum(r["cost"] or 0 for r in drafted) / n,
                     tokens_per_proposal=sum(r["tokens"] or 0 for r in drafted) / n, rejection_reasons=reasons.most_common(5))
