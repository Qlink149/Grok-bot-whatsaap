import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import ensure_indexes, get_db
from app.routes import auth, dashboard, ingest, webhook

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        ensure_indexes()
    except Exception:
        logger.warning("Mongo indexes were not created at startup; they will be retried on the next write")
    yield


app = FastAPI(
    title="Clara AI WhatsApp",
    description="Inbound WhatsApp log, Gupshup webhook, and dashboard API. This service does not send WhatsApp messages.",
    version="1.0.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(webhook.router)
app.include_router(ingest.router)
app.include_router(dashboard.router)


@app.get("/health")
def health():
    db_status = "ok"
    try:
        get_db().messages.find_one()
    except Exception as exc:
        db_status = f"error: {exc.__class__.__name__}"
    return {"status": "ok", "db": db_status, "service": "clara-whatsapp"}


@app.get("/system/ping")
def public_ping():
    return {"ok": True, "service": "clara-whatsapp"}
