"""Application settings (12-factor). Values come from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    ENVIRONMENT: Literal["local", "ci", "staging", "pilot"] = "local"
    PROJECT_NAME: str = "RenewTrack"
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    LOG_LEVEL: str = "INFO"

    # --- Database ---
    DATABASE_URL: str = "postgresql+psycopg://renewtrack_app:renewtrack@localhost:5432/renewtrack"
    DATABASE_SYSTEM_URL: str = (
        "postgresql+psycopg://renewtrack_system:renewtrack@localhost:5432/renewtrack"
    )
    DB_POOL_SIZE: int = 10

    # --- Redis / Celery ---
    REDIS_URL: str = "redis://localhost:6379/0"
    REMINDER_PLAN_INTERVAL_SECONDS: int = 900  # 15 minutes (US-21)

    # --- Auth ---
    JWT_SECRET: SecretStr = SecretStr("change-me-in-env")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_TTL_MINUTES: int = 15
    REFRESH_TOKEN_TTL_DAYS: int = 14
    PASSWORD_RESET_TTL_MINUTES: int = 30
    INVITE_TTL_DAYS: int = 7
    EMAIL_VERIFY_TTL_HOURS: int = 48
    LOGIN_MAX_FAILURES: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15

    # --- Storage ---
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_PATH: str = "./.storage"
    S3_ENDPOINT_URL: str | None = None
    # Address browsers use for presigned links, when it differs from the API's own.
    S3_PUBLIC_ENDPOINT_URL: str | None = None
    S3_REGION: str = "us-east-1"
    S3_BUCKET: str = "renewtrack-documents"
    S3_ACCESS_KEY: SecretStr | None = None
    S3_SECRET_KEY: SecretStr | None = None
    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024
    PRESIGNED_GET_TTL_SECONDS: int = 60

    # --- Email ---
    EMAIL_BACKEND: Literal["console", "smtp"] = "console"
    EMAIL_FROM: str = "RenewTrack <no-reply@renewtrack.local>"
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str | None = None
    SMTP_PASSWORD: SecretStr | None = None
    SMTP_TLS: bool = False

    # --- Observability ---
    SENTRY_DSN: str | None = None

    # --- Feature flags (stretch scope, PRD §6.2) ---
    FEATURE_WEEKLY_SUMMARY: bool = False
    FEATURE_CONSULTANT_PORTAL: bool = False

    @property
    def is_production_like(self) -> bool:
        return self.ENVIRONMENT in {"staging", "pilot"}


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production_like and settings.JWT_SECRET.get_secret_value() == "change-me-in-env":
        raise RuntimeError("JWT_SECRET must be set in staging/pilot")
    return settings
