import os

os.environ["MONGO_URI"] = "mongomock://clara-tests"
os.environ["MONGO_DB_NAME"] = "clara_whatsapp_test"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "secret"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["INGEST_API_KEY"] = "ingest-test-key"
os.environ["COOKIE_SECURE"] = "false"
os.environ["COOKIE_SAMESITE"] = "lax"
os.environ["STORAGE_BACKEND"] = "none"
os.environ["TRANSLATE_ENABLED"] = "false"
os.environ["WEBHOOK_VERIFY_TOKEN"] = "verify-token"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"

import mongomock
import pytest

from app.config import reset_settings_cache
from app.db import reset_state, set_client

reset_settings_cache()


@pytest.fixture()
def db():
    reset_settings_cache()
    set_client(mongomock.MongoClient())
    yield
    reset_state()


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
