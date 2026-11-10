from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import read_user
from app.services.normalize import parse_ts
from app.services.repository import (
    delete_test_number,
    get_contact,
    list_contacts,
    list_conversations,
    list_messages,
    list_templates,
    stats,
    update_contact,
)
from pydantic import BaseModel, Field

router = APIRouter(prefix="/system", tags=["dashboard"], dependencies=[Depends(read_user)])


class ContactUpdate(BaseModel):
    display_name: str | None = None
    notes: str | None = None
    tags: list[str] | None = None


@router.get("/conversations")
def conversations(
    q: str = "",
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=200),
):
    return list_conversations(q=q, page=page, limit=limit)


@router.get("/conversations/{number}/messages")
def messages(
    number: str,
    limit: int = Query(50, ge=1, le=200),
    before: str | None = None,
):
    before_dt = parse_ts(before) if before else None
    if before and before_dt is None:
        raise HTTPException(status_code=400, detail="before must be an ISO timestamp")
    return list_messages(number, limit=limit, before=before_dt)


@router.get("/contacts")
def contacts(
    q: str = "",
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
):
    return list_contacts(q=q, page=page, limit=limit)


@router.get("/contacts/{number}")
def contact(number: str):
    found = get_contact(number)
    if not found:
        raise HTTPException(status_code=404, detail="Contact not found")
    return found


@router.patch("/contacts/{number}")
def patch_contact(number: str, body: ContactUpdate):
    changes = body.model_dump(exclude_unset=True)
    found = update_contact(number, **changes)
    if not found:
        raise HTTPException(status_code=404, detail="Contact not found")
    return found


@router.get("/templates")
def templates():
    return {"templates": list_templates()}


@router.delete("/test-data")
def delete_test_data(number: str = Query(...), user: dict = Depends(read_user)):
    if user.get("role") not in {"admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Admin only")
    if not number.strip():
        raise HTTPException(status_code=400, detail="number is required")
    result = delete_test_number(number)
    if not result["allowed"]:
        raise HTTPException(status_code=403, detail="Number is not on the test-data allowlist")
    return {
        "ok": True,
        "number": result["number"],
        "messages": result["messages"],
        "status_events": result["status_events"],
        "contacts": result["contacts"],
    }


@router.get("/stats")
def dashboard_stats(period: str = Query("all")):
    if period not in {"all", "day", "week", "month", "year"}:
        raise HTTPException(status_code=400, detail="period must be all, day, week, month, or year")
    return stats(period)


# Sending WhatsApp messages is intentionally absent. This route exists so a
# future flag cannot silently start delivering traffic: it always refuses.
class SendBody(BaseModel):
    message: str = Field(default="")


@router.post("/conversations/{number}/send")
def send_disabled(number: str, body: SendBody):
    raise HTTPException(status_code=403, detail="Sending WhatsApp messages from the dashboard is disabled")
