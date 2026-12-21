"""Provider-scoped cloud region catalogue discovery and persistence."""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudRegion
from app.services.providers import get_provider_class, provider_from_account
from app.services.providers.inventory_api import safe_error

logger = logging.getLogger("opspilot.regions")


def record_provider_regions(
    db: Session,
    provider_type: str,
    regions: Iterable[str],
    *,
    disable_missing: bool = False,
    authoritative: bool = True,
    region_names: dict[str, str] | None = None,
) -> list[str]:
    """Upsert one provider's catalogue without sharing it with other clouds.

    ``authoritative`` reflects whether ``regions`` is the vendor's full,
    account-independent catalogue. When it is not (account-scoped discovery
    such as Tencent/Huawei/UCloud), a single account's view must never disable
    a shared-catalogue region that still holds active inventory from another
    account — otherwise a transient/partial discovery flip-flops those regions'
    assets into ``missing``. Authoritative catalogues (e.g. Aliyun) keep the
    original behaviour so genuinely retired regions are still disabled.
    """
    try:
        retired_regions = get_provider_class(provider_type).retired_regions
    except ValueError:
        retired_regions = frozenset()
    codes = list(dict.fromkeys(
        code for region in regions if (code := str(region).strip()) and code not in retired_regions
    ))
    if not codes:
        raise ValueError(f"{provider_type} 区域接口返回空列表")

    rows = db.execute(
        select(CloudRegion).where(CloudRegion.provider_type == provider_type)
    ).scalars().all()
    existing = {row.region_id: row for row in rows}
    active = set(codes)
    names = region_names or {}

    for code in retired_regions.intersection(existing):
        existing[code].enabled = False
        existing[code].is_deleted = True

    for code in codes:
        row = existing.get(code)
        if row is None:
            db.add(CloudRegion(
                provider_type=provider_type,
                region_id=code,
                region_name=names.get(code) or code,
                enabled=True,
                is_deleted=False,
            ))
            continue
        row.enabled = True
        row.is_deleted = False
        if names.get(code):
            row.region_name = names[code]

    if disable_missing:
        protected: set[str] = set()
        if not authoritative:
            # A non-authoritative discovery must not disable regions that still
            # carry active inventory for this provider (from any account).
            protected = set(db.execute(
                select(CloudResource.region)
                .where(
                    CloudResource.cloud_type == provider_type,
                    CloudResource.inventory_state == "active",
                    CloudResource.region.isnot(None),
                )
                .distinct()
            ).scalars())
        for code, row in existing.items():
            if code not in active and code not in protected:
                row.enabled = False

    db.flush()
    return codes


def refresh_account_regions(db: Session, account: CloudAccount) -> list[str]:
    """Discover and record the complete live catalogue for one account."""
    provider = provider_from_account(account)
    regions = provider.regions
    record_provider_regions(
        db,
        account.cloud_type,
        regions,
        disable_missing=True,
        authoritative=provider.region_discovery_is_authoritative,
        region_names=provider.region_names,
    )
    db.commit()
    logger.info(
        "region catalogue refreshed provider=%s account=%s count=%d",
        account.cloud_type,
        account.name,
        len(regions),
    )
    return regions


def refresh_all_regions(db: Session) -> dict[str, dict]:
    """Refresh every configured provider and reconcile each catalogue alone."""
    accounts = db.execute(select(CloudAccount).order_by(CloudAccount.id)).scalars().all()
    by_provider: dict[str, list[CloudAccount]] = defaultdict(list)
    for account in accounts:
        by_provider[account.cloud_type].append(account)

    result: dict[str, dict] = {}
    for provider_type, provider_accounts in by_provider.items():
        discovered: list[str] = []
        names: dict[str, str] = {}
        errors: list[str] = []
        for account in provider_accounts:
            provider = None
            try:
                provider = provider_from_account(account)
                discovered.extend(provider.regions)
                names.update(provider.region_names)
            except Exception as exc:  # noqa: BLE001
                message = safe_error(provider, exc)
                errors.append(f"{account.name}: {message}")
                logger.warning(
                    "region refresh failed provider=%s account=%s: %s",
                    provider_type,
                    account.name,
                    message,
                )
        if discovered:
            try:
                authoritative = get_provider_class(
                    provider_type
                ).region_discovery_is_authoritative
            except ValueError:
                authoritative = True
            codes = record_provider_regions(
                db,
                provider_type,
                discovered,
                disable_missing=not errors,
                authoritative=authoritative,
                region_names=names,
            )
            db.commit()
            result[provider_type] = {"regions": codes, "errors": errors}
        else:
            db.rollback()
            result[provider_type] = {"regions": [], "errors": errors}
    return result
