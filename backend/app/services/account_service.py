"""Cloud account service: CRUD, credential encryption, connection testing."""
from __future__ import annotations

import time
from typing import Dict, List

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.crypto import encrypt, mask_secret
from app.core.exceptions import NotFoundError
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import AccountStatus
from app.schemas.cloud_account import (
    CloudAccountCreate,
    CloudAccountOut,
    CloudAccountUpdate,
    TestConnectionResult,
)
from app.services.providers import provider_from_account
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
    return normalized or None


def _resource_counts(db: Session) -> Dict[int, int]:
    rows = db.execute(
        select(CloudResource.account_id, func.count(CloudResource.id)).group_by(
            CloudResource.account_id
        )
    ).all()
    return {account_id: count for account_id, count in rows}


def _to_out(account: CloudAccount, resource_count: int = 0) -> CloudAccountOut:
    return CloudAccountOut(
        id=account.id,
        name=account.name,
        cloud_type=account.cloud_type,
        status=account.status,
        remark=account.remark,
        access_key_masked=mask_secret(account.access_key),
        resource_count=resource_count,
        provider_config=account.provider_config,
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def get_account_or_404(db: Session, account_id: int) -> CloudAccount:
    account = db.get(CloudAccount, account_id)
    if account is None:
        raise NotFoundError("云账号不存在")
    return account


def list_accounts(db: Session) -> List[CloudAccountOut]:
    counts = _resource_counts(db)
    accounts = (
        db.execute(select(CloudAccount).order_by(CloudAccount.id.desc()))
        .scalars()
        .all()
    )
    return [_to_out(a, counts.get(a.id, 0)) for a in accounts]


def get_account(db: Session, account_id: int) -> CloudAccountOut:
    account = get_account_or_404(db, account_id)
    counts = _resource_counts(db)
    return _to_out(account, counts.get(account.id, 0))


def create_account(db: Session, payload: CloudAccountCreate) -> CloudAccountOut:
    account = CloudAccount(
        name=payload.name,
        cloud_type=payload.cloud_type.value,
        access_key=encrypt(payload.access_key),
        secret_key=encrypt(payload.secret_key),
        remark=payload.remark,
        status=AccountStatus.UNKNOWN.value,
        provider_config=_provider_config(
            payload.cloud_type.value, payload.provider_config
        ),
    )
    db.add(account)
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
        account.remark = payload.remark
    # Credentials are only rotated when a non-blank value is supplied.
    if payload.access_key:
        account.access_key = encrypt(payload.access_key)
        account.status = AccountStatus.UNKNOWN.value
    if payload.secret_key:
        account.secret_key = encrypt(payload.secret_key)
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
    provider = provider_from_account(account)
    start = time.monotonic()
    try:
        regions = provider.regions
        record_provider_regions(db, account.cloud_type, regions)
        result = provider.test_connection()
        if result.success:
            result.message = f"{result.message}，已发现 {len(regions)} 个资源区"
    except Exception as exc:  # noqa: BLE001
        result = TestConnectionResult(success=False, message=str(exc))
    latency = result.latency_ms or int((time.monotonic() - start) * 1000)

    account.status = (
        AccountStatus.ACTIVE.value if result.success else AccountStatus.INVALID.value
    )
    db.commit()

    return TestConnectionResult(
        success=result.success, message=result.message, latency_ms=latency
    )
