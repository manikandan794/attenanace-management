"""
Central application configuration.

Everything here is environment-driven (see .env.example). Nothing
security-sensitive has a hardcoded production default - SECRET_KEY and
JWT_SECRET_KEY *must* be supplied in production (enforced below).
"""
import os
from functools import lru_cache
from typing import List
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    APP_NAME: str = "Hostel Management System"
    ENVIRONMENT: str = "development"  # development | production | test
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    # --- Database ---
    # SQLite for local dev/tests, PostgreSQL for production. Both are
    # supported by the same SQLAlchemy models via the DATABASE_URL below.
    DATABASE_URL: str = "sqlite:///./storage/hostel.db"

    # --- Security ---
    SECRET_KEY: str = "dev-only-insecure-secret-change-me"
    JWT_SECRET_KEY: str = "dev-only-insecure-jwt-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30  # 30 minutes (short-lived access token)
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days (longer-lived refresh token)

    # --- CORS & Public Frontend Domain ---
    CORS_ORIGINS: str = "https://localhost:5174,https://127.0.0.1:5174,https://hostel.local:5174,https://192.168.10.9:5174,http://localhost:5174,http://127.0.0.1:5174,http://hostel.local:5174,http://192.168.10.9:5174"
    CORS_ORIGIN_REGEX: str = ""
    PUBLIC_FRONTEND_URL: str = ""

    # --- Timezone ---
    TIMEZONE: str = "Asia/Kolkata"

    # --- Storage ---
    UPLOAD_DIR: str = "./storage/uploads"
    FACE_DATA_DIR: str = "./storage/face_data"
    REPORT_DIR: str = "./storage/reports"
    BACKUP_DIR: str = "./storage/backups"

    # --- Attendance window (defaults; overridable per-hostel in SystemSettings) ---
    ATTENDANCE_WINDOW_START: str = "19:00"
    ATTENDANCE_WINDOW_END: str = "21:00"

    # --- Face recognition ---
    FACE_MATCH_THRESHOLD: float = 0.55
    FACE_AMBIGUITY_MARGIN: float = 0.05
    FACE_MIN_SAMPLES: int = 3
    FACE_CONSISTENCY_FRAMES: int = 3

    # --- Hostel Face Attendance Kiosk (isolated performance & quality tuning) ---
    HOSTEL_KIOSK_DET_SIZE: int = 384
    HOSTEL_KIOSK_CONSISTENCY_FRAMES: int = 2
    HOSTEL_KIOSK_MIN_FACE_PX: int = 80
    HOSTEL_KIOSK_MIN_DET_SCORE: float = 0.62
    HOSTEL_KIOSK_BLUR_THRESHOLD: float = 14.0
    HOSTEL_KIOSK_LIVENESS_ENABLED: bool = True
    HOSTEL_KIOSK_HOLD_DUPLICATE_SECONDS: int = 12
    HOSTEL_KIOSK_PRELOAD_MODELS: bool = True

    # --- SMS / notification provider (abstraction only; section 36) ---
    SMS_PROVIDER: str = ""  # empty => disabled, app still runs
    SMS_API_KEY: str = ""
    SMS_SENDER: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]
        pub = self.public_frontend_base_url
        if pub:
            parsed = urlparse(pub)
            if parsed.scheme and parsed.netloc:
                pub_origin = f"{parsed.scheme}://{parsed.netloc}"
                if pub_origin not in origins:
                    origins.append(pub_origin)
        return origins

    @property
    def public_frontend_base_url(self) -> str:
        return (self.PUBLIC_FRONTEND_URL or "").strip().rstrip("/")

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"


@lru_cache
def get_settings() -> "Settings":
    settings = Settings()

    if settings.is_production:
        insecure_defaults = {
            "SECRET_KEY": "dev-only-insecure-secret-change-me",
            "JWT_SECRET_KEY": "dev-only-insecure-jwt-secret-change-me",
        }
        for field, bad_value in insecure_defaults.items():
            if getattr(settings, field) == bad_value:
                raise RuntimeError(
                    f"{field} must be set via environment variable in production. "
                    "Refusing to start with the insecure development default."
                )

    for directory in (
        settings.UPLOAD_DIR,
        settings.FACE_DATA_DIR,
        settings.REPORT_DIR,
        settings.BACKUP_DIR,
        os.path.dirname(settings.DATABASE_URL.replace("sqlite:///", "")) or ".",
    ):
        os.makedirs(directory, exist_ok=True)

    return settings
