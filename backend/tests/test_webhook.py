from app.routes.webhook import verify_meta_signature
from app.services.normalize import parse_webhook


GUPSHUP_TEXT = {
    "app": "ClaraAI",
    "timestamp": 1760952080000,
    "version": 2,
    "type": "message",
    "payload": {
        "id": "wamid.INBOUNDTEXT",
        "source": "919876543210",
        "type": "text",
        "payload": {"text": "Hi what's up"},
        "sender": {"phone": "919876543210", "name": "Riddhi"},
    },
}

GUPSHUP_IMAGE = {
    "app": "ClaraAI",
    "timestamp": 1760952100000,
    "version": 2,
    "type": "message",
    "payload": {
        "id": "wamid.INBOUNDIMAGE",
        "source": "919876543210",
        "type": "image",
        "payload": {
            "url": "https://filemanager.gupshup.io/wa/example.jpg",
            "contentType": "image/jpeg",
            "caption": "the deck",
        },
        "sender": {"phone": "919876543210", "name": "Riddhi"},
    },
}

GUPSHUP_AUDIO = {
    "app": "ClaraAI",
    "timestamp": 1760952200000,
    "version": 2,
    "type": "message",
    "payload": {
        "id": "wamid.INBOUNDAUDIO",
        "source": "919876543210",
        "type": "audio",
        "payload": {
            "url": "https://filemanager.gupshup.io/wa/note.ogg",
            "contentType": "audio/ogg",
        },
        "sender": {"phone": "919876543210", "name": "Riddhi"},
    },
}

GUPSHUP_DOC = {
    "app": "ClaraAI",
    "timestamp": 1760952300000,
    "version": 2,
    "type": "message",
    "payload": {
        "id": "wamid.INBOUNDDOC",
        "source": "919876543210",
        "type": "file",
        "payload": {
            "url": "https://filemanager.gupshup.io/wa/proposal.pdf",
            "contentType": "application/pdf",
            "name": "proposal.pdf",
            "caption": "proposal",
        },
        "sender": {"phone": "919876543210", "name": "Riddhi"},
    },
}

GUPSHUP_DELIVERED = {
    "app": "ClaraAI",
    "timestamp": 1760952400000,
    "version": 2,
    "type": "message-event",
    "payload": {
        "id": "46079f63-dc10-4335-b004-36c03e4991e7",
        "gsId": "gs-1",
        "type": "delivered",
        "destination": "919876543210",
        "payload": {"ts": 1760952400},
    },
}

GUPSHUP_FAILED = {
    "app": "ClaraAI",
    "timestamp": 1760952500000,
    "version": 2,
    "type": "message-event",
    "payload": {
        "id": "failed-msg-1",
        "type": "failed",
        "destination": "919876543210",
        "payload": {"code": 470, "reason": "Re-engagement message"},
    },
}

META_BATCH = {
    "object": "whatsapp_business_account",
    "entry": [
        {
            "changes": [
                {
                    "value": {
                        "messaging_product": "whatsapp",
                        "contacts": [{"profile": {"name": "Riddhi"}, "wa_id": "919876543210"}],
                        "messages": [
                            {
                                "from": "919876543210",
                                "id": "wamid.META1",
                                "timestamp": "1760952600",
                                "type": "text",
                                "text": {"body": "hello from meta"},
                            },
                            {
                                "from": "919876543210",
                                "id": "wamid.METAIMG",
                                "timestamp": "1760952610",
                                "type": "image",
                                "image": {"id": "media-123", "mime_type": "image/jpeg", "caption": "photo"},
                            },
                        ],
                        "statuses": [
                            {
                                "id": "wamid.OUT1",
                                "status": "read",
                                "timestamp": "1760952620",
                                "recipient_id": "919876543210",
                            }
                        ],
                    }
                }
            ]
        }
    ],
}


def test_gupshup_text_image_audio_document():
    text, _ = parse_webhook(GUPSHUP_TEXT)
    assert text[0].direction == "in"
    assert text[0].number == "919876543210"
    assert text[0].name == "Riddhi"
    assert text[0].text == "Hi what's up"
    assert text[0].external_id == "wamid.INBOUNDTEXT"
    assert text[0].dedupe_key == "in:wamid.INBOUNDTEXT"

    image, _ = parse_webhook(GUPSHUP_IMAGE)
    assert image[0].type == "image"
    assert image[0].media_url.endswith("example.jpg")
    assert image[0].text == "the deck"
    assert image[0].media_content_type == "image/jpeg"

    audio, _ = parse_webhook(GUPSHUP_AUDIO)
    assert audio[0].type == "audio"
    assert audio[0].media_url.endswith("note.ogg")

    document, _ = parse_webhook(GUPSHUP_DOC)
    assert document[0].type == "document"
    assert document[0].media_filename == "proposal.pdf"
    assert document[0].text == "proposal"


def test_gupshup_status_events():
    _, delivered = parse_webhook(GUPSHUP_DELIVERED)
    assert delivered[0].status == "delivered"
    assert "46079f63-dc10-4335-b004-36c03e4991e7" in delivered[0].message_ids
    assert "gs-1" in delivered[0].message_ids
    assert delivered[0].number == "919876543210"

    _, failed = parse_webhook(GUPSHUP_FAILED)
    assert failed[0].status == "failed"
    assert failed[0].error["code"] == 470
    assert failed[0].error["reason"] == "Re-engagement message"


