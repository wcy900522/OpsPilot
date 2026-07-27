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
    api_docs_enabled: bool = False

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
    credential_master_key: str = ""

    # ---- Default admin ----
    admin_username: str = "admin"
    admin_password: str = "Admin@123456"

    # ---- Scheduler ----
    sync_interval_hours: int = 6
    kubernetes_api_timeout_seconds: int = Field(60, ge=5, le=300)
    kubernetes_event_collection_minutes: int = 5
    kubernetes_event_retention_days: int = 30
    helm_binary_path: str = "bin/helm"
    helm_operation_timeout_seconds: int = 600
    kubernetes_export_dir: str = "data/kubernetes-exports"
    kubernetes_export_retention_hours: int = Field(24, ge=1, le=720)
    kubernetes_export_max_items: int = Field(200000, ge=1000, le=1000000)
    kubernetes_export_max_bytes: int = Field(100 * 1024 * 1024, ge=1024 * 1024, le=1024 * 1024 * 1024)
    kubernetes_export_max_active_per_user: int = Field(3, ge=1, le=100)
    kubernetes_export_max_queued_global: int = Field(100, ge=1, le=10000)
    kubernetes_export_worker_batch_size: int = Field(2, ge=1, le=20)
    scheduler_enabled: bool = True
    platform_health_probe_interval_seconds: int = Field(60, ge=30, le=3600)
    platform_health_snapshot_ttl_seconds: int = Field(150, ge=60, le=7200)

    # ---- Audit ----
    operation_audit_enabled: bool = True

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

    def validate_runtime_security(self) -> None:
        """Reject unsafe production defaults before serving traffic."""
        if self.app_env.lower() not in {"prod", "production"}:
            return

        weak_values = {
            "POSTGRES_PASSWORD": {
                "opspilot_pg_pass",
                "",
            },
            "JWT_SECRET_KEY": {
                "CHANGE_ME_super_secret_jwt_key_please_rotate_me",
                "CHANGE_ME_jwt_key",
                "",
            },
            "AES_SECRET_KEY": {
                "CHANGE_ME_32_bytes_aes_secret_key_0001",
                "CHANGE_ME_aes_key",
                "",
            },
            "CREDENTIAL_MASTER_KEY": {
                "CHANGE_ME_32_bytes_credential_master_key_0001",
                "",
            },
            "ADMIN_PASSWORD": {
                "Admin@123456",
                "",
            },
        }
        current = {
            "POSTGRES_PASSWORD": self.postgres_password,
            "JWT_SECRET_KEY": self.jwt_secret_key,
            "AES_SECRET_KEY": self.aes_secret_key,
            "CREDENTIAL_MASTER_KEY": self.credential_master_key,
            "ADMIN_PASSWORD": self.admin_password,
        }
        unsafe = [
            name
            for name, value in current.items()
            if (
                value in weak_values[name]
                or value.upper().startswith("CHANGE_ME")
                or value.upper().startswith("CHANGEME")
            )
        ]
        if self.cors_origin_list == ["*"]:
            unsafe.append("CORS_ORIGINS")
        if unsafe:
            names = ", ".join(sorted(set(unsafe)))
            raise RuntimeError(f"Unsafe production configuration: {names}")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
