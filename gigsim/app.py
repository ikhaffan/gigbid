"""GigSim REST API. Run: uvicorn gigsim.app:make --factory --port 8081"""
import os
import random
import time
from collections import defaultdict, deque

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from gigsim.sim import Sim


class ProposalIn(BaseModel):
    job_id: str
    cover_letter: str = Field(min_length=1, max_length=5000)
    screening_answers: list[str] = []
    bid_amount: float = Field(gt=0)


class MessageIn(BaseModel):
    conversation_id: str
    text: str = Field(min_length=1, max_length=5000)


def create_app(sim: Sim | None = None, rate_per_min: int = 120, error_rate: float = 0.0, token: str = "dev-gigsim-token") -> FastAPI:
    app = FastAPI(title="GigSim (synthetic stand-in)")
    app.state.sim = sim = sim or Sim()
    app.state.down = False
    hits: dict[str, deque] = defaultdict(deque)
    rng = random.Random(7)

    def user(authorization: str = Header(""), x_user: str = Header("anon")) -> str:
        if authorization != f"Bearer {token}":
            raise HTTPException(401, "bad token")
        if app.state.down:
            raise HTTPException(503, "GigSim is down")
        q, now = hits[x_user], time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= rate_per_min:
            raise HTTPException(429, "rate limit", headers={"Retry-After": "2"})
        q.append(now)
        if rng.random() < error_rate:
            raise HTTPException(500, "simulated server error")
        return x_user

    def guard(fn):
        try:
            return fn()
        except KeyError as e:
            raise HTTPException(404, f"not found: {e}") from e
        except ValueError as e:
            raise HTTPException(409, str(e)) from e

    @app.get("/health")
    def health():
        return {"status": "down" if app.state.down else "ok"}

    @app.post("/admin/down/{state}")
    def set_down(state: bool, authorization: str = Header("")):
        if authorization != f"Bearer {token}":
            raise HTTPException(401, "bad token")
        app.state.down = state
        return {"down": state}

    @app.get("/jobs")
    def jobs(q: str = "", category: str | None = None, limit: int = 50, offset: int = 0, u: str = Depends(user)):
        return sim.search(q, category, min(limit, 100), offset)

    @app.get("/jobs/{job_id}")
    def job(job_id: str, u: str = Depends(user)):
        return guard(lambda: sim.jobs[job_id])

    @app.get("/clients/{client_id}")
    def client(client_id: str, u: str = Depends(user)):
        return guard(lambda: sim.clients[client_id])

    @app.get("/stats/pricing")
    def pricing(category: str, duration_days: int, u: str = Depends(user)):
        return sim.price_stats(category, duration_days)

    @app.get("/connects")
    def connects(u: str = Depends(user)):
        return {"connects": sim.balance(u)}

    @app.post("/proposals")
    def create(p: ProposalIn, idempotency_key: str = Header(), u: str = Depends(user)):
        return guard(lambda: sim.create_draft(u, p.model_dump(), idempotency_key))

    @app.post("/proposals/{proposal_id}/submit")
    def submit(proposal_id: int, idempotency_key: str = Header(), u: str = Depends(user)):
        return guard(lambda: sim.submit(u, proposal_id, idempotency_key))

    @app.get("/messages")
    def messages(conversation_id: str | None = None, after: int = 0, u: str = Depends(user)):
        return sim.messages(u, conversation_id, after)

    @app.post("/messages")
    def send(m: MessageIn, idempotency_key: str = Header(), u: str = Depends(user)):
        return guard(lambda: sim.send_message(u, m.conversation_id, m.text, idempotency_key))

    @app.get("/events")
    def events(after: int = 0, u: str = Depends(user)):
        return sim.events(u, after)

    return app


def make() -> FastAPI:
    env = os.environ.get
    os.makedirs("var", exist_ok=True)
    sim = Sim(env("GIGSIM_DB", "var/gigsim.db"), float(env("GIGSIM_DELAY", "4")), stream_every_s=float(env("GIGSIM_STREAM_EVERY", "120")))
    return create_app(sim, int(env("GIGSIM_RATE", "120")), float(env("GIGSIM_ERROR_RATE", "0.02")), env("GIGSIM_API_TOKEN", "dev-gigsim-token"))
