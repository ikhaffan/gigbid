"""File-backed adapter over data/sample, used for tests and until GigSim is wired in."""
import json
from pathlib import Path
from typing import Any

from agent.marketplace_port import MarketplaceUnavailable

DATA = Path(__file__).resolve().parents[3] / "data" / "sample"


class SampleAdapter:
    def __init__(self, connects: int = 100):
        self.jobs = {j["job_id"]: j for j in json.loads((DATA / "jobs.json").read_text("utf-8"))}
        self.clients = {
            c["client_id"]: c for c in json.loads((DATA / "client_history.json").read_text("utf-8"))
        }
        self.connects = connects
        self.drafts: dict[str, dict] = {}  # idempotency_key -> draft
        self.submitted: dict[str, dict] = {}
        self.sent: dict[str, str] = {}
        self.down = False

    def _check(self):
        if self.down:
            raise MarketplaceUnavailable("sample marketplace is down")

    async def search_jobs(self, query: str = "", category: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        self._check()
        q = query.lower()
        return [j for j in self.jobs.values() if not q or q in json.dumps(j).lower()]

    async def get_job(self, job_id: str) -> dict[str, Any]:
        self._check()
        return self.jobs[job_id]

    async def get_client_history(self, client_id: str) -> dict[str, Any]:
        self._check()
        return self.clients.get(client_id, {"client_id": client_id, "completed_projects": 0})

    async def get_connects_balance(self) -> dict[str, Any]:
        self._check()
        return {"connects": self.connects}

    async def create_proposal_draft(self, payload, idempotency_key, dry_run=False):
        self._check()
        cost = int(payload.get("connects_cost", 0))
        if dry_run:
            return {"dry_run": True, "would_send": payload, "connects_cost": cost}
        if idempotency_key in self.drafts:  # a retried call never spends twice
            return {**self.drafts[idempotency_key], "replayed": True}
        draft = {"proposal_id": len(self.drafts) + 1, "status": "draft", "connects_cost": cost, "payload": payload}
        self.drafts[idempotency_key] = draft
        return draft

    async def submit_proposal(self, proposal_id, idempotency_key):
        self._check()
        if idempotency_key in self.submitted:
            return {**self.submitted[idempotency_key], "replayed": True}
        draft = next(d for d in self.drafts.values() if str(d["proposal_id"]) == str(proposal_id))
        self.connects -= draft["connects_cost"]
        self.submitted[idempotency_key] = {"proposal_id": proposal_id, "status": "submitted", "connects_spent": draft["connects_cost"]}
        return self.submitted[idempotency_key]

    async def get_price_stats(self, category, duration_days):
        return {"category": category, "duration_days": duration_days, "n": 0, "p25": None, "median": None, "p75": None}

    async def list_messages(self, conversation_id=None, after=0):
        return []

    async def list_events(self, after=0):
        return []

    async def send_message(self, conversation_id, text, idempotency_key):
        self._check()
        self.sent.setdefault(idempotency_key, text)
        return {"conversation_id": conversation_id, "status": "sent"}
