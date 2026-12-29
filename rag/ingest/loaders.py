"""B1 ingestion: portfolio items -> chunks with metadata. Content hashes allow incremental re-index."""
import hashlib
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"


USER_ITEMS = DATA.parent / "var" / "portfolio"  # items added in the UI, one JSON file per user


def load_items(path: Path | None = None) -> list[dict]:
    """Every persona corpus plus user uploads; pass a path to load one file (tests use data/sample)."""
    if path:
        return json.loads(path.read_text(encoding="utf-8"))
    files = sorted((DATA / "personas").glob("*/portfolio.json")) + sorted(USER_ITEMS.glob("*.json"))
    return [it for f in files for it in json.loads(f.read_text(encoding="utf-8"))]


def item_from_text(freelancer_id: str, title: str, text: str, type_: str, skills: list[str]) -> dict:
    """An uploaded CV, case study or README. The id is a content hash, so re-uploading changes nothing."""
    h = hashlib.sha1(f"{freelancer_id}{title}{text}".encode()).hexdigest()[:10]
    return {"evidence_id": f"up-{h}", "freelancer_id": freelancer_id, "project": f"up-{h}", "type": type_, "title": title,
            "summary": text, "skills": skills, "outcome": None, "date": None, "client_industry": None, "source": "upload"}


def add_user_item(item: dict) -> None:
    f = USER_ITEMS / f"{item['freelancer_id']}.json"
    items = load_items(f) if f.exists() else []
    if all(i["evidence_id"] != item["evidence_id"] for i in items):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(items + [item], indent=1), encoding="utf-8")


def chunk_item(item: dict, max_words: int = 80) -> list[dict]:
    text = f"{item['title']}. {item['summary']}"
    words = text.split()
    chunks = [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)] or [text]
    meta = {
        k: item.get(k)
        for k in ("evidence_id", "freelancer_id", "project", "type", "skills", "outcome", "date", "client_industry", "source")
    }
    meta["project"] = meta["project"] or item["evidence_id"]
    return [
        {
            "chunk_id": f"{item['evidence_id']}#{i}",
            "text": c,
            "title": item["title"],
            "hash": hashlib.sha1(c.encode()).hexdigest(),
            **meta,
        }
        for i, c in enumerate(chunks)
    ]


def build_chunks(items: list[dict]) -> list[dict]:
    return [c for it in items for c in chunk_item(it)]
