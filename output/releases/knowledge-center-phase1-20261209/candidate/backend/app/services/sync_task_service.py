"""Sync task (log) query service."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.cloud_account import CloudAccount
from app.models.sync_task import SyncTask
from app.schemas.common import Page
from app.schemas.sync_task import SyncTaskOut


def list_sync_tasks(
    db: Session,
    *,
    account_id: Optional[int] = None,
    status: str | None = None,
    observed_at: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> Page[SyncTaskOut]:
    filters = []
    if account_id:
        filters.append(SyncTask.account_id == account_id)
    if status:
        filters.append(SyncTask.status == status)
    if observed_at is not None:
        end = observed_at.astimezone(timezone.utc)
        filters.append(SyncTask.start_time.between(end - timedelta(hours=24), end))

    total = db.execute(
        select(func.count()).select_from(SyncTask).where(*filters)
    ).scalar_one()

    stmt = (
        select(SyncTask, CloudAccount.name, CloudAccount.cloud_type)
        .join(CloudAccount, CloudAccount.id == SyncTask.account_id)
        .where(*filters)
        .order_by(SyncTask.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    rows = db.execute(stmt).all()
    items = []
    for task, account_name, cloud_type in rows:
        item = SyncTaskOut.model_validate(task)
        item.account_name = account_name
        item.cloud_type = cloud_type
        items.append(item)

    return Page.create(items, total=total, page=page, page_size=page_size)
