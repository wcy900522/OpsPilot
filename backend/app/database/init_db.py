"""Database bootstrap: create tables (idempotent) and seed the admin user.

Run automatically by the container entrypoint and also safe to invoke manually::

    python -m app.database.init_db

For schema evolution use Alembic (``alembic upgrade head``); ``create_all`` here
guarantees a runnable system out-of-the-box even before any migration is added.
"""
from __future__ import annotations

import logging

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
    if "users" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("users")}
    statements = []
    if "full_name" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN full_name VARCHAR(128)")
    if "email" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN email VARCHAR(255)")
        statements.append(
            "CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)"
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


def main() -> None:
    create_tables()
    ensure_columns()
    seed_admin()
    seed_default_rbac()


if __name__ == "__main__":
    main()
