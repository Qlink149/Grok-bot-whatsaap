from app.config import reset_settings_cache
from app.db import get_db
from app.services.caption import visible_caption
from app.services.normalize import normalize_log_record
from app.services.repository import serialize_message
from app.storage.factory import reset_storage_warning


def test_caption_drops_the_original_url_once_it_is_stored():
    text = "story_pikado.jpg https://litter.catbox.moe/mpecwc.jpg\n\nMiro, šaljem vam još jednom probnu objavu"
    shown = visible_caption(
        text,
        stored=True,
        source_url="https://litter.catbox.moe/mpecwc.jpg",
        filename="story_pikado.jpg",
    )
    assert "litter.catbox" not in shown
    assert "story_pikado.jpg" not in shown
    assert shown.startswith("Miro")


def test_embedded_litterbox_link_becomes_media():
    message = normalize_log_record(
        {
            "ts": "2026-11-11T08:56:00Z",
            "direction": "out",
            "number": "38763413130",
            "text": "[image] story_pikado.jpg https://litter.catbox.moe/mpecwc.jpg\n\nMiro, šaljem",
            "http": 200,
            "resp": '{"messages":[{"id":"img-1"}]}',
        }
    )
    assert message.type == "image"
    assert message.media_filename == "story_pikado.jpg"
    assert message.media_url == "https://litter.catbox.moe/mpecwc.jpg"
    view = serialize_message(message.to_doc() | {"_id": "x"})
    assert view["media"]["original_url"] == "https://litter.catbox.moe/mpecwc.jpg"
    assert view["media"]["url"] is None
    assert view["media"]["filename"] == "story_pikado.jpg"
    assert "litter.catbox" not in view["text"]
    assert "Miro" in view["text"]


def test_ingest_copies_remote_media_and_a_download_failure_is_kept(client, monkeypatch):
    headers = {"X-API-Key": "ingest-test-key"}

    def explode(url, media_id=None):
        raise RuntimeError("litterbox down")

    monkeypatch.setattr("app.services.media.download_bytes", explode)
    monkeypatch.setenv("STORAGE_BACKEND", "b2")
    monkeypatch.setenv("B2_KEY_ID", "key")
    monkeypatch.setenv("B2_APPLICATION_KEY", "secret")
    monkeypatch.setenv("B2_BUCKET_NAME", "clara-media")
    monkeypatch.setenv("B2_S3_ENDPOINT", "https://s3.ca-east-006.backblazeb2.com")
    reset_settings_cache()
    reset_storage_warning()
    failed = client.post(
        "/ingest",
        json={
            "ts": "2026-11-11T08:40:00Z",
            "direction": "out",
            "number": "38763413130",
            "text": "story_pikado.jpg https://litter.catbox.moe/nsfmof.jpg",
            "http": 200,
            "resp": '{"messages":[{"id":"img-fail"}]}',
        },
        headers=headers,
    )
    assert failed.status_code == 200
    assert failed.json()["inserted"] == 1
    assert failed.json()["errors"] == 0
    missing = get_db().messages.find_one({"provider_id": "img-fail"})
    assert missing["media"]["stored"] is False
    assert missing["media"]["source_url"] == "https://litter.catbox.moe/nsfmof.jpg"

    class FakeS3:
        def __init__(self):
            self.puts = []

        def put_object(self, **kwargs):
            self.puts.append(kwargs)

        def generate_presigned_url(self, operation, Params, ExpiresIn):
            return f"https://signed.example/{Params['Key']}"

    fake = FakeS3()
    monkeypatch.setattr("app.storage.b2.boto3.client", lambda *args, **kwargs: fake)
    monkeypatch.setattr(
        "app.services.media.download_bytes",
        lambda url, media_id=None: (b"jpeg-bytes", "image/jpeg", "story_pikado.jpg"),
    )
    saved = client.post(
        "/ingest",
        json={
            "ts": "2026-11-11T08:56:00Z",
            "direction": "out",
            "number": "38763413130",
            "text": "story_pikado.jpg https://litter.catbox.moe/mpecwc.jpg\n\nMiro, šaljem vam",
            "http": 200,
            "resp": '{"messages":[{"id":"img-ok"}]}',
        },
        headers=headers,
    )
    assert saved.json()["errors"] == 0
    assert fake.puts
    assert fake.puts[0]["ContentType"] == "image/jpeg"
    doc = get_db().messages.find_one({"provider_id": "img-ok"})
    assert doc["media"]["stored"] is True
    assert doc["media"]["storage_key"].endswith("_story_pikado.jpg")
    view = serialize_message(doc)
    assert view["media"]["url"].startswith("https://signed.example/")
    assert "litter.catbox" not in view["text"]
    assert "Miro" in view["text"]
    reset_settings_cache()
    reset_storage_warning()
