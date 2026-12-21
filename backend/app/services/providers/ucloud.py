"""UCloud provider backed by the official ucloud-sdk-python3 package."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import List

from app.models.enums import CloudType, ResourceType
from app.services.providers.base import (
    CloudProvider,
    ConnectionTestResult,
    CostItem,
    CostLineItem,
    CostLineItemsResult,
    CostResult,
    NormalizedResource,
)
from app.services.providers.catalog import CatalogProvider
from app.services.providers.status import normalize_status
from app.utils.parsing import join_ips, parse_datetime, to_tag_dict

try:
    from ucloud.services.uhost.client import UHostClient
    from ucloud.services.udisk.client import UDiskClient
    from ucloud.services.udb.client import UDBClient
    from ucloud.services.vpc.client import VPCClient
    from ucloud.services.umem.client import UMemClient
    from ucloud.services.ulb.client import ULBClient
    from ucloud.services.unet.client import UNetClient
    from ucloud.services.ufile.client import UFileClient
    from ucloud.services.uk8s.client import UK8SClient
    from ucloud.services.udns.client import UDNSClient
    from ucloud.services.uaccount.client import UAccountClient
    from ucloud.services.ubill.client import UBillClient
    _SDK_OK, _SDK_ERR = True, None
except Exception as exc:  # noqa: BLE001
    _SDK_OK, _SDK_ERR = False, f"{type(exc).__name__}: {exc}"


_SILENT_SDK_LOGGER = logging.getLogger("opspilot.providers.ucloud.sdk")
_SILENT_SDK_LOGGER.setLevel(logging.CRITICAL + 1)
_SILENT_SDK_LOGGER.propagate = False


class UCloudProvider(CatalogProvider, CloudProvider):
    cloud_type = CloudType.UCLOUD
    # UAccount GetRegion returns the data centres visible to this AK/SK, so it is
    # account-scoped rather than an authoritative provider-wide catalogue: one
    # account's view must not disable a shared region that still holds another
    # account's active assets.
    region_discovery_is_authoritative = False

    def _format_error(self, exc: Exception) -> str:
        code = getattr(exc, 'code', None)
        if code == 171:
            return ('UCloud 171: 官方接口签名校验失败；请核对 UAPI 的 Public Key / Private Key '
                    '配对、启用状态及账号站点。该错误发生在区域读取前，不能判断区域或资源为空')
        if code == 299:
            return 'UCloud 299: 当前凭据缺少 IAM 读取权限，请核对项目授权'
        return str(exc)

    def _account_config(self) -> dict:
        return {
            "public_key": self.access_key.strip(),
            "private_key": self.secret_key.strip(),
        }

    def discover_regions(self) -> List[str]:
        """Use UAccount GetRegion to obtain China-site data centres for the AK/SK."""
        if not _SDK_OK:
            raise RuntimeError(f"UCloud SDK 未安装: {_SDK_ERR}")
        data = self._client(UAccountClient, self._account_config()).get_region() or {}
        self._region_names = {str(row.get('Region')): str(row.get('RegionName') or row.get('Region'))
                              for row in data.get('Regions') or [] if row.get('Region')}
        return [
            str(row.get("Region") or "").strip()
            for row in (data.get("Regions") or [])
            if str(row.get("Region") or "").startswith("cn-")
            or str(row.get("Region") or "") == "hk"
        ]

    def _uhost(self, region: str):
        if not _SDK_OK:
            raise RuntimeError(f"UCloud SDK 未安装: {_SDK_ERR}")
        return self._client(UHostClient, self._client_config(region))

    @staticmethod
    def _client(client_class, config: dict):
        """Create UCloud SDK clients without request/response stdout logging."""
        return client_class(config, logger=_SILENT_SDK_LOGGER)

    def _project_id(self) -> str:
        configured = str(self.provider_config.get("project_id") or "").strip()
        if configured:
            return configured
        cached = getattr(self, "_project_id_cache", None)
        if cached:
            return cached
        data = self._client(UAccountClient, self._account_config()).get_project_list() or {}
        projects = data.get("ProjectSet") or []
        selected = next((item for item in projects if item.get("IsDefault")), None)
        selected = selected or (projects[0] if projects else None)
        project_id = str((selected or {}).get("ProjectId") or "").strip()
        if not project_id:
            raise ValueError("UCloud 未找到可访问项目，请在账号配置中填写 Project ID")
        self._project_id_cache = project_id
        return project_id

    def _client_config(self, region: str) -> dict:
        return {"public_key": self.access_key.strip(), "private_key": self.secret_key.strip(), "region": region, "project_id": self._project_id()}

    def _billing(self):
        if not _SDK_OK:
            raise RuntimeError(f"UCloud SDK 未安装: {_SDK_ERR}")
        # UBill is an account-level API. Do not send a project ID, because it
        # can make finance calls fail for keys not scoped to that project.
        return self._client(
            UBillClient,
            {
                "public_key": self.access_key.strip(),
                "private_key": self.secret_key.strip(),
                "region": str(self.provider_config.get("billing_region") or self.regions[0]),
                "base_url": str(self.provider_config.get("billing_endpoint") or "https://api.ucloud.cn"),
            },
        )

    @staticmethod
    def _cost_amount(value: object) -> float:
        try:
            return float(Decimal(str(value or "0")))
        except (InvalidOperation, TypeError, ValueError):
            return 0.0

    def get_monthly_cost(self) -> CostResult:
        """Read UBill's product overview, including paid and pending entries."""
        if not _SDK_OK:
            return CostResult(supported=False, message=f"UCloud SDK 未安装: {_SDK_ERR}")
        cycle = datetime.now(timezone.utc).strftime("%Y-%m")
        totals: dict[str, float] = {}
        try:
            client = self._billing()
            # The API separates booked (HideUnpaid=1) from current pending
            # spend (HideUnpaid=0); aggregate both for the current cycle.
            for hide_unpaid in (1, 0):
                data = client.list_u_bill_overview(
                    {"BillingCycle": cycle, "Dimension": "product", "HideUnpaid": hide_unpaid}
                ) or {}
                for row in data.get("Items") or []:
                    name = (
                        row.get("ProductCategory")
                        or row.get("ResourceType")
                        or "未分类产品"
                    )
                    amount = self._cost_amount(
                        row.get("AmountReal") if hide_unpaid else row.get("Amount")
                    )
                    totals[str(name)] = totals.get(str(name), 0.0) + amount
            items = [CostItem(name=name, amount=amount) for name, amount in totals.items()]
            return CostResult(
                supported=True,
                currency="CNY",
                total=sum(item.amount for item in items),
                items=items,
            )
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if any(token in message.lower() for token in ("permission", "unauthorized", "forbidden", "accessdenied")):
                message = f"无 UCloud 财务账单读取权限: {message}"
            return CostResult(supported=False, message=message)

    def get_cost_line_items(self, billing_cycle: str) -> CostLineItemsResult:
        """Normalize UBill resource details for application-level allocation."""
        if not _SDK_OK:
            return CostLineItemsResult(supported=False, message=f"UCloud SDK 未安装: {_SDK_ERR}")
        try:
            client = self._billing()
            rows = self._paged(
                lambda page: client.list_u_bill_detail({**page, "BillingCycle": billing_cycle, "PaidState": 0}),
                "Items",
            )
            items = []
            for row in rows:
                resource_id = row.get("ResourceId")
                provider_bill_id = "-".join(str(row.get(key) or "") for key in ("OrderNo", "ResourceId", "StartTime"))
                if not provider_bill_id.strip("-"):
                    continue
                payable = self._cost_amount(row.get("Amount"))
                items.append(CostLineItem(
                    provider_bill_id=provider_bill_id,
                    resource_identifier=resource_id,
                    product_name=str(row.get("ResourceType") or "未分类产品"),
                    amount=payable,
                    payable_amount=payable,
                    paid_amount=self._cost_amount(row.get("AmountReal")),
                    discount_amount=self._cost_amount(row.get("AmountCoupon")) + self._cost_amount(row.get("AmountFree")),
                    billing_date=str(row.get("StartTime") or "") or None,
                    currency="CNY",
                    raw_data=row,
                ))
            return CostLineItemsResult(supported=True, items=items)
        except Exception as exc:  # noqa: BLE001
            return CostLineItemsResult(supported=False, message=str(exc))

    @staticmethod
    def _vpc_cidrs(row: dict) -> str | None:
        networks = row.get("Network") or []
        if isinstance(networks, str):
            networks = [networks]
        ipv6_networks = row.get("IPv6Network") or []
        if isinstance(ipv6_networks, str):
            ipv6_networks = [ipv6_networks]
        return join_ips([*networks, *ipv6_networks])

    @staticmethod
    def _subnet_cidrs(row: dict) -> str | None:
        subnet = str(row.get("Subnet") or "").strip()
        netmask = str(row.get("Netmask") or "").strip()
        ipv4_cidr = subnet
        if subnet and "/" not in subnet and netmask:
            ipv4_cidr = f"{subnet}/{netmask}"
        ipv6_network = str(row.get("IPv6Network") or "").strip()
        return join_ips([ipv4_cidr, ipv6_network])

    @staticmethod
    def _paged(call, key: str, *, limit: int = 100) -> list[dict]:
        """Read every offset page returned by UCloud's official SDK."""
        offset, rows = 0, []
        while True:
            response = call({"Limit": limit, "Offset": offset}) or {}
            batch = response.get(key) or []
            rows.extend(batch)
            total = response.get("TotalCount")
            if not batch or len(batch) < limit or (total is not None and len(rows) >= int(total)):
                return rows
            offset += len(batch)

    def test_connection(self) -> ConnectionTestResult:
        if not _SDK_OK:
            return ConnectionTestResult(False, f"UCloud SDK 未安装: {_SDK_ERR}")
        start = time.monotonic()
        try:
            self._project_id()
            self._uhost(self.regions[0]).describe_uhost_instance({"Limit": 1, "Offset": 0})
            return ConnectionTestResult(True, "连接成功", int((time.monotonic() - start) * 1000))
        except Exception as exc:  # noqa: BLE001
            return ConnectionTestResult(False, f"连接失败: {self._format_error(exc)}")

    def get_ecs(self) -> List[NormalizedResource]:
        def scan(region: str):
            data = {"UHostSet": self._paged(self._uhost(region).describe_uhost_instance, "UHostSet")}
            out = []
            for row in data.get("UHostSet") or []:
                ips = row.get("IPSet") or []
                out.append(NormalizedResource(
                    resource_type=ResourceType.ECS, instance_id=row.get("UHostId"), instance_name=row.get("Name"),
                    region=region, zone=row.get("Zone"), status=normalize_status(row.get("State")),
                    public_ip=join_ips([ip.get("IP") for ip in ips if ip.get("Type") != "Private"]),
                    private_ip=join_ips([ip.get("IP") for ip in ips if ip.get("Type") == "Private"]),
                    tags=to_tag_dict(row.get("Tag")), raw_data=row, created_time=parse_datetime(row.get("CreateTime")),
                ))
            return out
        return self._scan_regions(self.regions, scan)

    def get_disk(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._client(UDiskClient, self._client_config(region))
            rows = self._paged(lambda page: client.describe_udisk({**page, "ProtocolVersion": 1}), "DataSet")
            return [NormalizedResource(resource_type=ResourceType.DISK, instance_id=row.get("UDiskId"), instance_name=row.get("Name") or row.get("UDiskId"), region=region, zone=row.get("Zone"), status=normalize_status(row.get("Status")), tags=to_tag_dict(row.get("Tag")), raw_data=row, created_time=parse_datetime(row.get("CreateTime"))) for row in rows if row.get("UDiskId")]
        return self._scan_regions(self.regions, scan)

    def get_rds(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._client(UDBClient, self._client_config(region))
            rows, seen = [], set()
            # UCloud requires a DB engine family for list calls. Scan every
            # documented family so non-MySQL UDB assets are not omitted.
            for class_type in ("SQL", "NOSQL", "POSTGRESQL"):
                for row in self._paged(lambda page, ct=class_type: client.describe_udb_instance({**page, "ClassType": ct}), "DataSet"):
                    if row.get("DBId") and row["DBId"] not in seen:
                        seen.add(row["DBId"])
                        rows.append(row)
            return [NormalizedResource(resource_type=ResourceType.RDS, instance_id=row.get("DBId"), instance_name=row.get("Name") or row.get("DBId"), region=region, zone=row.get("Zone"), status=normalize_status(row.get("State")), private_ip=row.get("VirtualIP"), tags=to_tag_dict(row.get("Tag")), raw_data=row, created_time=parse_datetime(row.get("CreateTime"))) for row in rows if row.get("DBId")]
        return self._scan_regions(self.regions, scan)

    def get_vpc(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(VPCClient, self._client_config(region)).describe_vpc, "DataSet")
            return [NormalizedResource(resource_type=ResourceType.VPC, instance_id=row.get("VPCId"), instance_name=row.get("Name") or row.get("VPCId"), region=region, status="Available", private_ip=self._vpc_cidrs(row), tags=to_tag_dict(row.get("Tag")), raw_data=row, created_time=parse_datetime(row.get("CreateTime"))) for row in rows if row.get("VPCId")]
        return self._scan_regions(self.regions, scan)

    def get_redis(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._client(UMemClient, self._client_config(region))
            rows = self._paged(lambda page: client.describe_umem({**page, "Protocol": "redis"}), "DataSet")
            return [NormalizedResource(
                resource_type=ResourceType.REDIS, instance_id=row.get("ResourceId"),
                instance_name=row.get("Name") or row.get("ResourceId"), region=region, zone=row.get("Zone"),
                status=normalize_status(row.get("State")),
                private_ip=join_ips(row.get("Address") or []), tags=to_tag_dict(row.get("Tag")), raw_data=row,
                created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("ResourceId")]
        return self._scan_regions(self.regions, scan)

    def get_lb(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(ULBClient, self._client_config(region)).describe_ulb, "DataSet")
            return [NormalizedResource(
                resource_type=ResourceType.LB, instance_id=row.get("ULBId"),
                instance_name=row.get("Name") or row.get("ULBId"), region=region, zone=row.get("Zone"),
                status=normalize_status(row.get("State", row.get("Status"))),
                public_ip=join_ips([item.get("EIP") for item in row.get("IPSet") or []]),
                private_ip=row.get("PrivateIP"),
                tags=to_tag_dict(row.get("Tag")), raw_data=row, created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("ULBId")]
        return self._scan_regions(self.regions, scan)

    def get_eip(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(UNetClient, self._client_config(region)).describe_eip, "EIPSet")
            return [NormalizedResource(
                resource_type=ResourceType.EIP, instance_id=row.get("EIPId"),
                instance_name=row.get("Name") or row.get("EIPId"), region=region,
                status=normalize_status(row.get("Status")), public_ip=join_ips(row.get("EIPAddr") or []),
                private_ip=(row.get("EIPBinding") or {}).get("PrivateIP"), tags=to_tag_dict(row.get("Tag")),
                raw_data=row, created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("EIPId")]
        return self._scan_regions(self.regions, scan)

    def get_security_group(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(UNetClient, self._client_config(region)).describe_firewall, "DataSet")
            return [NormalizedResource(
                resource_type=ResourceType.SECURITY_GROUP, instance_id=row.get("FWId"),
                instance_name=row.get("Name") or row.get("FWId"), region=region,
                status="Available", tags=to_tag_dict(row.get("Tag")), raw_data=row,
                created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("FWId")]
        return self._scan_regions(self.regions, scan)

    def get_subnet(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(VPCClient, self._client_config(region)).describe_subnet, "DataSet")
            return [NormalizedResource(
                resource_type=ResourceType.SUBNET, instance_id=row.get("SubnetId"),
                instance_name=row.get("SubnetName") or row.get("SubnetId"), region=region, zone=row.get("Zone"),
                status="Available", private_ip=self._subnet_cidrs(row),
                tags=to_tag_dict(row.get("Tag")), raw_data=row,
                created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("SubnetId")]
        return self._scan_regions(self.regions, scan)

    def get_oss(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(UFileClient, self._client_config(region)).describe_bucket, "DataSet")
            return [NormalizedResource(
                resource_type=ResourceType.OSS, instance_id=row.get("BucketId") or row.get("BucketName"),
                instance_name=row.get("BucketName"), region=row.get("Region") or region, status="Available",
                raw_data=row, created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("BucketId") or row.get("BucketName")]
        return self._scan_regions(self.regions, scan)

    def get_k8s(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(UK8SClient, self._client_config(region)).list_uk8s_cluster_v2, "ClusterSet")
            return [NormalizedResource(
                resource_type=ResourceType.K8S, instance_id=row.get("ClusterId"),
                instance_name=row.get("ClusterName") or row.get("ClusterId"), region=region,
                status=normalize_status(row.get("Status")), public_ip=row.get("ExternalApiServer"),
                private_ip=row.get("ApiServer"), raw_data=row, created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("ClusterId")]
        return self._scan_regions(self.regions, scan)

    def get_snapshot(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(UDiskClient, self._client_config(region)).describe_udisk_snapshot, "DataSet")
            return [NormalizedResource(
                resource_type=ResourceType.SNAPSHOT, instance_id=row.get("SnapshotId"),
                instance_name=row.get("Name") or row.get("SnapshotId"), region=region, zone=row.get("Zone"),
                status=normalize_status(row.get("Status")), raw_data=row, created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("SnapshotId")]
        return self._scan_regions(self.regions, scan)

    def get_image(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._uhost(region)
            rows = self._paged(lambda page: client.describe_image({**page, "ImageType": "Custom"}), "ImageSet")
            return [NormalizedResource(
                resource_type=ResourceType.IMAGE, instance_id=row.get("ImageId"),
                instance_name=row.get("ImageName") or row.get("ImageId"), region=region, zone=row.get("Zone"),
                status=normalize_status(row.get("State")), tags=to_tag_dict(row.get("Tag")),
                raw_data={**row, "normalized_image_scope": "custom"}, created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("ImageId")]
        return self._scan_regions(self.regions, scan)

    def get_dns(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paged(self._client(UDNSClient, self._client_config(region)).describe_udns_zone, "DNSZoneInfos")
            return [NormalizedResource(
                resource_type=ResourceType.DNS, instance_id=row.get("DNSZoneId") or row.get("DNSZoneName"),
                instance_name=row.get("DNSZoneName"), region=region, status=normalize_status(row.get("Status")),
                raw_data=row, created_time=parse_datetime(row.get("CreateTime")),
            ) for row in rows if row.get("DNSZoneId") or row.get("DNSZoneName")]
        return self._scan_regions(self.regions, scan)
