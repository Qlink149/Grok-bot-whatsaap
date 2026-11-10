import hmac
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException, Request, Response

from app.config import get_settings


def _equal(left: str, right: str) -> bool:
    try:
        return hmac.compare_digest(left.encode(), right.encode())
    except Exception:
        return False


def authenticate(username: str, password: str) -> dict:
    settings = get_settings()
    if not settings.admin_password or settings.admin_password == "":
        raise HTTPException(status_code=503, detail="Admin password is not configured")
    if not (_equal(username, settings.admin_username) and _equal(password, settings.admin_password)):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return {"username": settings.admin_username, "role": "superadmin"}


def create_token(username: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": "superadmin",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=settings.jwt_exp_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure or settings.cookie_samesite_value == "none",
        samesite=settings.cookie_samesite_value,
        max_age=settings.jwt_exp_hours * 3600,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.cookie_name, path="/")


def read_user(request: Request) -> dict:
    settings = get_settings()
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid session") from exc
    return {"username": payload.get("sub"), "role": payload.get("role") or "superadmin"}


def require_ingest_key(request: Request) -> None:
    settings = get_settings()
    if not settings.ingest_api_key:
        raise HTTPException(status_code=503, detail="INGEST_API_KEY is not configured")
    header = request.headers.get("x-api-key") or ""
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        header = header or auth.split(" ", 1)[1].strip()
    if not header or not _equal(header, settings.ingest_api_key):
        raise HTTPException(status_code=401, detail="Invalid API key")
