import pytest

from app.config import reset_settings_cache
from app.storage.b2 import B2Storage
from app.storage.cloudinary_store import CloudinaryStorage
from app.storage.factory import get_storage, reset_storage_warning


@pytest.fixture(autouse=True)
def _clean_settings(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "none")
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "")
    monkeypatch.setenv("B2_KEY_ID", "")
    monkeypatch.setenv("B2_APPLICATION_KEY", "")
    monkeypatch.setenv("B2_BUCKET", "")
    monkeypatch.setenv("B2_ENDPOINT", "")
    reset_settings_cache()
    reset_storage_warning()
    yield
    reset_settings_cache()
    reset_storage_warning()


def test_missing_credentials_skip_upload(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "cloudinary")
    reset_settings_cache()
    assert get_storage() is None

    monkeypatch.setenv("STORAGE_BACKEND", "b2")
    reset_settings_cache()
    reset_storage_warning()
    assert get_storage() is None


def test_factory_selects_implementation(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "cloudinary")
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "demo")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "key")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "secret")
    reset_settings_cache()
    assert isinstance(get_storage(), CloudinaryStorage)

    monkeypatch.setenv("STORAGE_BACKEND", "b2")
    monkeypatch.setenv("B2_KEY_ID", "key")
    monkeypatch.setenv("B2_APPLICATION_KEY", "secret")
    monkeypatch.setenv("B2_BUCKET", "clara-whatsapp")
    monkeypatch.setenv("B2_ENDPOINT", "https://s3.us-west-004.backblazeb2.com")
    monkeypatch.setenv("B2_PUBLIC_URL_BASE", "https://media.example.com")
    reset_settings_cache()
    storage = get_storage()
    assert isinstance(storage, B2Storage)


def test_unknown_backend_is_rejected(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    reset_settings_cache()
    with pytest.raises(ValueError):
        get_storage()
