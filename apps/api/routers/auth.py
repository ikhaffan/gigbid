import json
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import insert, select, update

from agent.config import ROOT, load_config
from apps.api import db
from apps.api.auth.security import check_password, current_user, hash_password, make_token
from apps.api.schemas import Credentials, Me, Ok, Onboarding, Session, Settings
from rag.ingest.loaders import USER_ITEMS

router = APIRouter(prefix="/auth", tags=["auth"])


def apply_onboarding(uid: int, persona: str, s: Settings, name: str | None = None, skills: list[str] | None = None) -> None:
    """Copy the persona corpus into the user's own tenant, so uploads and deletions never touch another user."""
    fid = f"u{uid}"
    if persona == "own":
        prof, items = {"display_name": name or "Me", "headline": "Freelancer", "category": None, "skills": skills or []}, []
    else:
        base = ROOT / "data" / "personas" / persona
        prof = json.loads((base / "profile.json").read_text("utf-8"))
        items = json.loads((base / "portfolio.json").read_text("utf-8"))
    prof |= {"freelancer_id": fid, "persona": persona, "hourly_rate_usd": s.hourly_rate, "minimum_project_budget_usd": s.minimum_budget}
    USER_ITEMS.mkdir(parents=True, exist_ok=True)
    (USER_ITEMS / f"{fid}.json").write_text(json.dumps([{**i, "freelancer_id": fid} for i in items]), encoding="utf-8")
    db.run(update(db.users).where(db.users.c.id == uid).values(profile=prof, settings=s.model_dump(), onboarded=True, cursors={"event": 0, "message": 0}))


def create_user(email: str, password: str, persona: str | None = None) -> int:
    with db.engine().begin() as c:
        if c.execute(select(db.users.c.id).where(db.users.c.email == email.lower())).first():
            raise HTTPException(409, "This email already has an account")
        uid = c.execute(insert(db.users).values(email=email.lower(), password=hash_password(password), onboarded=False, created=time.time())).inserted_primary_key[0]
    if persona:
        p = json.loads((ROOT / "data" / "personas" / persona / "profile.json").read_text("utf-8"))
        apply_onboarding(uid, persona, Settings(hourly_rate=p["hourly_rate_usd"], minimum_budget=p["minimum_project_budget_usd"], weekly_connects=p["weekly_connects_budget"], searches=[{"category": p["category"]}]))
    return uid


@router.post("/register")
def register(c: Credentials) -> Session:
    return Session(token=make_token(create_user(c.email, c.password)))


@router.post("/login")
def login(c: Credentials) -> Session:
    u = db.one(select(db.users).where(db.users.c.email == c.email.lower()))
    if not u or not check_password(c.password, u["password"]):
        raise HTTPException(401, "Email or password is not correct")
    return Session(token=make_token(u["id"]))


@router.get("/me")
def me(u: dict = Depends(current_user)) -> Me:
    cfg = load_config()
    return Me(email=u["email"], onboarded=bool(u["onboarded"]), profile=u["profile"], settings=u["settings"], marketplace_mode=cfg["marketplace"]["mode"], model_profile=cfg["models"]["profile"])


@router.post("/onboard")
def onboard(o: Onboarding, u: dict = Depends(current_user)) -> Ok:
    if u["onboarded"]:
        raise HTTPException(409, "Already set up. Change your choices in Settings.")
    apply_onboarding(u["id"], o.persona, o.settings, o.display_name, o.skills)
    return Ok()
