from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_REPO_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db_name: str = "clara_whatsapp"

    admin_username: str = "admin"
    admin_password: str = "change-me"
    jwt_secret: str = "dev-only-change-me"
    jwt_exp_hours: int = 12
    cookie_name: str = "clara_session"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    ingest_api_key: str = ""
    # Turn off in tests. Live ingest and thread reads translate through MyMemory.
    translate_enabled: bool = True
    # Comma-separated numbers DELETE /system/test-data is allowed to erase.
    test_numbers: str = "910000000001"

    webhook_verify_token: str = ""
    webhook_shared_secret: str = ""
    meta_app_secret: str = ""

    whatsapp_token: str = ""
    whatsapp_graph_version: str = "v21.0"
    gupshup_api_key: str = ""

    # b2 (default) | cloudinary | none. Empty credentials skip upload.
    storage_backend: str = "b2"
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    b2_key_id: str = ""
    b2_application_key: str = ""
    b2_bucket_name: str = ""
    b2_s3_endpoint: str = ""
    b2_public_url_base: str = ""
    b2_presign_expires_seconds: int = 24 * 60 * 60

    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_DIR / ".env"), str(_REPO_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def cookie_samesite_value(self) -> str:
        value = (self.cookie_samesite or "lax").lower()
        if value not in {"lax", "strict", "none"}:
            return "lax"
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
