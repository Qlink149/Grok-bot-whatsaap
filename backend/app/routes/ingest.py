import json

from fastapi import APIRouter, HTTPException, Request

from app.auth import require_ingest_key
from app.services.importer import import_records

router = APIRouter(prefix="/ingest", tags=["ingest"])


def _records_from_body(content_type: str, raw: bytes):
    if "text/plain" in content_type or "ndjson" in content_type or "jsonl" in content_type:
        records = []
        for line in raw.decode("utf-8").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            records.append(json.loads(stripped))
        return records
    body = json.loads(raw.decode("utf-8") or "null")
    if isinstance(body, list):
        return body
    if isinstance(body, dict) and isinstance(body.get("records"), list):
        return body["records"]
    if isinstance(body, dict) and isinstance(body.get("messages"), list):
        return body["messages"]
    if isinstance(body, dict):
        return [body]
    raise ValueError("Body must be a log object, a list, or JSONL text")


@router.post("")
@router.post("/messages")
async def ingest(request: Request):
    require_ingest_key(request)
    raw = await request.body()
    content_type = request.headers.get("content-type", "")
    try:
        records = _records_from_body(content_type, raw)
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Could not read ingest body: {exc}") from exc
    return import_records(records, source="ingest")
