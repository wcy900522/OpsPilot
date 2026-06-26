"""Provider factory / registry.

The single place a cloud is wired into the platform. To add AWS/Azure/Huawei in
future, implement :class:`CloudProvider` and register the class here — nothing
else in the codebase needs to change.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Type

from app.core.crypto import decrypt
from app.models.cloud_account import CloudAccount
from app.models.enums import CloudType
from app.services.providers.aliyun import AliyunProvider
from app.services.providers.base import CloudProvider
from app.services.providers.tencent import TencentProvider

_REGISTRY: Dict[str, Type[CloudProvider]] = {
    CloudType.ALIYUN.value: AliyunProvider,
    CloudType.TENCENT.value: TencentProvider,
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
) -> CloudProvider:
    """Build a provider from raw (already decrypted) credentials."""
    return get_provider_class(cloud_type)(access_key, secret_key, regions=regions)


def provider_from_account(
    account: CloudAccount, regions: Optional[List[str]] = None
) -> CloudProvider:
    """Build a provider for a stored account, decrypting its credentials."""
    return build_provider(
        account.cloud_type,
        decrypt(account.access_key) or "",
        decrypt(account.secret_key) or "",
        regions=regions,
    )
