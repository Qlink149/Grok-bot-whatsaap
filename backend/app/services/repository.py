"""Mongo reads and idempotent writes for messages, contacts, and delivery status."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from app.config import get_settings
from app.db import ensure_indexes, get_db
from app.services.caption import visible_caption
from app.services.normalize import NormalizedMessage, StatusUpdate, as_utc, normalize_number
from app.services.translate import attach_translations
from app.storage.factory import get_storage

logger = logging.getLogger(__name__)
STATUS_RANK = {"queued": 1, "sent": 2, "delivered": 3, "read": 4}
WINDOW = timedelta(hours=24)
IST_OFFSET = timezone(timedelta(hours=5, minutes=30))


def better_status(current: str | None, new: str | None) -> str | None:
    if not new:
        return current
    if not current:
        return new
    if current == "failed":
        if new in {"delivered", "read"}:
            return new
        return current
    if new == "failed":
        if current in {"delivered", "read"}:
            return current
        return "failed"
    if new == "deleted":
        return current
    if STATUS_RANK.get(new, 0) > STATUS_RANK.get(current, 0):
        return new
    return current


def _merge_media(old: dict | None, new: dict | None) -> dict | None:
    if not old:
        return new
    if not new:
        return old
    merged = dict(old)
    for key, value in new.items():
        if value in (None, "", False) and key != "stored":
            continue
        if key == "url" and old.get("stored") and not new.get("stored"):
            continue
        if key == "stored" and old.get("stored"):
            continue
        merged[key] = value
    if new.get("storage_key"):
        merged["storage_key"] = new["storage_key"]
        merged["stored"] = True
    elif old.get("stored") and old.get("url"):
        merged["url"] = old["url"]
        merged["stored"] = True
    return merged


def _same_value(left, right) -> bool:
    if isinstance(left, datetime) and isinstance(right, datetime):
        return as_utc(left) == as_utc(right)
    return left == right


def _changed(existing: dict, doc: dict) -> bool:
    ignore = {"raw", "created_at", "updated_at", "_id"}
    for key, value in doc.items():
        if key in ignore:
            continue
        if not _same_value(existing.get(key), value):
            return True
    return False


def upsert_message(message: NormalizedMessage, db=None) -> str:
    database = db if db is not None else get_db()
    ensure_indexes()
    doc = message.to_doc()
    now = datetime.now(timezone.utc)
    existing = database.messages.find_one({"dedupe_key": message.dedupe_key})
    if existing is None:
        doc["created_at"] = now
        doc["updated_at"] = now
        try:
            database.messages.insert_one(doc)
        except DuplicateKeyError:
            existing = database.messages.find_one({"dedupe_key": message.dedupe_key})
        else:
            _apply_known_statuses(database, message)
            touch_contact(database, message, increment=True)
            return "inserted"
    merged_media = _merge_media(existing.get("media"), doc.get("media"))
    delivery = better_status(existing.get("delivery_status"), doc.get("delivery_status"))
    candidate = dict(doc)
    candidate["media"] = merged_media
    candidate["delivery_status"] = delivery
    if not candidate.get("delivery_error"):
        candidate["delivery_error"] = existing.get("delivery_error")
    if not _changed(existing, candidate):
        return "unchanged"
    candidate["updated_at"] = now
    candidate.pop("created_at", None)
    database.messages.update_one({"_id": existing["_id"]}, {"$set": candidate})
    touch_contact(database, message, increment=False)
    return "updated"


def _apply_known_statuses(database, message: NormalizedMessage) -> None:
    ids = [item for item in (message.provider_id, message.external_id) if item]
    if not ids:
        return
    events = database.status_events.find({"message_ids": {"$in": ids}})
    for event in events:
        apply_status(
            StatusUpdate(
                dedupe_key=event["dedupe_key"],
                message_ids=event.get("message_ids") or [],
                status=event.get("status"),
                number=event.get("number") or "",
                ts=as_utc(event.get("ts")) or datetime.now(timezone.utc),
                error=event.get("error"),
                raw=event.get("raw"),
            ),
            db=database,
            record_event=False,
        )


def apply_status(status: StatusUpdate, db=None, record_event: bool = True) -> int:
    database = db if db is not None else get_db()
    ensure_indexes()
    if record_event:
        try:
            database.status_events.insert_one(status.to_doc())
        except DuplicateKeyError:
            pass
    if not status.message_ids:
        return 0
    query = {
        "$or": [
            {"provider_id": {"$in": status.message_ids}},
            {"external_id": {"$in": status.message_ids}},
        ]
    }
    updated = 0
    for doc in database.messages.find(query):
        new_status = better_status(doc.get("delivery_status"), status.status)
        changes = {}
        if new_status != doc.get("delivery_status"):
            changes["delivery_status"] = new_status
        if status.error and status.status == "failed":
            changes["delivery_error"] = status.error
        if changes:
            changes["updated_at"] = datetime.now(timezone.utc)
            database.messages.update_one({"_id": doc["_id"]}, {"$set": changes})
            updated += 1
    return updated


def touch_contact(database, message: NormalizedMessage, increment: bool) -> None:
    existing = database.contacts.find_one({"number": message.number}) or {}
    now = datetime.now(timezone.utc)
    fields = {"updated_at": now, "number": message.number}
    if message.name and message.direction == "in":
        fields["profile_name"] = message.name
    elif message.name and not existing.get("profile_name"):
        fields["profile_name"] = message.name
    last = as_utc(existing.get("last_message_at"))
    if last is None or message.ts >= last:
        preview = (message.text or message.transcript or "").replace("\n", " ")
        fields["last_message_at"] = message.ts
        fields["last_preview"] = preview[:180]
        fields["last_direction"] = message.direction
        fields["last_type"] = message.type
    if message.direction == "in":
        last_in = as_utc(existing.get("last_inbound_at"))
        if last_in is None or message.ts >= last_in:
            fields["last_inbound_at"] = message.ts
    update: dict = {
        "$set": fields,
        "$setOnInsert": {"created_at": now, "display_name": None, "notes": "", "tags": []},
    }
    if increment:
        if message.direction == "in":
            update["$inc"] = {"inbound_count": 1}
        elif message.direction == "out":
            update["$inc"] = {"outbound_count": 1}
        else:
            update["$inc"] = {"note_count": 1}
    database.contacts.update_one({"number": message.number}, update, upsert=True)


def contact_name(contact: dict) -> str:
    return contact.get("display_name") or contact.get("profile_name") or f"+{contact.get('number', '')}"


def window_open(contact: dict, now: datetime | None = None) -> bool:
    last = as_utc(contact.get("last_inbound_at"))
    if last is None:
        return False
    now = now or datetime.now(timezone.utc)
    return now - last <= WINDOW


def _iso(value) -> str | None:
    stamped = as_utc(value) if isinstance(value, datetime) else None
    if stamped is None:
        return None
    return stamped.isoformat()


def _playback_url(media: dict) -> str | None:
    """Playable URL only after the file is in our storage. Temporary host links stay on original_url."""
    if not media.get("stored"):
        return None
    key = media.get("storage_key")
    source = media.get("source_url")
    if key:
        try:
            storage = get_storage()
        except ValueError:
            storage = None
        if storage is not None and hasattr(storage, "url_for"):
            try:
                signed = storage.url_for(key)
                if signed:
                    return signed
            except Exception:
                logger.exception("Could not sign a Backblaze download URL")
    stored_url = media.get("url")
    if stored_url and stored_url != source:
        return stored_url
    return None


def serialize_message(doc: dict) -> dict:
    media = doc.get("media") if isinstance(doc.get("media"), dict) else None
    public_media = None
    kind = (media or {}).get("kind") or (doc.get("type") if doc.get("type") in {"image", "audio", "video", "document"} else None)
    stored = bool((media or {}).get("stored") and (media or {}).get("storage_key"))
    original_url = (media or {}).get("source_url") if media else None
    if kind:
        public_media = {
            "kind": kind,
            "url": _playback_url(media or {}),
            "original_url": original_url,
            "filename": (media or {}).get("filename"),
            "content_type": (media or {}).get("content_type"),
            "media_id": (media or {}).get("media_id"),
            "stored": bool((media or {}).get("stored")),
            "original_path": (media or {}).get("original_path"),
        }
    ts = doc.get("ts")
    return {
        "_id": str(doc.get("_id")),
        "direction": doc.get("direction"),
        "number": doc.get("number"),
        "name": doc.get("name"),
        "type": doc.get("type"),
        "text": visible_caption(
            doc.get("text") or "",
            stored=stored,
            source_url=original_url,
            filename=(media or {}).get("filename") if media else None,
        ),
        "transcript": doc.get("transcript"),
        "template": doc.get("template"),
        "template_params": doc.get("template_params") or [],
        "ts": _iso(ts),
        "timestamp": int(as_utc(ts).timestamp()) if isinstance(ts, datetime) else None,
        "status": doc.get("delivery_status"),
        "delivery_error": doc.get("delivery_error"),
        "http_status": doc.get("http_status"),
        "media": public_media,
        "source": doc.get("source"),
    }


def serialize_contact(doc: dict) -> dict:
    inbound = int(doc.get("inbound_count") or 0)
    outbound = int(doc.get("outbound_count") or 0)
    notes = int(doc.get("note_count") or 0)
    return {
        "number": doc.get("number"),
        "name": contact_name(doc),
        "profile_name": doc.get("profile_name"),
        "display_name": doc.get("display_name"),
        "notes": doc.get("notes") or "",
        "tags": doc.get("tags") or [],
        "last_message_at": _iso(doc.get("last_message_at")),
        "last_inbound_at": _iso(doc.get("last_inbound_at")),
        "last_preview": doc.get("last_preview") or "",
        "last_direction": doc.get("last_direction"),
        "last_type": doc.get("last_type"),
        "inbound_count": inbound,
        "outbound_count": outbound,
        "note_count": notes,
        "message_count": inbound + outbound + notes,
        "window_open": window_open(doc),
    }


def list_conversations(q: str = "", page: int = 1, limit: int = 30, db=None) -> dict:
    database = db if db is not None else get_db()
    query: dict = {}
    if q:
        pattern = re.escape(q.strip())
        query = {
            "$or": [
                {"number": {"$regex": pattern, "$options": "i"}},
                {"profile_name": {"$regex": pattern, "$options": "i"}},
                {"display_name": {"$regex": pattern, "$options": "i"}},
                {"last_preview": {"$regex": pattern, "$options": "i"}},
            ]
        }
    total = database.contacts.count_documents(query)
    cursor = (
        database.contacts.find(query)
        .sort([("last_message_at", -1)])
        .skip(max(page - 1, 0) * limit)
        .limit(limit)
    )
    return {
        "results": [serialize_contact(doc) for doc in cursor],
        "total": total,
        "page": page,
        "limit": limit,
    }


def list_messages(number: str, limit: int = 50, before: datetime | None = None, db=None) -> dict:
    database = db if db is not None else get_db()
    query: dict = {"number": number}
    if before is not None:
        query["ts"] = {"$lt": before}
    rows = list(database.messages.find(query).sort([("ts", -1), ("_id", -1)]).limit(limit + 1))
    has_more = len(rows) > limit
    rows = rows[:limit]
    rows.reverse()
    messages = [serialize_message(doc) for doc in rows]
    try:
        attach_translations(messages)
    except Exception:
        logger.exception("Translation lookup skipped")
    return {"messages": messages, "has_more": has_more}


def list_contacts(q: str = "", page: int = 1, limit: int = 50, db=None) -> dict:
    return list_conversations(q=q, page=page, limit=limit, db=db)


def get_contact(number: str, db=None) -> dict | None:
    database = db if db is not None else get_db()
    doc = database.contacts.find_one({"number": number})
    return serialize_contact(doc) if doc else None


def delete_test_number(number: str, db=None) -> dict:
    """Erase one allowlisted number. Does not touch object storage or other contacts."""
    database = db if db is not None else get_db()
    normalized = normalize_number(number)
    allowed = {
        normalize_number(part)
        for part in get_settings().test_numbers.split(",")
        if part.strip()
    }
    if not normalized or normalized not in allowed:
        return {"allowed": False, "number": normalized}
    owned = list(database.messages.find({"number": normalized}, {"provider_id": 1, "external_id": 1}))
    ids = [value for doc in owned for value in (doc.get("provider_id"), doc.get("external_id")) if value]
    messages = database.messages.delete_many({"number": normalized})
    event_filter: dict = {"number": normalized}
    if ids:
        event_filter = {
            "$or": [
                {"number": normalized},
                {"message_id": {"$in": ids}},
                {"message_ids": {"$in": ids}},
            ]
        }
    events = database.status_events.delete_many(event_filter)
    contacts = database.contacts.delete_many({"number": normalized})
    return {
        "allowed": True,
        "number": normalized,
        "messages": messages.deleted_count,
        "status_events": events.deleted_count,
        "contacts": contacts.deleted_count,
    }


def update_contact(number: str, *, display_name=None, notes=None, tags=None, db=None) -> dict | None:
    database = db if db is not None else get_db()
    fields: dict = {"updated_at": datetime.now(timezone.utc)}
    if display_name is not None:
        fields["display_name"] = display_name.strip() or None
    if notes is not None:
        fields["notes"] = notes
    if tags is not None:
        fields["tags"] = list(tags)
    result = database.contacts.update_one({"number": number}, {"$set": fields})
    if result.matched_count == 0:
        return None
    return get_contact(number, db=database)


def list_templates(db=None) -> list[dict]:
    database = db if db is not None else get_db()
    buckets: dict[str, dict] = {}
    for doc in database.messages.find({"template": {"$nin": [None, ""]}}):
        name = doc["template"]
        bucket = buckets.setdefault(
            name,
            {"name": name, "count": 0, "last_used": None, "sample_params": None, "sample_text": None},
        )
        bucket["count"] += 1
        ts = as_utc(doc.get("ts"))
        if bucket["last_used"] is None or (ts and ts >= bucket["last_used"]):
            bucket["last_used"] = ts
            bucket["sample_params"] = doc.get("template_params") or []
            bucket["sample_text"] = doc.get("text") or ""
    rows = []
    for bucket in buckets.values():
        rows.append(
            {
                "name": bucket["name"],
                "count": bucket["count"],
                "last_used": _iso(bucket["last_used"]),
                "sample_params": bucket["sample_params"] or [],
                "sample_text": bucket["sample_text"] or "",
            }
        )
    rows.sort(key=lambda item: item["last_used"] or "", reverse=True)
    return rows


def _period_start(period: str, now: datetime) -> datetime | None:
    if period == "day":
        return now - timedelta(days=1)
    if period == "week":
        return now - timedelta(days=7)
    if period == "month":
        return now - timedelta(days=30)
    if period == "year":
        return now - timedelta(days=365)
    return None


def _bucket_key(ts: datetime, period: str) -> str:
    local = as_utc(ts).astimezone(IST_OFFSET)
    if period == "day":
        return local.strftime("%Y-%m-%dT%H")
    if period == "year":
        return local.strftime("%Y-%m")
    if period == "all":
        return local.strftime("%Y-%m")
    return local.strftime("%Y-%m-%d")


def stats(period: str = "all", db=None) -> dict:
    database = db if db is not None else get_db()
    now = datetime.now(timezone.utc)
    start = _period_start(period, now)
    query = {"ts": {"$gte": start}} if start else {}
    messages = list(database.messages.find(query, {"raw": 0, "provider_response": 0}))
    inbound = outbound = failed = media = templates = 0
    delivery = {"queued": 0, "sent": 0, "delivered": 0, "read": 0, "failed": 0}
    growth: dict[str, dict] = {}
    for doc in messages:
        direction = doc.get("direction")
        if direction == "in":
            inbound += 1
        elif direction == "out":
            outbound += 1
        status = doc.get("delivery_status")
        if status in delivery:
            delivery[status] += 1
        if status == "failed":
            failed += 1
        if doc.get("template"):
            templates += 1
        if doc.get("type") in {"image", "audio", "video", "document"}:
            media += 1
        ts = doc.get("ts")
        if isinstance(ts, datetime):
            key = _bucket_key(ts, period if period != "all" else "all")
            slot = growth.setdefault(key, {"period": key, "count": 0, "inbound": 0, "outbound": 0})
            slot["count"] += 1
            if direction == "in":
                slot["inbound"] += 1
            elif direction == "out":
                slot["outbound"] += 1
    read = delivery["read"]
    delivered_or_read = delivery["delivered"] + delivery["read"]
    outbound_known = outbound or 0
    return {
        "period": period,
        "conversations": database.contacts.count_documents({} if not start else {"last_message_at": {"$gte": start}}),
        "messages": len(messages),
        "inbound": inbound,
        "outbound": outbound,
        "failed": failed,
        "templates_used": templates,
        "media_messages": media,
        "delivery": delivery,
        "read_rate": (read / outbound_known) if outbound_known else 0,
        "delivered_rate": (delivered_or_read / outbound_known) if outbound_known else 0,
        "growth": [growth[key] for key in sorted(growth)],
    }
