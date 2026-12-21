"""Provider factory / registry.

The single place a cloud is wired into the platform. To add AWS/Azure/Huawei in
future, implement :class:`CloudProvider` and register the class here — nothing
else in the codebase needs to change.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Type

from sqlalchemy import select
from sqlalchemy.orm import object_session

from app.core.cloud_credentials import read_cloud_credential
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource_center import CloudProviderRegistry
from app.models.enums import CloudType
from app.services.providers.aliyun import AliyunProvider
from app.services.providers.base import CloudProvider
from app.services.providers.tencent import TencentProvider
from app.services.providers.ctyun import CtyunProvider
from app.services.providers.huawei import HuaweiProvider
from app.services.providers.volcengine import VolcengineProvider
from app.services.providers.baidu import BaiduProvider
from app.services.providers.jdcloud import JDCloudProvider
from app.services.providers.ucloud import UCloudProvider

_REGISTRY: Dict[str, Type[CloudProvider]] = {
    CloudType.ALIYUN.value: AliyunProvider,
    CloudType.TENCENT.value: TencentProvider,
    CloudType.VOLCENGINE.value: VolcengineProvider,
    CloudType.HUAWEI.value: HuaweiProvider,
    CloudType.CTYUN.value: CtyunProvider,
    CloudType.BAIDU.value: BaiduProvider,
    CloudType.JDCLOUD.value: JDCloudProvider,
    CloudType.UCLOUD.value: UCloudProvider,
}


def supported_clouds() -> List[str]:
    return list(_REGISTRY.keys())


def get_provider_class(cloud_type: str) -> Type[CloudProvider]:
    cls = _REGISTRY.get(cloud_type)
    if cls is None:
        raise ValueError(f"Unsupported cloud_type: {cloud_type!r}")
    return cls


def build_provider(
    cloud_type: str,
    access_key: str,
    secret_key: str,
    regions: Optional[List[str]] = None,
    provider_config: Optional[dict] = None,
) -> CloudProvider:
    """Build a provider from raw (already decrypted) credentials."""
    return get_provider_class(cloud_type)(
        access_key,
        secret_key,
        regions=regions,
        provider_config=provider_config,
    )


def provider_from_account(
    account: CloudAccount, regions: Optional[List[str]] = None
) -> CloudProvider:
    """Build a provider for a stored account, decrypting its credentials."""
    provider_config: dict = {}
    db = object_session(account)
    if db is not None:
        registry = db.scalar(
            select(CloudProviderRegistry)
            .where(
                CloudProviderRegistry.provider_type == account.cloud_type,
                CloudProviderRegistry.enabled.is_(True),
                CloudProviderRegistry.is_deleted.is_(False),
            )
            .order_by(CloudProviderRegistry.id)
        )
        if registry is not None and isinstance(registry.config, dict):
            provider_config.update(registry.config)
    provider_config.update(getattr(account, "provider_config", None) or {})
    return build_provider(
        account.cloud_type,
        read_cloud_credential(account.access_key, account.id, account.cloud_type, "access_key"),
        read_cloud_credential(account.secret_key, account.id, account.cloud_type, "secret_key"),
        # Account inventory is always discovered across the provider's live
        # region catalogue. ``regions`` is reserved for explicit lifecycle
        # operations against one already-known resource.
        regions=regions,
        provider_config=provider_config,
    )
