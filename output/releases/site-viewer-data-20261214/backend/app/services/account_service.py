"""Cloud account service: CRUD, credential encryption, connection testing."""
from __future__ import annotations

import time
from typing import Dict, List

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.cloud_credentials import masked_cloud_access_key, seal_cloud_credential
from app.core.exceptions import NotFoundError
from app.core.secret_redaction import redact_secret_fields, redact_secret_text
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
from app.models.sync_task import SyncTask
from app.models.enums import AccountStatus
from app.schemas.cloud_account import (
    CloudAccountCreate,
    CloudAccountOut,
    CloudAccountUpdate,
    TestConnectionResult,
)
from app.services.providers import provider_from_account
from app.services.providers.inventory_api import safe_error, safe_message
from app.services.region_directory_service import record_provider_regions


def _provider_config(cloud_type: str, value: dict | None) -> dict | None:
    if not isinstance(value, dict):
        return value
    normalized = dict(value)
    normalized.pop("regions", None)
    normalized.pop("region_id", None)
    # Huawei project IDs are region-scoped and are resolved from IAM per
    # region. Persisting one on the account reintroduces single-region binding.
    if cloud_type == "huawei":
        normalized.pop("project_id", None)
    return redact_secret_fields(normalized) or None


def _resource_counts(db: Session) -> Dict[int, int]:
    rows = db.execute(
        select(CloudResource.account_id, func.count(CloudResource.id)).where(
            CloudResource.inventory_state == "active", resource_display_condition()
        ).group_by(
            CloudResource.account_id
        )
    ).all()
    return {account_id: count for account_id, count in rows}


