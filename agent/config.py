"""Config loading. Rules, thresholds, models and prompts live in config, never in code."""
import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = Path(os.environ.get("GIGBID_CONFIG", ROOT / "agent" / "config.yaml"))
PROMPTS = ROOT / "agent" / "prompts"


@lru_cache
def load_config() -> dict:
    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    cfg["models"]["profile"] = os.environ.get("MODEL_PROFILE") or cfg["models"]["profile"]
    cfg["marketplace"]["mode"] = os.environ.get("MARKETPLACE_MODE") or cfg["marketplace"]["mode"]
    cfg["models"]["embeddings"] = os.environ.get("GIGBID_EMBEDDINGS") or cfg["models"]["embeddings"]
    return cfg


def profile(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    return cfg["models"]["profiles"][cfg["models"]["profile"]]


def model_for(node: str, cfg: dict | None = None) -> str | None:
    """None means: use the node's rule-based path."""
    return profile(cfg)["nodes"].get(node)


def load_prompt(node: str, **values: str) -> str:
    text = (PROMPTS / f"{node}.md").read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", str(v))
    return text
