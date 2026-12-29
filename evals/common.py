"""Shared by the eval runners: data access, an in-process GigSim and result files."""
import json
import os
import platform
import time
from pathlib import Path

os.environ.setdefault("MCP_TRANSPORT", "inproc")
os.environ.setdefault("AUDIT_LOG", "var/eval_audit.jsonl")
ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path(os.environ.get("EVAL_RESULTS", ROOT / "evals" / "results"))
PERSONAS = ["ai_engineer", "web_developer", "data_analyst"]


def load(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def dev(split: str, persona: str | None = None, n: int | None = None, where=lambda g: True) -> list[tuple[dict, dict]]:
    jobs = {j["job_id"]: j for j in load("gigsim/seed/jobs_dev.json")}
    out = [(jobs[g["job_id"]], g) for g in load("evals/datasets/dev_gold.json") if g["split"] == split and (not persona or g["persona"] == persona) and where(g)]
    return out[:n]


def profile(persona: str) -> dict:
    return load(f"data/personas/{persona}/profile.json")


def use_inprocess_gigsim():
    """Marketplace MCP server -> GigSim adapter -> GigSim app, all in this process and without rate limits."""
    import httpx

    from agent.config import load_config
    from gigsim.app import create_app
    from gigsim.sim import Sim
    from mcp_servers.marketplace.adapters.gigsim import GigSimAdapter

    load_config()["marketplace"]["max_requests_per_minute"] = 10**9
    sim = Sim(connects=10**9)
    GigSimAdapter.transport = httpx.ASGITransport(app=create_app(sim, rate_per_min=10**9))
    return sim


def percentile(xs, q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(len(s) * q))] if s else 0.0


def save(name: str, data) -> None:
    from agent.config import load_config

    RESULTS.mkdir(parents=True, exist_ok=True)
    meta = {"generated": time.strftime("%Y-%m-%d %H:%M"), "model_profile": load_config()["models"]["profile"], "machine": platform.processor() or platform.machine()}
    (RESULTS / f"{name}.json").write_text(json.dumps({"meta": meta, **data} if isinstance(data, dict) else data, indent=1), encoding="utf-8")
    print(f"wrote {name}.json", flush=True)
