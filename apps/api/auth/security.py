"""Passwords (scrypt), session tokens (JWT) and encryption for stored OAuth tokens (Fernet)."""
import base64
import hashlib
import hmac
import os
import time

import jwt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from apps.api import db

bearer = HTTPBearer(auto_error=False)


def secret() -> str:
    s = os.environ.get("APP_SECRET_KEY")
    if not s or s == "replace_me":
        if os.environ.get("APP_ENV", "development") != "development":
            raise RuntimeError("APP_SECRET_KEY must be set outside development")
        s = "dev-only-secret-not-for-deployment-0000"
    return s


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    return salt.hex() + "$" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def check_password(pw: str, stored: str) -> bool:
    salt, h = stored.split("$")
    return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex(), h)


def make_token(user_id: int) -> str:
    return jwt.encode({"sub": str(user_id), "exp": int(time.time()) + 7 * 86400}, secret(), algorithm="HS256")


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    try:
        uid = int(jwt.decode(cred.credentials, secret(), algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, AttributeError, KeyError, ValueError):
        raise HTTPException(401, "Please sign in") from None
    user = db.one(select(db.users).where(db.users.c.id == uid))
    if not user:
        raise HTTPException(401, "Please sign in")
    return user


def fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret().encode()).digest()))
