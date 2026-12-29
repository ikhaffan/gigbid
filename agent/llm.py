"""One OpenAI-compatible chat call for Ollama, hosted open models and paid APIs. Model per node comes from config."""
import json
import os
import re
import time
from dataclasses import dataclass

import httpx

from agent.config import load_config, load_prompt, model_for, profile
from agent.http import tls


@dataclass
class LLMResult:
    text: str
    model: str
    tokens: int = 0
    cost: float = 0.0
    seconds: float = 0.0


def _key() -> str:
    return os.environ.get("OPEN_MODEL_API_KEY") or os.environ.get("OPENAI_API_KEY") or "ollama"


async def chat(model: str, system: str, user: str, *, json_mode: bool = False, max_tokens: int = 500, base_url: str | None = None) -> LLMResult:
    cfg = load_config()["models"]
    body = {"model": model, "temperature": 0, "seed": 7, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    t = time.perf_counter()
    async with httpx.AsyncClient(timeout=cfg["timeout_s"], verify=tls()) as c:
        r = await c.post((base_url or profile().get("base_url", "http://localhost:11434/v1")) + "/chat/completions", json=body,
                         headers={"Authorization": f"Bearer {_key()}"})
        r.raise_for_status()
        d = r.json()
    text = re.sub(r"<think>.*?</think>", "", d["choices"][0]["message"]["content"] or "", flags=re.DOTALL).strip()
    u = d.get("usage") or {}
    pin, pout = (cfg["usd_per_million_tokens"] or {}).get(model, [0, 0])
    cost = (u.get("prompt_tokens", 0) * pin + u.get("completion_tokens", 0) * pout) / 1e6
    return LLMResult(text, model, u.get("total_tokens", 0), cost, time.perf_counter() - t)


async def run_node(node: str, user: str, *, json_mode: bool = False, max_tokens: int = 500, **values) -> LLMResult | None:
    """Run a node's model, then the profile's fallback (C7). None -> the caller uses its rule-based path."""
    model = model_for(node)
    if not model:
        return None
    system = load_prompt(node, **values)
    for m in dict.fromkeys([model, profile().get("fallback")]):
        if not m:
            continue
        try:
            res = await chat(m, system, user, json_mode=json_mode, max_tokens=max_tokens)
            if res.text and (not json_mode or parse_json(res.text) is not None):
                return res
        except httpx.HTTPError:
            continue
    return None


def parse_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
