import json
import os
import subprocess
import sys
from pathlib import Path

from app.db import get_db
from app.services.importer import import_records, load_jsonl
from app.services.normalize import normalize_log_record

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "log_schema_samples.jsonl"
BACKEND = Path(__file__).resolve().parents[1]


def test_sample_file_imports_once_and_is_idempotent(db):
    records, parse_errors = load_jsonl(SAMPLE)
    assert parse_errors == []
    assert len(records) == 14

    first = import_records(records, source="import")
    assert first["errors"] == 0
    assert first["inserted"] == 14
    assert first["unchanged"] == 0

    second = import_records(records, source="import")
    assert second["inserted"] == 0
    assert second["updated"] == 0
    assert second["unchanged"] == 14
    assert get_db().messages.count_documents({}) == 14
    assert get_db().contacts.count_documents({}) == 1


def test_sample_shapes_round_trip(db):
    records, _ = load_jsonl(SAMPLE)
    import_records(records)
    database = get_db()
    voice = database.messages.find_one({"type": "audio"})
    assert voice["transcript"].startswith("Can you please make a deck")
    assert voice["direction"] == "in"
    assert voice["media"]["original_path"].endswith(".ogg")
    assert voice["media"]["url"] is None

    template = database.messages.find_one({"template": "linkedin_reply_alert"})
    assert template["template_params"][0] == "Shubh"
    assert "Suraj Chopra" in template["text"]
    assert template["delivery_status"] == "sent"
    assert template["provider_id"] == "c591778f-720b-4174-8e8a-47745823f1a4"

    image = database.messages.find_one({"media.filename": "spacecal-qr.png"})
    assert image["type"] == "image"
    assert image["text"].startswith("Here's your SpaceCal QR code")

    video = database.messages.find_one({"type": "video"})
    assert video["media"]["filename"] == "spacecal-promo-hindi.mp4"
    assert video["http_status"] == 200

    notes = list(database.messages.find({"direction": {"$in": ["note", "held"]}}))
    assert {item["direction"] for item in notes} == {"note", "held"}

    contact = database.contacts.find_one({})
    assert contact["number"] == "91XXXXXXXXXX"
    assert contact["profile_name"] == "Example Name"
    assert contact["inbound_count"] >= 1
    assert contact["outbound_count"] >= 1


def test_dedupes_on_wamid_and_provider_id(db):
    first = normalize_log_record(
        {
            "ts": "2026-10-20T10:41:20Z",
            "dir": "in",
            "from": "91XXXXXXXXXX",
            "id": "wamid.SAME",
            "text": "Hi",
        }
    )
    second = normalize_log_record(
        {
            "ts": "2026-10-20T10:41:20Z",
            "direction": "in",
            "number": "91XXXXXXXXXX",
            "id": "wamid.SAME",
            "text": "Hi",
            "name": "Example Name",
        }
    )
    assert first.dedupe_key == second.dedupe_key == "in:wamid.SAME"

    outbound = normalize_log_record(
        {
            "ts": "2026-10-20T10:41:37Z",
            "dir": "out",
            "to": "919800000000",
            "text": "Hey",
            "http": "200",
            "resp": '{"messages":[{"id":"abc-123"}],"messaging_product":"whatsapp"',
        }
    )
    assert outbound.provider_id == "abc-123"
    assert outbound.dedupe_key == "out:abc-123"
    assert outbound.delivery_status == "sent"

    failed = normalize_log_record(
        {
            "ts": "2026-10-20T10:42:00Z",
            "direction": "out",
            "number": "919800000000",
            "text": "nope",
            "http": 400,
            "resp": '{"error":"bad"}',
        }
    )
    assert failed.delivery_status == "failed"


