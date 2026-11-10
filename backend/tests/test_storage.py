import pytest

from app.config import get_settings, reset_settings_cache
from app.storage.b2 import B2Storage, region_from_s3_endpoint
from app.storage.cloudinary_store import CloudinaryStorage
from app.storage.factory import get_storage, reset_storage_warning


class FakeS3:
    def __init__(self):
        self.puts = []
        self.presigns = []

    def put_object(self, **kwargs):
        self.puts.append(kwargs)

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        self.presigns.append({"operation": operation, "params": Params, "expires": ExpiresIn})
        return f"https://signed.example/{Params['Key']}?exp={ExpiresIn}"


@pytest.fixture(autouse=True)
def _clean_settings(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "none")
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "")
    monkeypatch.setenv("B2_KEY_ID", "")
    monkeypatch.setenv("B2_APPLICATION_KEY", "")
    monkeypatch.setenv("B2_BUCKET_NAME", "")
    monkeypatch.setenv("B2_S3_ENDPOINT", "")
    monkeypatch.setenv("B2_PUBLIC_URL_BASE", "")
    reset_settings_cache()
    reset_storage_warning()
    yield
    reset_settings_cache()
    reset_storage_warning()


def test_region_comes_from_the_s3_endpoint():
    assert region_from_s3_endpoint("https://s3.ca-east-006.backblazeb2.com") == "ca-east-006"
    assert region_from_s3_endpoint("https://s3.us-west-004.backblazeb2.com/extra") == "us-west-004"
    with pytest.raises(ValueError):
        region_from_s3_endpoint("https://s3.amazonaws.com")


def test_default_backend_is_b2_and_cloudinary_is_not_required(monkeypatch):
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    reset_settings_cache()
    assert get_settings().storage_backend == "b2"
    assert get_storage() is None


def test_missing_b2_credentials_skip_upload(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "b2")
    monkeypatch.setenv("B2_KEY_ID", "key")
    reset_settings_cache()
    assert get_storage() is None


def test_cloudinary_remains_optional(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "cloudinary")
    reset_settings_cache()
    assert get_storage() is None

    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "demo")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "key")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "secret")
    reset_settings_cache()
    assert isinstance(get_storage(), CloudinaryStorage)


def test_b2_upload_and_playback_use_presigned_gets(monkeypatch):
    fake = FakeS3()
    captured = {}

    def client(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return fake

    monkeypatch.setattr("app.storage.b2.boto3.client", client)
    storage = B2Storage(
        "key-id",
        "app-key",
        "clara-media",
        "https://s3.ca-east-006.backblazeb2.com",
        presign_expires=3600,
    )
    uploaded = storage.upload(b"hello", filename="note.ogg", content_type="audio/ogg", folder="clara-whatsapp")

    assert captured["args"] == ("s3",)
    assert captured["kwargs"]["endpoint_url"] == "https://s3.ca-east-006.backblazeb2.com"
    assert captured["kwargs"]["region_name"] == "ca-east-006"
    assert captured["kwargs"]["aws_access_key_id"] == "key-id"
    assert captured["kwargs"]["aws_secret_access_key"] == "app-key"
    assert fake.puts[0]["Bucket"] == "clara-media"
    assert fake.puts[0]["Body"] == b"hello"
    assert fake.puts[0]["ContentType"] == "audio/ogg"
    assert fake.puts[0]["Key"].startswith("clara-whatsapp/")
    assert fake.puts[0]["Key"].endswith("_note.ogg")
    assert fake.presigns[0]["operation"] == "get_object"
    assert fake.presigns[0]["params"] == {"Bucket": "clara-media", "Key": fake.puts[0]["Key"]}
    assert fake.presigns[0]["expires"] == 3600
    assert uploaded["public_id"] == fake.puts[0]["Key"]
    assert uploaded["url"].startswith("https://signed.example/")
    assert "Key" not in uploaded["url"] or fake.puts[0]["Key"] in uploaded["url"]

    again = storage.url_for(uploaded["public_id"])
    assert len(fake.presigns) == 2
    assert again.startswith("https://signed.example/")


def test_public_base_skips_presign(monkeypatch):
    fake = FakeS3()
    monkeypatch.setattr("app.storage.b2.boto3.client", lambda *args, **kwargs: fake)
    storage = B2Storage(
        "key-id",
        "app-key",
        "clara-media",
        "https://s3.ca-east-006.backblazeb2.com",
        public_url_base="https://media.example.com/",
    )
    uploaded = storage.upload(b"img", filename="pic.jpg", content_type="image/jpeg", folder="clara-whatsapp")
    assert fake.presigns == []
    assert uploaded["url"] == f"https://media.example.com/{uploaded['public_id']}"


def test_factory_builds_b2_from_the_expected_env_names(monkeypatch):
    fake = FakeS3()
    monkeypatch.setattr("app.storage.b2.boto3.client", lambda *args, **kwargs: fake)
    monkeypatch.setenv("STORAGE_BACKEND", "b2")
    monkeypatch.setenv("B2_KEY_ID", "key-id")
    monkeypatch.setenv("B2_APPLICATION_KEY", "app-key")
    monkeypatch.setenv("B2_BUCKET_NAME", "clara-media")
    monkeypatch.setenv("B2_S3_ENDPOINT", "https://s3.ca-east-006.backblazeb2.com")
    monkeypatch.setenv("B2_PRESIGN_EXPIRES_SECONDS", "120")
    reset_settings_cache()
    storage = get_storage()
    assert isinstance(storage, B2Storage)
    assert storage.bucket == "clara-media"
    assert storage.region == "ca-east-006"
    assert storage.presign_expires == 120


def test_thread_response_presigns_a_stored_object(db, monkeypatch):
    from app.services.repository import serialize_message

    fake = FakeS3()
    monkeypatch.setattr("app.storage.b2.boto3.client", lambda *args, **kwargs: fake)
    monkeypatch.setenv("STORAGE_BACKEND", "b2")
    monkeypatch.setenv("B2_KEY_ID", "key-id")
    monkeypatch.setenv("B2_APPLICATION_KEY", "app-key")
    monkeypatch.setenv("B2_BUCKET_NAME", "clara-media")
    monkeypatch.setenv("B2_S3_ENDPOINT", "https://s3.ca-east-006.backblazeb2.com")
    reset_settings_cache()
    reset_storage_warning()

    payload = serialize_message(
        {
            "_id": "abc",
            "direction": "in",
            "number": "919800000000",
            "type": "audio",
            "text": "",
            "media": {
                "kind": "audio",
                "url": "https://expired.example/old",
                "storage_key": "clara-whatsapp/voice.ogg",
                "filename": "voice.ogg",
                "stored": True,
            },
        }
    )
    assert payload["media"]["url"] == "https://signed.example/clara-whatsapp/voice.ogg?exp=86400"
    assert fake.puts == []
    assert fake.presigns[0]["params"]["Key"] == "clara-whatsapp/voice.ogg"


def test_unknown_backend_is_rejected(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    reset_settings_cache()
    with pytest.raises(ValueError):
        get_storage()
