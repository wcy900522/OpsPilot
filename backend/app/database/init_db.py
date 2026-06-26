"""Database bootstrap: create tables (idempotent) and seed the admin user.

Run automatically by the container entrypoint and also safe to invoke manually::

    python -m app.database.init_db

For schema evolution use Alembic (``alembic upgrade head``); ``create_all`` here
guarantees a runnable system out-of-the-box even before any migration is added.
"""
from __future__ import annotations

import logging

from sqlalchemy import select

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


def main() -> None:
    create_tables()
    seed_admin()


if __name__ == "__main__":
    main()
