"""Download inbound WhatsApp media and store it. Never sends a message."""

from __future__ import annotations

import logging
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.services.normalize import NormalizedMessage
from app.storage.factory import get_storage

logger = logging.getLogger(__name__)

MAX_BYTES = 20 * 1024 * 1024
MEDIA_TYPES = {"image", "audio", "video", "document"}


def download_bytes(url: str | None, media_id: str | None = None) -> tuple[bytes, str, str] | None:
    settings = get_settings()
    resolved = url if url and url.startswith(("http://", "https://")) else None
    content_type = "application/octet-stream"
    filename = "file"

    if media_id and not resolved and settings.whatsapp_token:
        meta_url = f"https://graph.facebook.com/{settings.whatsapp_graph_version}/{media_id}"
        with httpx.Client(timeout=20.0) as client:
            response = client.get(meta_url, headers={"Authorization": f"Bearer {settings.whatsapp_token}"})
            response.raise_for_status()
            payload = response.json()
        resolved = payload.get("url")
        content_type = payload.get("mime_type") or content_type

    if not resolved or not str(resolved).startswith(("http://", "https://")):
        return None

    headers = _download_headers(str(resolved))
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        response = client.get(str(resolved), headers=headers)
        response.raise_for_status()
        blob = response.content
    if len(blob) > MAX_BYTES:
        logger.warning("Skipping media larger than %s bytes", MAX_BYTES)
        return None
    header_type = response.headers.get("content-type", "")
    if header_type:
        content_type = header_type.split(";", 1)[0].strip() or content_type
    path_name = urlparse(str(resolved)).path.rsplit("/", 1)[-1]
    if path_name and "." in path_name:
        filename = path_name[:120]
    return blob, content_type, filename


def _download_headers(url: str) -> dict[str, str]:
    settings = get_settings()
    host = urlparse(url).netloc.lower()
    headers: dict[str, str] = {}
    if settings.whatsapp_token and any(part in host for part in ("facebook.com", "fbcdn.net", "fbsbx.com")):
        headers["Authorization"] = f"Bearer {settings.whatsapp_token}"
    if settings.gupshup_api_key and "gupshup" in host:
        headers["apikey"] = settings.gupshup_api_key
    return headers


def maybe_store_media(message: NormalizedMessage) -> NormalizedMessage:
    if message.type not in MEDIA_TYPES:
        return message
    if not message.media_url and not message.media_id:
        return message
    try:
        storage = get_storage()
    except ValueError:
        logger.exception("Object storage is misconfigured")
        return message
    if storage is None:
        return message
    try:
        downloaded = download_bytes(message.media_url, message.media_id)
    except Exception:
        logger.exception("WhatsApp media download failed")
        return message
    if not downloaded:
        return message
    data, content_type, filename = downloaded
    try:
        uploaded = storage.upload(
            data,
            filename=message.media_filename or filename,
            content_type=message.media_content_type or content_type,
            folder="clara-whatsapp",
        )
    except Exception:
        logger.exception("Object storage upload failed")
        return message
    message.stored_url = uploaded.get("url")
    message.storage_key = uploaded.get("public_id")
    message.stored = bool(message.storage_key or message.stored_url)
    message.media_content_type = message.media_content_type or content_type
    message.media_filename = message.media_filename or filename
    return message


def archive_remote_media(message: NormalizedMessage) -> NormalizedMessage:
    """Best-effort copy of a remote media URL into B2. Never raises."""
    try:
        if message.storage_key or message.type not in MEDIA_TYPES:
            return message
        if not message.media_url or not message.media_url.startswith(("http://", "https://")):
            return message
        return maybe_store_media(message)
    except Exception:
        logger.exception("Skipping media archive")
        return message
