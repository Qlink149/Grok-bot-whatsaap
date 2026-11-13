"""English translations for the inbox.

Same rules as the old static dashboard: langdetect, MyMemory with no API key,
480-character chunks, Croatian and Bosnian sent as Serbian, cache by sha1(text).
A failed call is not cached, so a later read can try again. Callers must not
treat a failure as an ingest error.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone

import httpx
from langdetect import DetectorFactory, detect_langs
from pymongo.errors import DuplicateKeyError

from app.config import get_settings
from app.db import ensure_indexes, get_db
from app.services.caption import visible_caption
from app.services.normalize import NormalizedMessage

logger = logging.getLogger(__name__)
DetectorFactory.seed = 0

MYMEMORY_URL = "https://api.mymemory.translated.net/get"
MYMEMORY_EMAIL = "yogansh@claraai.tech"
CHUNK = 480
_WORD = re.compile(r"\W+", re.UNICODE)


def cache_key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def detect_language(text: str) -> str:
    stripped = re.sub(r"https?://\S+|[\d\W_]+", " ", text or "").strip()
    if len(stripped) < 4:
        return "en"
    try:
        best = detect_langs(stripped)[0]
    except Exception:
        return "en"
    return best.lang if best.prob > 0.8 else "en"


def source_lang(lang: str) -> str:
    return {"hr": "sr", "bs": "sr"}.get(lang, lang)


def _fetch_mymemory(chunk: str, src: str) -> str:
    response = httpx.get(
        MYMEMORY_URL,
        params={"q": chunk, "langpair": f"{src}|en", "de": MYMEMORY_EMAIL},
        timeout=15,
    )
    response.raise_for_status()
    body = response.json()
    if body.get("responseStatus") != 200:
        raise RuntimeError(body.get("responseDetails") or "translation failed")
    return body.get("responseData", {}).get("translatedText") or ""


def translate_text(text: str, src: str, fetch=None) -> str:
    fetch = fetch or _fetch_mymemory
    parts = []
    for start in range(0, len(text), CHUNK):
        parts.append(fetch(text[start:start + CHUNK], src))
    return " ".join(part for part in parts if part)


def _same_words(left: str, right: str) -> bool:
    return _WORD.sub("", left or "").lower() == _WORD.sub("", right or "").lower()


def _cached(database, text: str) -> dict | None:
    found = database.translations.find_one({"key": cache_key(text)})
    if not found:
        return None
    return {"lang": found.get("lang"), "en": found.get("en")}


def lookup_translation(text: str, db=None, fetch=None) -> dict | None:
    if not get_settings().translate_enabled:
        return None
    if not text or not str(text).strip():
        return None
    database = db if db is not None else get_db()
    ensure_indexes()
    found = _cached(database, text)
    if found:
        return found
    lang = detect_language(text)
    doc = {"key": cache_key(text), "lang": lang, "updated_at": datetime.now(timezone.utc)}
    if lang != "en":
        try:
            doc["en"] = translate_text(text, source_lang(lang), fetch=fetch)
        except Exception:
            logger.info("Translation skipped", extra={"lang": lang})
            return None
    try:
        database.translations.insert_one(doc)
    except DuplicateKeyError:
        pass
    return {"lang": lang, "en": doc.get("en")}


def display_translation(text: str, cached: dict | None) -> dict | None:
    if not text or not cached or not cached.get("en"):
        return None
    if text.lstrip().startswith("["):
        return None
    if _same_words(text, cached["en"]):
        return None
    return {"lang": cached.get("lang") or "", "en": cached["en"]}


def remember_message(message: NormalizedMessage) -> None:
    caption = visible_caption(
        message.text or "",
        stored=bool(message.stored and message.storage_key),
        source_url=message.media_url,
        filename=message.media_filename,
    )
    seen = []
    for text in (caption, message.transcript or ""):
        if text and text not in seen:
            seen.append(text)
            lookup_translation(text)


def attach_translations(messages: list[dict], budget: int = 12) -> None:
    if not messages:
        return
    database = get_db()
    remaining = budget
    for message in messages:
        for field, target in (("text", "translation"), ("transcript", "transcript_translation")):
            text = message.get(field) or ""
            if not str(text).strip():
                continue
            cached = _cached(database, text)
            if cached is None and remaining > 0 and get_settings().translate_enabled:
                remaining -= 1
                cached = lookup_translation(text, db=database)
            shown = display_translation(text, cached)
            if shown:
                message[target] = shown
