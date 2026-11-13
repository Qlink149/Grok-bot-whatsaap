"""Mongo connection. Tests and local dry-runs can inject a client."""

from pymongo import MongoClient

from app.config import get_settings

_client = None
_indexed = False


def reset_state() -> None:
    global _client, _indexed
    _client = None
    _indexed = False


def set_client(client) -> None:
    global _client, _indexed
    _client = client
    _indexed = False


def get_client():
    global _client
    if _client is None:
        settings = get_settings()
        uri = settings.mongo_uri
        if uri.startswith("mongomock"):
            import mongomock

            _client = mongomock.MongoClient()
        else:
            _client = MongoClient(uri, serverSelectionTimeoutMS=8000)
    return _client


def get_db():
    return get_client()[get_settings().mongo_db_name]


def ensure_indexes() -> None:
    global _indexed
    if _indexed:
        return
    db = get_db()
    db.messages.create_index("dedupe_key", unique=True)
    db.messages.create_index([("number", 1), ("ts", 1)])
    db.messages.create_index("provider_id")
    db.messages.create_index("external_id")
    db.contacts.create_index("number", unique=True)
    db.status_events.create_index("dedupe_key", unique=True)
    db.status_events.create_index("message_id")
    db.translations.create_index("key", unique=True)
    _indexed = True
