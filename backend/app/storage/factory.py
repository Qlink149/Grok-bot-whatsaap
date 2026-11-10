import logging

from app.config import get_settings
from app.storage.b2 import B2Storage
from app.storage.cloudinary_store import CloudinaryStorage

logger = logging.getLogger(__name__)
_warned = False


def reset_storage_warning() -> None:
    global _warned
    _warned = False


def get_storage():
    global _warned
    settings = get_settings()
    backend = (settings.storage_backend or "cloudinary").strip().lower()
    if backend in {"none", "off", "disabled", ""}:
        return None
    if backend == "cloudinary":
        if not (settings.cloudinary_cloud_name and settings.cloudinary_api_key and settings.cloudinary_api_secret):
            if not _warned:
                logger.warning("Cloudinary selected but credentials are empty; media stays on the source URL")
                _warned = True
            return None
        return CloudinaryStorage(
            settings.cloudinary_cloud_name,
            settings.cloudinary_api_key,
            settings.cloudinary_api_secret,
        )
    if backend in {"b2", "backblaze"}:
        if not (settings.b2_key_id and settings.b2_application_key and settings.b2_bucket and settings.b2_endpoint):
            if not _warned:
                logger.warning("B2 selected but credentials are empty; media stays on the source URL")
                _warned = True
            return None
        return B2Storage(
            settings.b2_key_id,
            settings.b2_application_key,
            settings.b2_bucket,
            settings.b2_endpoint,
            settings.b2_region,
            settings.b2_public_url_base,
        )
    raise ValueError(f"Unknown STORAGE_BACKEND '{settings.storage_backend}'")