def test_bracket_captions_and_filenames():
    described = normalize_log_record(
        {
            "ts": "2026-10-27T20:49:39+05:30",
            "direction": "in",
            "number": "919800000000",
            "type": "image",
            "text": "[image: LinkedIn post by Prashant] rest",
        }
    )
    assert described.type == "image"
    assert described.text == "LinkedIn post by Prashant"
    assert described.media_filename is None

    named = normalize_log_record(
        {
            "ts": "2026-10-31T11:50:28+05:30",
            "direction": "in",
            "number": "919800000000",
            "type": "document",
            "text": "[document Clara AI LinkedIn Proposal for Dhaval Shah.pdf] (saved locally)",
        }
    )
    assert named.media_filename == "Clara AI LinkedIn Proposal for Dhaval Shah.pdf"
    assert named.text == "(saved locally)"


def test_import_script_cli(db):
    env = dict(os.environ)
    env["MONGO_URI"] = "mongomock://cli"
    env["MONGO_DB_NAME"] = "clara_whatsapp"
    dry = subprocess.run(
        [sys.executable, "scripts/import_jsonl.py", "samples/log_schema_samples.jsonl", "--dry-run"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert dry.returncode == 0, dry.stderr
    assert json.loads(dry.stdout)["parsed"] == 14

    import importlib.util

    spec = importlib.util.spec_from_file_location("import_jsonl", BACKEND / "scripts" / "import_jsonl.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    previous = sys.argv
    try:
        sys.argv = ["import_jsonl.py", str(SAMPLE)]
        assert module.main() == 0
        assert module.main() == 0
    finally:
        sys.argv = previous
    assert get_db().messages.count_documents({}) == 14


def test_dashboard_reads_imported_thread(client):
    records, _ = load_jsonl(SAMPLE)
    import_records(records)
    login = client.post("/system/auth/login", json={"username": "admin", "password": "secret"})
    assert login.status_code == 200
    assert login.json()["role"] == "superadmin"

    denied = client.post("/system/auth/login", json={"username": "admin", "password": "nope"})
    assert denied.status_code == 401

    listing = client.get("/system/conversations")
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 1
    convo = body["results"][0]
    assert convo["number"] == "91XXXXXXXXXX"
    assert convo["name"] == "Example Name"
    assert convo["message_count"] == 14

    thread = client.get(f"/system/conversations/{convo['number']}/messages", params={"limit": 50})
    assert thread.status_code == 200
    messages = thread.json()["messages"]
    assert len(messages) == 14
    assert any(item["transcript"] for item in messages)
    assert any(item["template"] == "linkedin_reply_alert" for item in messages)
    assert any(item["type"] == "document" for item in messages)
    assert any(item["direction"] == "held" for item in messages)

    stats = client.get("/system/stats")
    assert stats.status_code == 200
    assert stats.json()["messages"] == 14
    assert stats.json()["templates_used"] == 1

    templates = client.get("/system/templates")
    assert templates.json()["templates"][0]["name"] == "linkedin_reply_alert"

    renamed = client.patch(
        f"/system/contacts/{convo['number']}",
        json={"display_name": "Riddhi Shah", "notes": "Founder calls"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Riddhi Shah"
    assert renamed.json()["notes"] == "Founder calls"

    blocked = client.post(f"/system/conversations/{convo['number']}/send", json={"message": "hi"})
    assert blocked.status_code == 403


def test_ingest_requires_api_key_and_is_idempotent(client):
    missing = client.post("/ingest", json={"direction": "in", "number": "919800000000", "text": "hi", "ts": "2026-11-01T00:00:00Z"})
    assert missing.status_code == 401
    record = {"direction": "out", "number": "919800000000", "text": "sent from agent", "ts": "2026-11-01T00:00:00Z", "http": 200, "resp": '{"messages":[{"id":"agent-1"}]}'}
    headers = {"X-API-Key": "ingest-test-key"}
    first = client.post("/ingest/messages", json={"records": [record]}, headers=headers)
    assert first.status_code == 200
    assert first.json()["inserted"] == 1
    second = client.post("/ingest", json=record, headers=headers)
    assert second.json()["inserted"] == 0
    assert second.json()["unchanged"] == 1

    lines = "\n".join(json.dumps(record) for _ in range(1))
    listed = client.post("/ingest", content=lines, headers={**headers, "Content-Type": "application/x-ndjson"})
    assert listed.status_code == 200
    assert listed.json()["unchanged"] == 1
