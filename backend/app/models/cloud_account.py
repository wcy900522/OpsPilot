"""Cloud account (credentials) model.

``access_key`` / ``secret_key`` hold the AES-encrypted credentials:

* Aliyun  -> access_key = AccessKey ID,  secret_key = AccessKey Secret
* Tencent -> access_key = SecretId,      secret_key = SecretKey
* Other providers use the same encrypted AK/SK pair and optional provider_config.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, List

from sqlalchemy import String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin
from app.models.enums import AccountStatus

if TYPE_CHECKING:
    from app.models.cloud_resource import CloudResource
    from app.models.sync_task import SyncTask


class CloudAccount(Base, TimestampMixin):
    __tablename__ = "cloud_accounts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    # Versioned AES-GCM ciphertext (see app.core.cloud_credentials).
    access_key: Mapped[str] = mapped_column(Text, nullable=False)
    secret_key: Mapped[str] = mapped_column(Text, nullable=False)
    # Vendor-specific non-secret context (for example Huawei project ID).
    # Aliyun and Tencent accounts leave this empty and retain their old path.
    provider_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    status: Mapped[str] = mapped_column(
        String(32), default=AccountStatus.UNKNOWN.value, nullable=False
    )
    remark: Mapped[str | None] = mapped_column(String(512), nullable=True)

    resources: Mapped[List["CloudResource"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    sync_tasks: Mapped[List["SyncTask"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<CloudAccount id={self.id} name={self.name!r} type={self.cloud_type}>"
