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

# Environments that are exempt from the runtime security gate. Everything NOT
# listed here (prod/production/staging and any unrecognised value) is treated as
# an externally served environment and must pass ``validate_runtime_security``.
_SECURITY_EXEMPT_ENVS = frozenset(
    {"dev", "development", "local", "test", "testing", "ci"}
)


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
        """Reject unsafe configuration before serving traffic.

        The gate applies to every externally served environment — i.e. anything
        that is not an explicit dev/local/test environment (see
        ``_SECURITY_EXEMPT_ENVS``). Rather than blacklisting known historical
        defaults (which silently stops protecting after a rename), each secret
        must positively satisfy all of:

        * be non-empty,
        * differ from its shipped default value (i.e. be explicitly set),
        * not be a ``CHANGE_ME`` / ``CHANGEME`` placeholder, and
        * be at least ``min_length`` characters long.

        ``CORS_ORIGINS=*`` is additionally rejected in protected environments.
        """
        if self.app_env.lower() in _SECURITY_EXEMPT_ENVS:
            return

        # (field_name, env_var_name, current_value, min_length)
        checks = (
            ("postgres_password", "POSTGRES_PASSWORD", self.postgres_password, 12),
            ("jwt_secret_key", "JWT_SECRET_KEY", self.jwt_secret_key, 24),
            ("aes_secret_key", "AES_SECRET_KEY", self.aes_secret_key, 24),
            ("credential_master_key", "CREDENTIAL_MASTER_KEY", self.credential_master_key, 24),
            ("admin_password", "ADMIN_PASSWORD", self.admin_password, 10),
        )

        unsafe: list[str] = []
        for field_name, env_name, value, min_length in checks:
            shipped_default = type(self).model_fields[field_name].default
            value = value or ""
            upper = value.upper()
            if (
                not value                       # unset / empty
                or value == shipped_default     # left at the shipped default
                or upper.startswith("CHANGE_ME")
                or upper.startswith("CHANGEME")
                or len(value) < min_length      # trivially short secret
            ):
                unsafe.append(env_name)

        if self.cors_origin_list == ["*"]:
            unsafe.append("CORS_ORIGINS")

        if unsafe:
            names = ", ".join(sorted(set(unsafe)))
            raise RuntimeError(
                "Unsafe configuration for a non-development environment "
                f"(APP_ENV={self.app_env}): {names}. Provide explicit, strong "
                "values (secrets should be long random strings) and restrict "
                "CORS_ORIGINS to specific origins instead of '*'."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
