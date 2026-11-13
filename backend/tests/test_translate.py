from app.config import reset_settings_cache
from app.db import get_db
from app.services.translate import (
    cache_key,
    lookup_translation,
    source_lang,
    translate_text,
)


def _enable(monkeypatch):
    monkeypatch.setenv("TRANSLATE_ENABLED", "true")
    reset_settings_cache()


def test_mymemory_chunks_and_maps_bosnian_to_serbian(monkeypatch):
    calls = []

    def fetch(chunk, src):
        calls.append((chunk, src))
        return f"[{src}:{len(chunk)}]"

    monkeypatch.setattr("app.services.translate._fetch_mymemory", fetch)
    text = "š" * 500
    assert source_lang("bs") == "sr"
    assert source_lang("hr") == "sr"
    assert source_lang("de") == "de"
    translated = translate_text(text, source_lang("bs"), fetch=fetch)
    assert [len(chunk) for chunk, _src in calls] == [480, 20]
    assert all(src == "sr" for _chunk, src in calls)
    assert translated == "[sr:480] [sr:20]"


def test_translation_cache_is_sha1_and_failures_are_not_stored(db, monkeypatch):
    _enable(monkeypatch)
    calls = {"n": 0}

    def fetch(chunk, src):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("MyMemory down")
        return "Hello there"

    monkeypatch.setattr("app.services.translate.detect_language", lambda text: "bs")
    monkeypatch.setattr("app.services.translate._fetch_mymemory", fetch)
    text = "Miro, šaljem vam još jednom probnu objavu"
    assert lookup_translation(text, fetch=fetch) is None
    assert get_db().translations.count_documents({}) == 0
    found = lookup_translation(text, fetch=fetch)
    assert found == {"lang": "bs", "en": "Hello there"}
    assert get_db().translations.find_one({"key": cache_key(text)})["en"] == "Hello there"
    again = lookup_translation(text, fetch=fetch)
    assert again["en"] == "Hello there"
    assert calls["n"] == 2


def test_ingest_translates_without_failing_the_row(client, monkeypatch):
    _enable(monkeypatch)
    monkeypatch.setattr("app.services.translate.detect_language", lambda text: "bs")

    def fetch(chunk, src):
        assert src == "sr"
        if "pad" in chunk:
            raise RuntimeError("down")
        return "Miro, I am sending you one more test post"

    monkeypatch.setattr("app.services.translate._fetch_mymemory", fetch)
    headers = {"X-API-Key": "ingest-test-key"}
    failed = client.post(
        "/ingest",
        json={
            "ts": "2026-11-11T08:00:00Z",
            "direction": "out",
            "number": "38763413130",
            "text": "pad " + ("š" * 20),
            "http": 200,
            "resp": '{"messages":[{"id":"tr-fail"}]}',
        },
        headers=headers,
    )
    assert failed.status_code == 200
    assert failed.json()["inserted"] == 1
    assert failed.json()["errors"] == 0

    ok = client.post(
        "/ingest",
        json={
            "ts": "2026-11-11T08:56:00Z",
            "direction": "out",
            "number": "38763413130",
            "text": "Miro, šaljem vam još jednom probnu objavu",
            "http": 200,
            "resp": '{"messages":[{"id":"tr-ok"}]}',
            "transcript": "Glasovna poruka o pikadu",
        },
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json()["errors"] == 0
    login = client.post("/system/auth/login", json={"username": "admin", "password": "secret"})
    assert login.status_code == 200
    thread = client.get("/system/conversations/38763413130/messages")
    messages = thread.json()["messages"]
    translated = next(item for item in messages if item["text"].startswith("Miro"))
    assert translated["translation"]["lang"] == "bs"
    assert translated["translation"]["en"] == "Miro, I am sending you one more test post"
    assert translated["transcript_translation"]["en"] == "Miro, I am sending you one more test post"
    reset_settings_cache()
