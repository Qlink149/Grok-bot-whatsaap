"""Turn Gupshup/Meta webhooks and Clara JSONL log lines into one message shape."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

TEMPLATE_RE = re.compile(r"\[template\s+([\w]+)(?:[^\]]*)?\]\s*(.*)", re.S)
BRACKET_MEDIA_RE = re.compile(
    r"^\[(voice|image|document|video|audio)(?:\s+|:)?\s*([^\]]*)\]\s*(.*)",
    re.S | re.I,
)
LOOSE_MEDIA_RE = re.compile(
    r"^\[(voice|image|document|video|audio):?\s*(.*)",
    re.S | re.I,
)
MEDIA_KIND = {"voice": "audio", "audio": "audio", "image": "image", "video": "video", "document": "document"}
PROVIDER_ID_RE = re.compile(r'"id"\s*:\s*"([^"\\]+)"')
FILENAME_RE = re.compile(r"\.[A-Za-z0-9]{2,5}$")
URL_RE = re.compile(r"https?://[^\s<>\"']+")
EMBEDDED_FILE_RE = re.compile(
    r"([\w][\w .()\-]{0,100}?\.(?:jpg|jpeg|png|gif|webp|pdf|ogg|mp3|m4a|opus|mp4|mov|webm|docx?|txt))",
    re.I,
)
EXT_KIND = {
    "jpg": "image",
    "jpeg": "image",
    "png": "image",
    "gif": "image",
    "webp": "image",
    "ogg": "audio",
    "mp3": "audio",
    "m4a": "audio",
    "opus": "audio",
    "mp4": "video",
    "mov": "video",
    "webm": "video",
    "pdf": "document",
    "doc": "document",
    "docx": "document",
    "txt": "document",
}

MESSAGE_TYPES = {"text", "image", "audio", "video", "document", "template", "note"}
STATUS_MAP = {
    "enqueued": "queued",
    "queued": "queued",
    "sent": "sent",
    "delivered": "delivered",
    "read": "read",
    "failed": "failed",
    "deleted": "deleted",
}


def pick(data: dict, *keys):
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return value
    return None


def as_utc(value: datetime | None) -> datetime | None:
    """UTC, truncated to milliseconds so a re-import matches BSON's precision."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)
    return value.replace(microsecond=(value.microsecond // 1000) * 1000)


def parse_ts(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, datetime):
            return as_utc(value)
        if isinstance(value, (int, float)) or (
            isinstance(value, str) and re.fullmatch(r"\d+(\.\d+)?", value.strip())
        ):
            number = float(value)
            if number > 1e11:
                number = number / 1000.0
            return datetime.fromtimestamp(number, timezone.utc)
        text = str(value).strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        return as_utc(parsed)
    except (TypeError, ValueError, OSError):
        return None


def parse_http(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(str(value).strip().split()[0])
    except ValueError:
        return None


def normalize_number(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        value = pick(value, "phone", "wa_id", "number") or ""
    raw = str(value).strip()
    if raw.startswith("+"):
        raw = raw[1:].strip()
    if "X" in raw.upper():
        kept = "".join(ch for ch in raw if ch.isdigit() or ch.upper() == "X")
        return kept
    digits = "".join(ch for ch in raw if ch.isdigit())
    return digits or raw


def extract_provider_id(resp: Any) -> str | None:
    if resp is None or resp == "":
        return None
    if isinstance(resp, dict):
        messages = resp.get("messages") or []
        if messages and isinstance(messages[0], dict) and messages[0].get("id"):
            return str(messages[0]["id"])
        if resp.get("messageId"):
            return str(resp["messageId"])
        return None
    text = str(resp)
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        parsed = None
    if isinstance(parsed, dict):
        found = extract_provider_id(parsed)
        if found:
            return found
    match = PROVIDER_ID_RE.search(text)
    return match.group(1) if match else None


def looks_like_filename(name: str) -> bool:
    return bool(name and FILENAME_RE.search(name.strip()))


def direction_of(record: dict) -> str:
    raw = str(pick(record, "dir", "direction") or "").strip().lower()
    if raw in {"in", "inbound", "incoming", "received"}:
        return "in"
    if raw.startswith("out") or raw in {"sent", "send", "outbound"}:
        return "out"
    if raw in {"note", "held"}:
        return raw
    if raw == "system":
        return "note"
    if record.get("to") and not record.get("from"):
        return "out"
    if record.get("from") and not record.get("to"):
        return "in"
    return ""


def number_of(record: dict, direction: str) -> str:
    if direction == "out":
        value = pick(record, "to", "recipient", "destination", "number", "phone")
    elif direction == "in":
        value = pick(record, "from", "sender", "source", "number", "phone")
    else:
        value = pick(record, "number", "to", "from", "phone")
    return normalize_number(value)


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return str(value.get("body") or value.get("text") or json.dumps(value))
    return str(value)


@dataclass
class NormalizedMessage:
    dedupe_key: str
    direction: str
    number: str
    text: str
    type: str
    ts: datetime
    name: str | None = None
    external_id: str | None = None
    provider_id: str | None = None
    template: str | None = None
    template_params: list | None = None
    transcript: str | None = None
    media_id: str | None = None
    media_url: str | None = None
    media_filename: str | None = None
    media_content_type: str | None = None
    original_path: str | None = None
    stored_url: str | None = None
    storage_key: str | None = None
    stored: bool = False
    http_status: int | None = None
    provider_response: str | None = None
    delivery_status: str | None = None
    delivery_error: dict | None = None
    source: str = "import"
    raw: dict | None = None
    extra: dict = field(default_factory=dict)

    def to_doc(self) -> dict:
        media = None
        if self.type in {"image", "audio", "video", "document"} or any(
            [self.media_id, self.media_url, self.stored_url, self.storage_key, self.original_path, self.transcript]
        ):
            url = self.stored_url or (self.media_url if self.media_url and self.media_url.startswith("http") else None)
            media = {
                "kind": self.type if self.type in {"image", "audio", "video", "document"} else None,
                "media_id": self.media_id,
                "source_url": self.media_url,
                "url": url,
                "storage_key": self.storage_key,
                "filename": self.media_filename,
                "content_type": self.media_content_type,
                "original_path": self.original_path,
                "stored": bool(self.stored and (self.storage_key or self.stored_url)),
            }
        return {
            "dedupe_key": self.dedupe_key,
            "direction": self.direction,
            "number": self.number,
            "name": self.name,
            "text": self.text,
            "type": self.type,
            "ts": self.ts,
            "external_id": self.external_id,
            "provider_id": self.provider_id,
            "template": self.template,
            "template_params": self.template_params,
            "transcript": self.transcript,
            "media": media,
            "http_status": self.http_status,
            "provider_response": self.provider_response,
            "delivery_status": self.delivery_status,
            "delivery_error": self.delivery_error,
            "source": self.source,
            "raw": self.raw,
        }


@dataclass
class StatusUpdate:
    dedupe_key: str
    message_ids: list[str]
    status: str
    number: str
    ts: datetime
    error: dict | None = None
    raw: dict | None = None

    def to_doc(self) -> dict:
        return {
            "dedupe_key": self.dedupe_key,
            "message_id": self.message_ids[0] if self.message_ids else None,
            "message_ids": self.message_ids,
            "status": self.status,
            "number": self.number,
            "ts": self.ts,
            "error": self.error,
            "raw": self.raw,
        }


def _fingerprint(*parts: str) -> str:
    payload = "|".join(parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:40]


def dedupe_key_for(
    *,
    direction: str,
    number: str,
    text: str,
    ts: datetime,
    external_id: str | None,
    provider_id: str | None,
    media_id: str | None,
    template: str | None,
) -> str:
    if direction == "in" and external_id:
        return f"in:{external_id}"
    if direction == "out" and provider_id:
        return f"out:{provider_id}"
    if external_id:
        return f"id:{external_id}"
    if media_id:
        return f"media:{direction}:{media_id}"
    return "fp:" + _fingerprint(
        direction,
        number,
        ts.isoformat(),
        text,
        template or "",
        media_id or "",
    )


def _explicit_type(record: dict) -> str:
    explicit = str(record.get("type") or "").strip().lower()
    if explicit in {"in", "out", "inbound", "outbound", "note", "held", "system", "sent", "send"}:
        return ""
    return {"voice": "audio", "file": "document", "sticker": "image", "img": "image"}.get(explicit, explicit)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return False


def _delivery_for_outbound(http_status: int | None, provider_response: str | None) -> str | None:
    if http_status is not None and 200 <= http_status < 300:
        return "sent"
    if http_status is None and provider_response and "messages" in provider_response:
        return "sent"
    if http_status is not None:
        return "failed"
    return None


def normalize_log_record(record: dict, source: str = "import") -> NormalizedMessage | None:
    if not isinstance(record, dict):
        return None
    direction = direction_of(record)
    if not direction:
        return None
    number = number_of(record, direction)
    if not number:
        return None

    original = _stringify(pick(record, "text", "body", "message", "msg", "content") or "")
    template = record.get("template")
    template = str(template) if template else None
    rendered = record.get("rendered")
    rendered = str(rendered) if rendered else None
    params = record.get("params")
    if not isinstance(params, list):
        params = record.get("template_params") if isinstance(record.get("template_params"), list) else None

    body = original
    template_match = TEMPLATE_RE.match(original.strip())
    if template_match:
        template = template or template_match.group(1)
        body = template_match.group(2).strip()
    if rendered:
        body = rendered

    bracket_kind = None
    bracket_name = ""
    bracket_rest = None
    if not template_match:
        bracket = BRACKET_MEDIA_RE.match(original.strip())
        if bracket:
            bracket_kind = MEDIA_KIND[bracket.group(1).lower()]
            bracket_name = bracket.group(2).strip()
            bracket_rest = bracket.group(3).strip()
        else:
            loose = LOOSE_MEDIA_RE.match(original.strip())
            if loose:
                bracket_kind = MEDIA_KIND[loose.group(1).lower()]
                bracket_rest = loose.group(2).strip()

    explicit = _explicit_type(record)
    kind = explicit or bracket_kind or ("template" if template else "text")
    if direction in {"note", "held"} and kind == "text":
        kind = "note"
    if kind not in MESSAGE_TYPES:
        kind = "text"

    text = body
    filename = None
    if bracket_rest is not None and not rendered and not template_match:
        if looks_like_filename(bracket_name):
            filename = bracket_name.strip()
            text = bracket_rest
        else:
            text = (bracket_name or bracket_rest).strip()

    transcript = record.get("transcript")
    transcript = transcript.strip() if isinstance(transcript, str) and transcript.strip() else None
    if kind == "audio" and not transcript and text:
        transcript = text

    media_id_value = pick(record, "media_id", "mediaId")
    media_id = str(media_id_value) if media_id_value else None
    path = pick(record, "audio", "file", "media_url")
    nested_media = record.get("media") if isinstance(record.get("media"), dict) else None
    if isinstance(record.get("media"), str):
        path = path or record.get("media")
    elif nested_media:
        path = path or nested_media.get("url") or nested_media.get("source_url")
    path = str(path) if path else None
    media_url = path if path and path.startswith(("http://", "https://")) else None
    original_path = path if path and not media_url else None
    if not filename and original_path:
        filename = original_path.rsplit("/", 1)[-1]
    if not filename and isinstance(record.get("file"), str) and kind != "audio":
        filename = str(record["file"]).rsplit("/", 1)[-1]

    ts = parse_ts(pick(record, "ts", "timestamp", "time", "date")) or datetime.now(timezone.utc)
    external_raw = pick(record, "id", "message_id", "wamid")
    external_id = str(external_raw) if external_raw else None
    resp = record.get("resp")
    if isinstance(resp, (dict, list)):
        provider_response = json.dumps(resp)
    elif resp is None or resp == "":
        provider_response = None
    else:
        provider_response = str(resp)
    provider_id = extract_provider_id(resp)
    http_status = parse_http(record.get("http"))
    delivery = _delivery_for_outbound(http_status, provider_response) if direction == "out" else None
    name = record.get("name")
    name = str(name).strip() if name else None
    storage_key = pick(record, "storage_key", "storageKey")
    stored_value = record.get("stored")
    if nested_media:
        storage_key = storage_key or nested_media.get("storage_key") or nested_media.get("storageKey")
        if stored_value is None and "stored" in nested_media:
            stored_value = nested_media.get("stored")
    storage_key = str(storage_key).strip() if storage_key else None
    stored = bool(storage_key) or _as_bool(stored_value)

    key = dedupe_key_for(
        direction=direction,
        number=number,
        text=text,
        ts=ts,
        external_id=external_id,
        provider_id=provider_id,
        media_id=media_id,
        template=template,
    )
    message = NormalizedMessage(
        dedupe_key=key,
        direction=direction,
        number=number,
        text=text,
        type=kind,
        ts=ts,
        name=name or None,
        external_id=external_id,
        provider_id=provider_id,
        template=template,
        template_params=params,
        transcript=transcript,
        media_id=media_id,
        media_url=media_url,
        media_filename=filename,
        original_path=original_path,
        storage_key=storage_key,
        stored=stored,
        http_status=http_status,
        provider_response=provider_response,
        delivery_status=delivery,
        source=source,
        raw=record,
    )
    _enrich_embedded_media(message)
    return message


def _clean_url(url: str) -> str:
    return url.rstrip(").,;]>\"'")


def _enrich_embedded_media(message: NormalizedMessage) -> None:
    """Pull a filename and http URL out of captions like '[image] name.jpg https://...'."""
    urls = [_clean_url(match) for match in URL_RE.findall(message.text or "")]
    if message.media_url:
        urls = [message.media_url, *[url for url in urls if url != message.media_url]]
    filename = message.media_filename
    if not filename:
        found = EMBEDDED_FILE_RE.search(message.text or "")
        if found:
            filename = found.group(1).strip()
    kind = message.type if message.type in {"image", "audio", "video", "document"} else None
    if not kind and filename and "." in filename:
        kind = EXT_KIND.get(filename.rsplit(".", 1)[-1].lower())
    if not kind:
        return
    if message.type == "text":
        message.type = kind
    if filename and not message.media_filename:
        message.media_filename = filename
    if not message.media_url and urls:
        message.media_url = urls[0]


def _status_update(ids: list[str], status: str, number: str, ts: datetime, error: dict | None, raw: dict) -> StatusUpdate | None:
    mapped = STATUS_MAP.get(status.lower())
    if not mapped:
        return None
    cleaned = []
    for item in ids:
        if item and str(item) not in cleaned:
            cleaned.append(str(item))
    anchor = cleaned[0] if cleaned else ""
    return StatusUpdate(
        dedupe_key="st:" + _fingerprint(anchor, mapped, ts.isoformat(), number),
        message_ids=cleaned,
        status=mapped,
        number=number,
        ts=ts,
        error=error,
        raw=raw,
    )


def parse_gupshup_message(body: dict) -> list[NormalizedMessage]:
    payload = body.get("payload") or {}
    if not isinstance(payload, dict):
        return []
    sender = payload.get("sender") if isinstance(payload.get("sender"), dict) else {}
    number = normalize_number(payload.get("source") or sender.get("phone"))
    if not number:
        return []
    content = payload.get("payload") if isinstance(payload.get("payload"), dict) else {}
    message_type = str(payload.get("type") or "text").lower()
    ts = parse_ts(body.get("timestamp")) or datetime.now(timezone.utc)
    text = ""
    media_url = None
    content_type = None
    filename = None
    if message_type in {"text", "txt"}:
        text = str(content.get("text") or "")
        message_type = "text"
    elif message_type in {"button_reply", "list_reply", "quick_reply", "button"}:
        text = str(content.get("title") or content.get("text") or content.get("postbackText") or "")
        message_type = "text"
    elif message_type in {"image", "audio", "video", "file", "document", "sticker", "voice"}:
        media_url = content.get("url")
        content_type = content.get("contentType") or content.get("content_type") or content.get("mimeType")
        filename = content.get("name") or content.get("filename")
        text = str(content.get("caption") or "")
        message_type = {"voice": "audio", "file": "document", "sticker": "image"}.get(message_type, message_type)
    else:
        text = str(content.get("text") or content.get("caption") or "")
        message_type = "text"
    if message_type not in MESSAGE_TYPES:
        message_type = "text"
    external_id = str(payload.get("id") or "") or None
    name = sender.get("name") or None
    transcript = text if message_type == "audio" and text else None
    key = dedupe_key_for(
        direction="in",
        number=number,
        text=text,
        ts=ts,
        external_id=external_id,
        provider_id=None,
        media_id=str(content.get("id")) if content.get("id") else None,
        template=None,
    )
    return [
        NormalizedMessage(
            dedupe_key=key,
            direction="in",
            number=number,
            text=text,
            type=message_type,
            ts=ts,
            name=str(name).strip() if name else None,
            external_id=external_id,
            media_url=str(media_url) if media_url else None,
            media_filename=str(filename) if filename else None,
            media_content_type=str(content_type) if content_type else None,
            media_id=str(content.get("id")) if content.get("id") else None,
            transcript=transcript,
            source="webhook",
            raw=body,
        )
    ]


def parse_gupshup_status(body: dict) -> StatusUpdate | None:
    payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
    inner = payload.get("payload") if isinstance(payload.get("payload"), dict) else {}
    status = str(payload.get("type") or inner.get("type") or "")
    ids = [payload.get("id"), payload.get("gsId"), inner.get("whatsappMessageId"), inner.get("id"), inner.get("gsId")]
    ts = parse_ts(inner.get("ts")) or parse_ts(body.get("timestamp")) or datetime.now(timezone.utc)
    number = normalize_number(payload.get("destination"))
    error = None
    if status.lower() == "failed":
        error = {"code": inner.get("code"), "reason": inner.get("reason") or inner.get("title")}
    return _status_update(ids, status, number, ts, error, body)


def _meta_contacts(value: dict) -> dict[str, str]:
    names = {}
    for contact in value.get("contacts") or []:
        if not isinstance(contact, dict):
            continue
        wa_id = normalize_number(contact.get("wa_id"))
        profile = contact.get("profile") if isinstance(contact.get("profile"), dict) else {}
        if wa_id and profile.get("name"):
            names[wa_id] = str(profile["name"])
    return names


def parse_meta_message(message: dict, names: dict[str, str], raw: dict) -> NormalizedMessage | None:
    number = normalize_number(message.get("from"))
    if not number:
        return None
    message_type = str(message.get("type") or "text").lower()
    ts = parse_ts(message.get("timestamp")) or datetime.now(timezone.utc)
    text = ""
    media_id = None
    content_type = None
    filename = None
    if message_type == "text":
        text = str((message.get("text") or {}).get("body") or "")
    elif message_type == "button":
        text = str((message.get("button") or {}).get("text") or "")
        message_type = "text"
    elif message_type == "interactive":
        interactive = message.get("interactive") or {}
        if interactive.get("type") == "button_reply":
            text = str((interactive.get("button_reply") or {}).get("title") or "")
        elif interactive.get("type") == "list_reply":
            text = str((interactive.get("list_reply") or {}).get("title") or "")
        message_type = "text"
    elif message_type in {"image", "audio", "video", "document", "sticker", "voice"}:
        block_name = "audio" if message_type == "voice" else message_type
        block = message.get(block_name) if isinstance(message.get(block_name), dict) else {}
        if message_type == "voice":
            block = message.get("audio") if isinstance(message.get("audio"), dict) else block
        media_id = block.get("id")
        content_type = block.get("mime_type")
        filename = block.get("filename")
        text = str(block.get("caption") or "")
        message_type = {"voice": "audio", "sticker": "image"}.get(message_type, message_type)
    else:
        message_type = "text"
    if message_type not in MESSAGE_TYPES:
        message_type = "text"
    external_id = str(message.get("id") or "") or None
    transcript = text if message_type == "audio" and text else None
    return NormalizedMessage(
        dedupe_key=dedupe_key_for(
            direction="in",
            number=number,
            text=text,
            ts=ts,
            external_id=external_id,
            provider_id=None,
            media_id=str(media_id) if media_id else None,
            template=None,
        ),
        direction="in",
        number=number,
        text=text,
        type=message_type,
        ts=ts,
        name=names.get(number),
        external_id=external_id,
        media_id=str(media_id) if media_id else None,
        media_filename=str(filename) if filename else None,
        media_content_type=str(content_type) if content_type else None,
        transcript=transcript,
        source="webhook",
        raw=raw,
    )


def parse_meta_status(status: dict, raw: dict) -> StatusUpdate | None:
    errors = status.get("errors") or []
    error = None
    if errors and isinstance(errors[0], dict):
        error = {"code": errors[0].get("code"), "reason": errors[0].get("title") or errors[0].get("message")}
    ts = parse_ts(status.get("timestamp")) or datetime.now(timezone.utc)
    return _status_update(
        [status.get("id"), status.get("gs_id")],
        str(status.get("status") or ""),
        normalize_number(status.get("recipient_id")),
        ts,
        error,
        raw,
    )


def parse_meta(body: dict) -> tuple[list[NormalizedMessage], list[StatusUpdate]]:
    messages: list[NormalizedMessage] = []
    statuses: list[StatusUpdate] = []
    for entry in body.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            value = change.get("value") if isinstance(change, dict) else None
            if not isinstance(value, dict):
                continue
            names = _meta_contacts(value)
            for message in value.get("messages") or []:
                if isinstance(message, dict):
                    parsed = parse_meta_message(message, names, body)
                    if parsed:
                        messages.append(parsed)
            for status in value.get("statuses") or []:
                if isinstance(status, dict):
                    parsed_status = parse_meta_status(status, body)
                    if parsed_status:
                        statuses.append(parsed_status)
    return messages, statuses


def parse_webhook(body: Any) -> tuple[list[NormalizedMessage], list[StatusUpdate]]:
    if isinstance(body, list):
        messages: list[NormalizedMessage] = []
        statuses: list[StatusUpdate] = []
        for item in body:
            parsed_messages, parsed_statuses = parse_webhook(item)
            messages.extend(parsed_messages)
            statuses.extend(parsed_statuses)
        return messages, statuses
    if not isinstance(body, dict):
        return [], []
    if body.get("object") == "whatsapp_business_account" or isinstance(body.get("entry"), list):
        return parse_meta(body)
    event_type = str(body.get("type") or "")
    if event_type == "message":
        return parse_gupshup_message(body), []
    if event_type == "message-event":
        status = parse_gupshup_status(body)
        return [], ([status] if status else [])
    return [], []
