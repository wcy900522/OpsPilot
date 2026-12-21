"""Seed bootstrap data and guard the API against an unmigrated schema.

The container entrypoint runs Alembic first. Local and test environments may
still invoke ``python -m app.database.init_db`` to create a scratch schema.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select, text

from app.core.config import settings
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import SessionLocal, engine

# Import side-effect: registers all models on Base.metadata
import app.models  # noqa: F401
from app.models.user import User
from app.models.enums import UserRole

logger = logging.getLogger("opspilot.init_db")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def assert_schema_current() -> None:
    """Fail API startup when the migration revision or required tables are absent."""
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[2] / "alembic"))
    expected = ScriptDirectory.from_config(config).get_current_head()
    with engine.connect() as connection:
        actual = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if actual != expected:
            raise RuntimeError(f"Database revision {actual!r} is not migration head {expected!r}")
        existing = set(inspect(connection).get_table_names())
        missing = set(Base.metadata.tables) - existing
        if missing:
            raise RuntimeError(f"Database is missing migrated tables: {', '.join(sorted(missing))}")


def create_tables() -> None:
    logger.info("Ensuring database tables exist ...")
    Base.metadata.create_all(bind=engine)
    logger.info("Tables ready.")


def ensure_columns() -> None:
    """Idempotently add columns introduced after the initial ``create_all``.

    ``Base.metadata.create_all`` never ALTERs an existing table, so when the
    ``users`` table predates the ``full_name`` / ``email`` fields we patch it
    here. Safe to run repeatedly and on a fresh database (columns already exist).
    """
    inspector = inspect(engine)
    statements = []
    tables = set(inspector.get_table_names())
    if "users" in tables:
        existing = {col["name"] for col in inspector.get_columns("users")}
        if "full_name" not in existing:
            statements.append("ALTER TABLE users ADD COLUMN full_name VARCHAR(128)")
        if "email" not in existing:
            statements.append("ALTER TABLE users ADD COLUMN email VARCHAR(255)")
            statements.append(
                "CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)"
            )
    if "cloud_accounts" in tables:
        account_columns = {
            col["name"] for col in inspector.get_columns("cloud_accounts")
        }
        if "provider_config" not in account_columns:
            statements.append(
                "ALTER TABLE cloud_accounts ADD COLUMN provider_config JSONB"
            )
    if not statements:
        return
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
    logger.info("Patched users table columns: %s", statements)


def seed_admin() -> None:
    with SessionLocal() as db:
        existing = db.execute(
            select(User).where(User.username == settings.admin_username)
        ).scalar_one_or_none()
        if existing:
            logger.info("Admin user %r already present, skipping seed.", settings.admin_username)
            return
        admin = User(
            username=settings.admin_username,
            password_hash=hash_password(settings.admin_password),
            role=UserRole.ADMIN.value,
            is_active=True,
        )
        db.add(admin)
        db.commit()
        logger.info("Seeded default admin user %r.", settings.admin_username)


def seed_default_rbac() -> None:
    """Initialize default roles and permissions."""
    with SessionLocal() as db:
        try:
            from app.database.init_default_data import init_default_roles_and_permissions

            init_default_roles_and_permissions(db)
            logger.info("Initialized default roles and permissions.")
        except Exception as e:
            logger.warning("Failed to initialize default roles and permissions: %s", e)


def backfill_kubernetes_credential_metadata() -> None:
    """Populate non-secret fingerprints/expiry for clusters created before 0038."""
    with SessionLocal() as db:
        try:
            from app.core.crypto import decrypt
            from app.models.k8s import K8sCluster
            from app.services.k8s_service import K8sService

            clusters = db.scalars(
                select(K8sCluster).where(K8sCluster.credential_fingerprint.is_(None))
            ).all()
            for cluster in clusters:
                auth_type = cluster.auth_type or "token"
                fingerprint, expires_at = K8sService._credential_metadata(
                    auth_type,
                    token=decrypt(cluster.token) if auth_type == "token" else None,
                    client_cert=decrypt(cluster.client_cert) if auth_type == "client_certificate" else None,
                )
                cluster.credential_fingerprint = fingerprint
                cluster.credential_expires_at = expires_at
                cluster.credential_last_rotated_at = cluster.updated_at or datetime.now(timezone.utc)
            db.commit()
            if clusters:
                logger.info("Backfilled Kubernetes credential metadata for %d cluster(s).", len(clusters))
        except Exception as exc:  # noqa: BLE001 - startup remains available for operator repair
            db.rollback()
            logger.warning("Failed to backfill Kubernetes credential metadata: %s", exc)


def main(seed_only: bool = False) -> None:
    """Bootstrap the database.

    ``seed_only=True`` skips schema creation entirely — that is Alembic's job
    now (see ``entrypoint.sh`` and the P0-04 notes in
    ``docs/database/schema-baseline.md``). ``create_all`` is kept for the
    developer convenience case of standing up a scratch database without
    migrations, but it must never run against a managed environment: it cannot
    ALTER existing tables, which is exactly how production drifted from the
    models in the first place.
    """
    if not seed_only:
        if settings.app_env.lower() not in {"dev", "development", "local", "test", "testing", "ci"}:
            raise RuntimeError("Automatic schema DDL is disabled outside local/test environments")
        create_tables()
        ensure_columns()
    seed_admin()
    seed_default_rbac()
    backfill_kubernetes_credential_metadata()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--seed-only",
        action="store_true",
        help="only seed bootstrap data; leave schema management to Alembic",
    )
    main(seed_only=parser.parse_args().seed_only)
