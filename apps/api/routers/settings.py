import io
import json

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from sqlalchemy import update

from agent.memory.promotion_rules import OUTCOME_NS, STYLE_NS
from apps.api import db
from apps.api.auth.security import current_user
from apps.api.schemas import MemoryItem, Ok, PortfolioItem, Settings
from rag.ingest.loaders import USER_ITEMS, add_user_item, item_from_text, load_items

router = APIRouter(tags=["settings"])
MAX_UPLOAD = 5_000_000


@router.put("/settings")
def save(s: Settings, u: dict = Depends(current_user)) -> Ok:
    prof = {**u["profile"], "hourly_rate_usd": s.hourly_rate, "minimum_project_budget_usd": s.minimum_budget}
    db.run(update(db.users).where(db.users.c.id == u["id"]).values(settings=s.model_dump(), profile=prof))
    return Ok()


@router.get("/memory")
async def memory(request: Request, u: dict = Depends(current_user)) -> list[MemoryItem]:
    fid, store = u["profile"]["freelancer_id"], request.app.state.engine.store
    return [MemoryItem(namespace=ns[0], key=i.key, value=i.value) for ns in (STYLE_NS, OUTCOME_NS) for i in await store.asearch(ns + (fid,), limit=100)]


@router.delete("/memory/{namespace}/{key}")
async def forget(namespace: str, key: str, request: Request, u: dict = Depends(current_user)) -> Ok:
    if namespace not in (STYLE_NS[0], OUTCOME_NS[0]):
        raise HTTPException(404, "No such memory")
    await request.app.state.engine.store.adelete((namespace, u["profile"]["freelancer_id"]), key)
    if namespace == STYLE_NS[0]:  # forget the supporting edits too, or the next edit would promote the rule again
        for e in db.rows(db.edits.select().where(db.edits.c.user_id == u["id"])):
            if key in e["labels"]:
                db.run(update(db.edits).where(db.edits.c.id == e["id"]).values(labels=[x for x in e["labels"] if x != key]))
    return Ok()


def _file(u: dict):
    return USER_ITEMS / f"{u['profile']['freelancer_id']}.json"


@router.get("/portfolio")
def portfolio(u: dict = Depends(current_user)) -> list[PortfolioItem]:
    return [PortfolioItem(**{k: i.get(k) for k in ("evidence_id", "type", "title", "skills", "outcome")}) for i in load_items(_file(u)) if i["type"] != "past_proposal"]


@router.post("/portfolio")
async def upload(file: UploadFile, type: str = Form("case_study"), skills: str = Form(""), u: dict = Depends(current_user)) -> PortfolioItem:
    if type not in ("case_study", "repo_readme", "code", "review", "cv"):
        raise HTTPException(422, "Unknown item type")
    raw = await file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "The file is larger than 5 MB")
    name = file.filename or "upload"
    if name.lower().endswith(".pdf"):
        from rag.ingest.pdf import read_pdf

        try:
            text = read_pdf(io.BytesIO(raw))
        except Exception:  # noqa: BLE001 - pypdf raises many types on damaged files
            raise HTTPException(422, "This PDF could not be read") from None
    else:
        text = raw.decode("utf-8", errors="replace")
    if not text.strip():
        raise HTTPException(422, "The file has no readable text")
    item = item_from_text(u["profile"]["freelancer_id"], name.rsplit(".", 1)[0], text.strip()[:20000], type, [s.strip() for s in skills.split(",") if s.strip()])
    add_user_item(item)
    return PortfolioItem(**{k: item.get(k) for k in ("evidence_id", "type", "title", "skills", "outcome")})


@router.delete("/portfolio/{evidence_id}")
def remove(evidence_id: str, u: dict = Depends(current_user)) -> Ok:
    items = load_items(_file(u))
    keep = [i for i in items if i["evidence_id"] != evidence_id]
    if len(keep) == len(items):
        raise HTTPException(404, "No such item")
    _file(u).write_text(json.dumps(keep), encoding="utf-8")
    return Ok()
