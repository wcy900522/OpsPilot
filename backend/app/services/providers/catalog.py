"""Shared defaults for providers whose catalogue is incrementally enabled."""
from __future__ import annotations

from app.services.providers.base import NormalizedResource


class CatalogProvider:
    """Explicit capability gaps for incrementally enabled providers.

    Returning an empty list for an API we never called makes a sync look
    complete even though the account may contain assets. Missing collectors
    therefore fail visibly and are recorded as partial-sync diagnostics.
    """

    def _not_implemented(self, resource_name: str) -> list[NormalizedResource]:
        raise NotImplementedError(f"{self.cloud_type.label} 尚未接入 {resource_name} 资源接口")

    def get_rds(self) -> list[NormalizedResource]: return self._not_implemented("关系型数据库")
    def get_redis(self) -> list[NormalizedResource]: return self._not_implemented("Redis")
    def get_lb(self) -> list[NormalizedResource]: return self._not_implemented("负载均衡")
    def get_eip(self) -> list[NormalizedResource]: return self._not_implemented("弹性公网 IP")
    def get_oss(self) -> list[NormalizedResource]: return self._not_implemented("对象存储")
    def get_vpc(self) -> list[NormalizedResource]: return self._not_implemented("VPC")
    def get_security_group(self) -> list[NormalizedResource]: return self._not_implemented("安全组")
    def get_k8s(self) -> list[NormalizedResource]: return self._not_implemented("容器集群")
    def get_disk(self) -> list[NormalizedResource]: return self._not_implemented("云盘")
    def get_snapshot(self) -> list[NormalizedResource]: return self._not_implemented("快照")
    def get_image(self) -> list[NormalizedResource]: return self._not_implemented("镜像")
    def get_dns(self) -> list[NormalizedResource]: return self._not_implemented("DNS")
    def get_subnet(self) -> list[NormalizedResource]: return self._not_implemented("子网")
