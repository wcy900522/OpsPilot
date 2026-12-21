"""Helpers for providers that expose only part of the unified catalogue."""
from __future__ import annotations

from typing import List

from app.services.providers.base import NormalizedResource


class PartialCloudProvider:
    """Make unsupported product families explicit and safe for stale pruning."""

    def _unsupported(self, product: str) -> List[NormalizedResource]:
        raise NotImplementedError(f"{self.cloud_type.label} 暂未接入 {product} 资源接口")

    def get_ecs(self):
        return self._unsupported("云服务器")

    def get_rds(self):
        return self._unsupported("关系型数据库")

    def get_redis(self):
        return self._unsupported("Redis")

    def get_lb(self):
        return self._unsupported("负载均衡")

    def get_eip(self):
        return self._unsupported("弹性公网 IP")

    def get_oss(self):
        return self._unsupported("对象存储")

    def get_vpc(self):
        return self._unsupported("VPC")

    def get_security_group(self):
        return self._unsupported("安全组")

    def get_k8s(self):
        return self._unsupported("容器集群")