def test_meta_messages_and_status():
    messages, statuses = parse_webhook(META_BATCH)
    assert [item.text for item in messages] == ["hello from meta", "photo"]
    assert messages[0].name == "Riddhi"
    assert messages[1].type == "image"
    assert messages[1].media_id == "media-123"
    assert messages[1].media_content_type == "image/jpeg"
    assert statuses[0].status == "read"
    assert statuses[0].message_ids == ["wamid.OUT1"]


def test_ignores_user_event_and_parses_a_list():
    assert parse_webhook({"type": "user-event", "payload": {"phone": "919876543210"}}) == ([], [])
    messages, statuses = parse_webhook([GUPSHUP_TEXT, GUPSHUP_DELIVERED])
    assert len(messages) == 1
    assert len(statuses) == 1


def test_meta_signature():
    body = b'{"ok":true}'
    secret = "app-secret"
    import hashlib
    import hmac

    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_meta_signature(body, f"sha256={digest}", secret)
    assert not verify_meta_signature(body, "sha256=deadbeef", secret)
    assert verify_meta_signature(body, None, "")


def test_webhook_route_stores_message_and_upgrades_status(client):
    from app.db import get_db
    from app.services.importer import import_records

    imported = import_records(
        [
            {
                "ts": "2026-10-20T10:41:37Z",
                "direction": "out",
                "number": "919876543210",
                "text": "Hey",
                "http": 200,
                "resp": '{"messages":[{"id":"46079f63-dc10-4335-b004-36c03e4991e7"}]}',
            }
        ],
        source="import",
    )
    assert imported["inserted"] == 1

    response = client.post("/webhook/gupshup", json=GUPSHUP_TEXT)
    assert response.status_code == 200
    assert response.json()["messages"] == 1

    delivered = client.post("/webhook/gupshup", json=GUPSHUP_DELIVERED)
    assert delivered.status_code == 200
    assert delivered.json()["statuses"] == 1

    sent_again = client.post(
        "/webhook/gupshup",
        json={
            "type": "message-event",
            "timestamp": 1760952000000,
            "payload": {
                "id": "46079f63-dc10-4335-b004-36c03e4991e7",
                "type": "sent",
                "destination": "919876543210",
                "payload": {"ts": 1760952000},
            },
        },
    )
    assert sent_again.status_code == 200

    failed = client.post(
        "/webhook/gupshup",
        json={
            "type": "message-event",
            "timestamp": 1760952700000,
            "payload": {
                "id": "46079f63-dc10-4335-b004-36c03e4991e7",
                "type": "failed",
                "destination": "919876543210",
                "payload": {"code": 1, "reason": "late failure"},
            },
        },
    )
    assert failed.status_code == 200

    database = get_db()
    outbound = database.messages.find_one({"provider_id": "46079f63-dc10-4335-b004-36c03e4991e7"})
    assert outbound["delivery_status"] == "delivered"
    inbound = database.messages.find_one({"external_id": "wamid.INBOUNDTEXT"})
    assert inbound["text"] == "Hi what's up"
    assert database.messages.count_documents({}) == 2

    # A failed status that arrives before the outbound row is applied on ingest.
    client.post("/webhook/whatsapp", json=GUPSHUP_FAILED)
    import_records(
        [
            {
                "ts": "2026-10-21T10:00:00Z",
                "direction": "out",
                "number": "919876543210",
                "text": "template later",
                "http": 200,
                "resp": '{"messages":[{"id":"failed-msg-1"}]}',
            }
        ]
    )
    failed_row = database.messages.find_one({"provider_id": "failed-msg-1"})
    assert failed_row["delivery_status"] == "failed"
    assert failed_row["delivery_error"]["reason"] == "Re-engagement message"


def test_webhook_rejects_bad_signature(client, monkeypatch):
    monkeypatch.setenv("META_APP_SECRET", "app-secret")
    from app.config import reset_settings_cache

    reset_settings_cache()
    response = client.post("/webhook/gupshup", json=GUPSHUP_TEXT)
    assert response.status_code == 401
    reset_settings_cache()


def test_webhook_stores_downloaded_media(client, monkeypatch):
    from app.db import get_db

    monkeypatch.setenv("STORAGE_BACKEND", "cloudinary")
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "demo")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "key")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "secret")
    from app.config import reset_settings_cache
    from app.storage.factory import reset_storage_warning

    reset_settings_cache()
    reset_storage_warning()

    class FakeStorage:
        def upload(self, data, *, filename, content_type, folder):
            assert data == b"img-bytes"
            assert content_type == "image/jpeg"
            assert folder == "clara-whatsapp"
            return {"url": "https://cdn.example/clara.jpg", "public_id": "clara", "bytes": len(data)}

    monkeypatch.setattr("app.services.media.get_storage", lambda: FakeStorage())
    monkeypatch.setattr(
        "app.services.media.download_bytes",
        lambda url, media_id=None: (b"img-bytes", "image/jpeg", "example.jpg"),
    )

    response = client.post("/webhook/gupshup", json=GUPSHUP_IMAGE)
    assert response.status_code == 200
    stored = get_db().messages.find_one({"external_id": "wamid.INBOUNDIMAGE"})
    assert stored["media"]["url"] == "https://cdn.example/clara.jpg"
    assert stored["media"]["stored"] is True
    reset_settings_cache()
    reset_storage_warning()


def test_subscription_challenge(client):
    ok = client.get(
        "/webhook/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "verify-token", "hub.challenge": "12345"},
    )
    assert ok.status_code == 200
    assert ok.text == "12345"
    bad = client.get(
        "/webhook/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "12345"},
    )
    assert bad.status_code == 403
