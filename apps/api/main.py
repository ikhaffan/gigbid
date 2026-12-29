"""GigBid API. The API never runs a graph: it queues work for the worker and streams what the worker records.

Run: uvicorn apps.api.main:app --port 8000
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from agent.memory.store import open_memory
from apps.api import db
from apps.api.routers import analytics, approvals, auth, jobs, messages, runs, settings
from worker.engine import Engine

WEB = Path(__file__).resolve().parents[1] / "web" / "dist"


def seed_reviewer() -> None:
    """A reviewer login preloaded with a persona. Outside development the password must come from the environment."""
    email, pw = os.environ.get("REVIEWER_EMAIL", "reviewer@gigbid.example"), os.environ.get("REVIEWER_PASSWORD")
    if not pw and os.environ.get("APP_ENV", "development") == "development":
        pw = "gigbid-demo"
    if pw and not db.one(select(db.users.c.id).where(db.users.c.email == email)):
        auth.create_user(email, pw, persona="ai_engineer")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.engine()
    seed_reviewer()
    async with open_memory() as (cp, store):
        app.state.engine = Engine(cp, store)  # read-only here: checkpoint history and the memory viewer
        yield


app = FastAPI(title="GigBid API", version="1.0.0", lifespan=lifespan)
for r in (auth, jobs, approvals, messages, runs, analytics, settings):
    app.include_router(r.router, prefix="/api")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "gigbid-api"}


if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        return FileResponse(WEB / "index.html")
