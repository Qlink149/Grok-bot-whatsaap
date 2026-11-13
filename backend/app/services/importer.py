"""Load Clara JSONL log lines. Idempotent on message id, provider id, or fingerprint."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from app.services.media import archive_remote_media
from app.services.normalize import normalize_log_record
from app.services.repository import upsert_message
from app.services.translate import remember_message

logger = logging.getLogger(__name__)


def load_jsonl(path: str | Path) -> tuple[list[dict], list[dict]]:
    records: list[dict] = []
    errors: list[dict] = []
    file_path = Path(path)
    with file_path.open(encoding="utf-8") as handle:
        for index, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                errors.append({"line": index, "error": str(exc)})
                continue
            if not isinstance(parsed, dict):
                errors.append({"line": index, "error": "line is not a JSON object"})
                continue
            records.append(parsed)
    return records, errors


def import_records(records: list, source: str = "import") -> dict:
    inserted = updated = unchanged = errors = 0
    error_rows: list[dict] = []
    for index, record in enumerate(records):
        try:
            message = normalize_log_record(record, source=source)
            if message is None:
                errors += 1
                error_rows.append({"index": index, "error": "could not read direction and number"})
                continue
            message = archive_remote_media(message)
            action = upsert_message(message)
            try:
                remember_message(message)
            except Exception:
                logger.exception("Translation skipped during ingest")
        except Exception as exc:  # noqa: BLE001 — one bad line should not abort a log import
            errors += 1
            error_rows.append({"index": index, "error": str(exc)})
            continue
        if action == "inserted":
            inserted += 1
        elif action == "updated":
            updated += 1
        else:
            unchanged += 1
    return {
        "ok": errors == 0,
        "inserted": inserted,
        "updated": updated,
        "unchanged": unchanged,
        "errors": errors,
        "error_rows": error_rows[:20],
        "total": len(records),
    }
