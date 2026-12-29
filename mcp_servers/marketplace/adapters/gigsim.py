"""GigSim REST adapter: bounded retries with backoff on 429/5xx, clear errors otherwise."""
import asyncio
import os
from typing import Any

import httpx

from agent.config import load_config
from agent.http import tls
from agent.marketplace_port import MarketplaceRejected, MarketplaceUnavailable


class GigSimAdapter:
    transport: httpx.AsyncBaseTransport | None = None  # tests and evals plug an in-process GigSim in here

    def __init__(self, user: str = "anon", base_url: str | None = None, token: str | None = None):
        cfg = load_config()["marketplace"]
        self.retries = cfg["retries"]
        self.kw = dict(base_url=base_url or os.environ.get("GIGSIM_BASE_URL", "http://127.0.0.1:8081"), timeout=cfg["timeout_s"], transport=self.transport, verify=tls(),
                       headers={"Authorization": f"Bearer {token or os.environ.get('GIGSIM_API_TOKEN', 'dev-gigsim-token')}", "X-User": user})

    async def _req(self, method: str, path: str, **kw) -> Any:
        last = ""
        async with httpx.AsyncClient(**self.kw) as c:
            for attempt in range(self.retries):
                try:
                    r = await c.request(method, path, **kw)
                    if r.status_code < 400:
                        return r.json()
                    last = f"{r.status_code} {r.text[:120]}"
                    if r.status_code not in (429, 500, 502, 503, 504):
                        raise MarketplaceRejected(last)
                except httpx.TransportError as e:
                    last = type(e).__name__
                if attempt < self.retries - 1:
                    await asyncio.sleep(0.2 * 2**attempt)
        raise MarketplaceUnavailable(f"GigSim unavailable: {last}")

    async def search_jobs(self, query="", category=None, limit=50):
        return await self._req("GET", "/jobs", params={"q": query, "limit": limit, **({"category": category} if category else {})})

    async def get_job(self, job_id):
        return await self._req("GET", f"/jobs/{job_id}")

    async def get_client_history(self, client_id):
        return await self._req("GET", f"/clients/{client_id}")

    async def get_price_stats(self, category, duration_days):
        return await self._req("GET", "/stats/pricing", params={"category": category, "duration_days": duration_days})

    async def get_connects_balance(self):
        return await self._req("GET", "/connects")

    async def list_messages(self, conversation_id=None, after=0):
        return await self._req("GET", "/messages", params={"after": after, **({"conversation_id": conversation_id} if conversation_id else {})})

    async def list_events(self, after=0):
        return await self._req("GET", "/events", params={"after": after})

    async def create_proposal_draft(self, payload, idempotency_key, dry_run=False):
        if dry_run:  # nothing leaves GigBid
            return {"dry_run": True, "would_send": payload, "connects_cost": payload.get("connects_cost", 0)}
        body = {k: payload[k] for k in ("job_id", "cover_letter", "screening_answers", "bid_amount")}
        return await self._req("POST", "/proposals", json=body, headers={"Idempotency-Key": idempotency_key})

    async def submit_proposal(self, proposal_id, idempotency_key):
        return await self._req("POST", f"/proposals/{proposal_id}/submit", headers={"Idempotency-Key": idempotency_key})

    async def send_message(self, conversation_id, text, idempotency_key):
        return await self._req("POST", "/messages", json={"conversation_id": conversation_id, "text": text}, headers={"Idempotency-Key": idempotency_key})