def _to_out(account: CloudAccount, resource_count: int = 0, latest_sync: SyncTask | None = None) -> CloudAccountOut:
    return CloudAccountOut(
        id=account.id,
        name=account.name,
        cloud_type=account.cloud_type,
        status=account.status,
        remark=redact_secret_text(account.remark) if account.remark else account.remark,
        access_key_masked=masked_cloud_access_key(account.access_key, account.id, account.cloud_type),
        resource_count=resource_count,
        last_sync_status=latest_sync.status if latest_sync else None,
        last_sync_time=latest_sync.start_time if latest_sync else None,
        last_sync_resource_count=(latest_sync.resource_count
            if latest_sync and latest_sync.status in ('success', 'partial') else None),
        provider_config=redact_secret_fields(account.provider_config),
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def get_account_or_404(db: Session, account_id: int) -> CloudAccount:
    account = db.get(CloudAccount, account_id)
    if account is None:
        raise NotFoundError("云账号不存在")
    return account


def list_account_summaries(db: Session) -> List[CloudAccountOut]:
    counts = _resource_counts(db)
    accounts = db.execute(select(
        CloudAccount.id, CloudAccount.name, CloudAccount.cloud_type, CloudAccount.status,
        CloudAccount.created_at, CloudAccount.updated_at,
    ).order_by(CloudAccount.id.desc())).mappings().all()
    latest_ids = select(func.max(SyncTask.id)).group_by(SyncTask.account_id)
    latest = {
        row['account_id']: row
        for row in db.execute(select(
            SyncTask.account_id, SyncTask.status, SyncTask.start_time, SyncTask.resource_count,
        ).where(SyncTask.id.in_(latest_ids))).mappings()
    }
    return [
        CloudAccountOut(
            **account,
            resource_count=counts.get(account['id'], 0),
            last_sync_status=latest[account['id']]['status'] if account['id'] in latest else None,
            last_sync_time=latest[account['id']]['start_time'] if account['id'] in latest else None,
            last_sync_resource_count=(
                latest[account['id']]['resource_count']
                if account['id'] in latest and latest[account['id']]['status'] in ('success', 'partial')
                else None
            ),
        )
        for account in accounts
    ]


def list_accounts(db: Session) -> List[CloudAccountOut]:
    counts = _resource_counts(db)
    accounts = (
        db.execute(select(CloudAccount).order_by(CloudAccount.id.desc()))
        .scalars()
        .all()
    )
    latest_ids = select(func.max(SyncTask.id)).group_by(SyncTask.account_id)
    latest = {task.account_id: task for task in db.scalars(
        select(SyncTask).where(SyncTask.id.in_(latest_ids))
    )}
    return [_to_out(a, counts.get(a.id, 0), latest.get(a.id)) for a in accounts]


def get_account(db: Session, account_id: int) -> CloudAccountOut:
    account = get_account_or_404(db, account_id)
    counts = _resource_counts(db)
    latest = db.scalar(
        select(SyncTask).where(SyncTask.account_id == account.id)
        .order_by(SyncTask.id.desc()).limit(1)
    )
    return _to_out(account, counts.get(account.id, 0), latest)


def create_account(db: Session, payload: CloudAccountCreate) -> CloudAccountOut:
    account = CloudAccount(
        name=payload.name,
        cloud_type=payload.cloud_type.value,
        access_key="",
        secret_key="",
        remark=redact_secret_text(payload.remark) if payload.remark else payload.remark,
        status=AccountStatus.UNKNOWN.value,
        provider_config=_provider_config(
            payload.cloud_type.value, payload.provider_config
        ),
    )
    db.add(account)
    # Allocate the row identity inside this transaction before binding the
    # ciphertext. Only sealed values reach the committed row.
    db.flush()
    account.access_key = seal_cloud_credential(payload.access_key.get_secret_value(), account.id, account.cloud_type, "access_key")
    account.secret_key = seal_cloud_credential(payload.secret_key.get_secret_value(), account.id, account.cloud_type, "secret_key")
    db.commit()
    db.refresh(account)
    return _to_out(account, 0)


def update_account(
    db: Session, account_id: int, payload: CloudAccountUpdate
) -> CloudAccountOut:
    account = get_account_or_404(db, account_id)
    if payload.name is not None:
        account.name = payload.name
    if payload.remark is not None:
        account.remark = redact_secret_text(payload.remark)
    # Credentials are only rotated when a non-blank value is supplied.
    if payload.access_key and payload.access_key.get_secret_value():
        account.access_key = seal_cloud_credential(payload.access_key.get_secret_value(), account.id, account.cloud_type, "access_key")
        account.status = AccountStatus.UNKNOWN.value
    if payload.secret_key and payload.secret_key.get_secret_value():
        account.secret_key = seal_cloud_credential(payload.secret_key.get_secret_value(), account.id, account.cloud_type, "secret_key")
        account.status = AccountStatus.UNKNOWN.value
    if payload.provider_config is not None:
        account.provider_config = _provider_config(
            account.cloud_type, payload.provider_config
        )
        account.status = AccountStatus.UNKNOWN.value
    db.commit()
    db.refresh(account)
    counts = _resource_counts(db)
    return _to_out(account, counts.get(account.id, 0))


def delete_account(db: Session, account_id: int) -> None:
    account = get_account_or_404(db, account_id)
    db.delete(account)
    db.commit()


def test_connection(db: Session, account_id: int) -> TestConnectionResult:
    account = get_account_or_404(db, account_id)
    start = time.monotonic()
    provider = None
    try:
        provider = provider_from_account(account)
        regions = provider.regions
        record_provider_regions(db, account.cloud_type, regions)
        result = provider.test_connection()
        if result.success:
            result.message = f"{result.message}，已发现 {len(regions)} 个资源区"
    except Exception as exc:  # noqa: BLE001
        result = TestConnectionResult(success=False, message=safe_error(provider, exc) or "云厂商连接检查失败")
    latency = result.latency_ms or int((time.monotonic() - start) * 1000)

    account.status = (
        AccountStatus.ACTIVE.value if result.success else AccountStatus.INVALID.value
    )
    db.commit()

    return TestConnectionResult(
        success=result.success, message=safe_message(provider, result.message), latency_ms=latency
    )
