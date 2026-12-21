"""Application configuration.

All settings are loaded from environment variables (or a local ``.env`` file)
via Pydantic V2 ``BaseSettings``. This is the single source of truth for
runtime configuration and is imported everywhere as ``from app.core.config import settings``.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List, Literal
from urllib.parse import quote

from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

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
    app_name: str = "InfraControlHub"
    app_env: str = "production"
    app_debug: bool = False
    api_prefix: str = "/api"
    rdp_gateway_base_url: str = ""
    rdp_gateway_connections: dict[int, str] = {}
    cors_origins: str = "*"
    api_docs_enabled: bool = False
    # API processes only. Scheduled work runs in the dedicated scheduler
    # service so adding workers cannot duplicate scheduled jobs.
    # Terminal WebSocket sessions are owned by an in-process manager. Keep a
    # single worker until that state is moved to a shared store.
    web_concurrency: int = Field(1, ge=1, le=16)
    # Container deployments need all-interface binding for the internal nginx
    # proxy. Native deployments must override this to 127.0.0.1 so the API
    # cannot bypass their TLS/reverse-proxy security boundary.
    api_bind_host: str = "0.0.0.0"

    # ---- Knowledge Center (private storage, bounded content) ----
    knowledge_storage_dir: str = "data/knowledge-attachments"
    knowledge_max_index_terms: int = Field(30000, ge=1000, le=100000)
    knowledge_max_document_bytes: int = Field(524288, ge=1024, le=2097152)
    knowledge_max_attachment_bytes: int = Field(10485760, ge=1024, le=52428800)
    knowledge_max_attachments_per_document: int = Field(100, ge=1, le=1000)
    knowledge_allowed_extensions: str = "png,jpg,jpeg,webp,pdf,txt,md,csv,log,json,yaml,yml"
    knowledge_orphan_retention_days: int = Field(30, ge=1, le=3650)
    knowledge_backup_dir: str = "data/knowledge-backups"
    knowledge_backup_retention_days: int = Field(30, ge=1, le=3650)
    knowledge_pg_dump_bin: str = "pg_dump"
    knowledge_pg_restore_bin: str = "pg_restore"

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
    # Issuance is capped at 60 minutes even with a legacy environment override.
    jwt_access_token_expire_minutes: int = Field(60, ge=5, le=1440)

    # ---- Authentication hardening ----
    # Brute-force protection and token revocation are backed by Redis. When
    # Fail-open is a development-only opt-in; production always fails closed.
    login_max_failures: int = Field(5, ge=1, le=100)
    login_failure_window_seconds: int = Field(900, ge=30, le=86400)
    login_lockout_seconds: int = Field(30, ge=1, le=86400)
    auth_security_fail_open: bool = False
    # Header carrying the real client IP. The bundled nginx *overwrites*
    # ``X-Real-IP`` with ``$remote_addr``, so a client cannot spoof it. Set to an
    # empty string when the app is exposed directly (no reverse proxy), which
    # falls back to the socket peer address.
    client_ip_header: str = "x-real-ip"
    # Empty means no forwarded headers are trusted. Use exact proxy IPs/CIDRs.
    trusted_proxy_cidrs: str = ""
    admin_access_cidrs: str = ""
    admin_mfa_secrets_file: str = ""

    # ---- AES (AK/SK encryption at rest) ----
    aes_secret_key: str = "CHANGE_ME_32_bytes_aes_secret_key_0001"
    credential_master_key: str = ""
    cloud_account_key_file: str = ""
    cloud_account_bound_writes: bool = False

    # ---- Default admin ----
    admin_username: str = "admin"
    admin_password: str = "Admin@123456"

    # ---- Scheduler ----
    sync_interval_hours: int = 6
    kubernetes_api_timeout_seconds: int = Field(60, ge=5, le=300)
    # Comma-separated exact DNS names and/or CIDRs permitted for Kubernetes
    # control-plane endpoints in externally served environments.
    kubernetes_api_allowed_targets: str = ""
    kubernetes_event_collection_minutes: int = 5
    kubernetes_event_retention_days: int = 30
    helm_binary_path: str = "bin/helm"
    helm_operation_timeout_seconds: int = 600
    # Exact HTTPS/OCI origins approved for Helm chart downloads. Empty denies
    # all remote chart sources; the Kubernetes API endpoint has its own policy.
    helm_allowed_repository_origins: str = ""
    kubernetes_export_dir: str = "data/kubernetes-exports"
    kubernetes_export_retention_hours: int = Field(24, ge=1, le=720)
    kubernetes_export_max_items: int = Field(200000, ge=1000, le=1000000)
    kubernetes_export_max_bytes: int = Field(100 * 1024 * 1024, ge=1024 * 1024, le=1024 * 1024 * 1024)
    kubernetes_export_max_active_per_user: int = Field(3, ge=1, le=100)
    kubernetes_export_max_queued_global: int = Field(100, ge=1, le=10000)
    kubernetes_export_worker_batch_size: int = Field(2, ge=1, le=20)
    # SFTP endpoints previously read both uploads and downloads into memory
    # without a limit.  A permitted but very large remote file could therefore
    # exhaust an API worker.  Keep the transfer ceiling explicit and deployable.
    sftp_max_transfer_bytes: int = Field(100 * 1024 * 1024, ge=1024 * 1024, le=1024 * 1024 * 1024)
    scheduler_enabled: bool = True
    # Explicit public DNS option for certificate probes behind fake-IP resolvers.
    ssl_certificate_dns_resolver: Literal["system", "cloudflare"] = "system"
    # The daily FinOps job must never attribute system work to an arbitrary
    # administrator. Configure a dedicated active administrator/service account
    # explicitly; when absent the job fails closed and is not enqueued.
    finops_scheduler_actor_id: int | None = Field(None, ge=1)
    platform_health_probe_interval_seconds: int = Field(60, ge=30, le=3600)
    platform_health_snapshot_ttl_seconds: int = Field(150, ge=60, le=7200)
    dashboard_cache_ttl_seconds: int = Field(30, ge=0, le=300)

    # ---- FinOps ownership matching ----
    finops_mapping_priority: Literal["name", "tag"] = "name"

    # ---- Audit ----
    operation_audit_enabled: bool = True
    operation_audit_spool_dir: str = "data/audit-spool"
    operation_audit_shutdown_seconds: float = Field(10, gt=0, le=60)

    @field_validator("finops_scheduler_actor_id", mode="before")
    @classmethod
    def empty_scheduler_actor_is_unconfigured(cls, value):
        """Allow an intentionally blank deployment variable to mean disabled."""
        return None if isinstance(value, str) and not value.strip() else value

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        return URL.create(
            "postgresql+psycopg2",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def redis_url(self) -> str:
        auth = f":{quote(self.redis_password, safe='')}@" if self.redis_password else ""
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
        if self.admin_access_cidrs or self.admin_mfa_secrets_file:
            from app.core.admin_access import validate_configuration

            validate_configuration(self.admin_access_cidrs, self.admin_mfa_secrets_file)

        if self.cloud_account_key_file or self.cloud_account_bound_writes:
            from app.core.cloud_credentials import load_cloud_credential_key

            load_cloud_credential_key(self.cloud_account_key_file)

        if self.app_env.lower() in _SECURITY_EXEMPT_ENVS:
            return

        # (field_name, env_var_name, current_value, min_length)
        checks = (
            ("postgres_password", "POSTGRES_PASSWORD", self.postgres_password, 12),
            ("jwt_secret_key", "JWT_SECRET_KEY", self.jwt_secret_key, 24),
            ("aes_secret_key", "AES_SECRET_KEY", self.aes_secret_key, 24),
            ("credential_master_key", "CREDENTIAL_MASTER_KEY", self.credential_master_key, 24),
            ("admin_password", "ADMIN_PASSWORD", self.admin_password, 12),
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
        if not self.kubernetes_api_allowed_targets.strip():
            unsafe.append("KUBERNETES_API_ALLOWED_TARGETS")

        from app.core.password_policy import validate_password_strength

        try:
            validate_password_strength(self.admin_password)
        except ValueError:
            unsafe.append("ADMIN_PASSWORD")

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
