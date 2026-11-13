import hashlib
import hmac
import json
import logging
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.auth import _equal
from app.config import get_settings
from app.services.media import archive_remote_media, maybe_store_media
from app.services.normalize import parse_webhook
from app.services.repository import apply_status, upsert_message
from app.services.translate import remember_message

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhook"])


def verify_meta_signature(body: bytes, header: str | None, secret: str) -> bool:
    if not secret:
        return True
    if not header or not header.startswith("sha256="):
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header.split("=", 1)[1], digest)


def _check_shared_secret(request: Request) -> None:
    settings = get_settings()
    if not settings.webhook_shared_secret:
        return
    provided = request.headers.get("x-webhook-secret") or request.query_params.get("token") or ""
    if not _equal(provided, settings.webhook_shared_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook secret")


async def _read_payload(request: Request):
    raw = await request.body()
    settings = get_settings()
    signature = request.headers.get("x-hub-signature-256")
    if not verify_meta_signature(raw, signature, settings.meta_app_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        parsed = parse_qs(raw.decode("utf-8", errors="replace"))
        blob = (parsed.get("payload") or parsed.get("data") or [None])[0]
        if not blob:
            raise HTTPException(status_code=400, detail="Expected JSON")
        return json.loads(blob)


def _store(payload) -> dict:
    messages, statuses = parse_webhook(payload)
    stored = 0
    for message in messages:
        maybe_store_media(message)
        if not message.storage_key:
            archive_remote_media(message)
        upsert_message(message)
        try:
            remember_message(message)
        except Exception:
            logger.exception("Translation skipped for webhook message")
        stored += 1
    status_count = 0
    for status in statuses:
        apply_status(status)
        status_count += 1
    return {"ok": True, "messages": stored, "statuses": status_count}


@router.get("/webhook/whatsapp")
@router.get("/webhook/gupshup")
def verify_subscription(request: Request):
    settings = get_settings()
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    if not settings.webhook_verify_token:
        raise HTTPException(status_code=403, detail="WEBHOOK_VERIFY_TOKEN is not configured")
    if mode == "subscribe" and token and _equal(token, settings.webhook_verify_token):
        return PlainTextResponse(challenge or "")
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook/whatsapp")
@router.post("/webhook/gupshup")
async def receive(request: Request):
    _check_shared_secret(request)
    payload = await _read_payload(request)
    try:
        result = _store(payload)
    except Exception:
        logger.exception("Webhook persistence failed")
        raise HTTPException(status_code=500, detail="Could not store webhook") from None
    return result
