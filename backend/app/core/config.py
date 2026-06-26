"""Application configuration.

All settings are loaded from environment variables (or a local ``.env`` file)
via Pydantic V2 ``BaseSettings``. This is the single source of truth for
runtime configuration and is imported everywhere as ``from app.core.config import settings``.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Application ----
    app_name: str = "OpsPilot"
    app_env: str = "production"
    app_debug: bool = False
    api_prefix: str = "/api"
    cors_origins: str = "*"

    # ---- PostgreSQL ----
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_user: str = "opspilot"
    postgres_password: str = "opspilot_pg_pass"
    postgres_db: str = "opspilot"

    # ---- Redis ----
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str = ""

    # ---- JWT ----
    jwt_secret_key: str = "CHANGE_ME_super_secret_jwt_key_please_rotate_me"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 720

    # ---- AES (AK/SK encryption at rest) ----
    aes_secret_key: str = "CHANGE_ME_32_bytes_aes_secret_key_0001"

    # ---- Default admin ----
    admin_username: str = "admin"
    admin_password: str = "Admin@123456"

    # ---- Scheduler ----
    sync_interval_hours: int = 6
    scheduler_enabled: bool = True

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def redis_url(self) -> str:
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def cors_origin_list(self) -> List[str]:
        raw = (self.cors_origins or "").strip()
        if not raw or raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
