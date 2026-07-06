"""Sync task (log) query service."""
from __future__ import annotations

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
    page: int = 1,
    page_size: int = 20,
) -> Page[SyncTaskOut]:
    base = select(SyncTask)
    if account_id:
        base = base.where(SyncTask.account_id == account_id)

    total = db.execute(
        select(func.count()).select_from(base.subquery())
    ).scalar_one()

    stmt = (
        select(SyncTask, CloudAccount.name, CloudAccount.cloud_type)
        .join(CloudAccount, CloudAccount.id == SyncTask.account_id)
        .order_by(SyncTask.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    if account_id:
        stmt = stmt.where(SyncTask.account_id == account_id)

    rows = db.execute(stmt).all()
    items = []
    for task, account_name, cloud_type in rows:
        item = SyncTaskOut.model_validate(task)
        item.account_name = account_name
        item.cloud_type = cloud_type
        items.append(item)

    return Page.create(items, total=total, page=page, page_size=page_size)
