"""Aliyun (Alibaba Cloud) provider implementation.

Uses the official Alibaba Cloud OpenAPI V2 (Darabonba) SDKs plus ``oss2`` for
object storage. Each collector scans the configured regions and normalises the
provider payload into :class:`~app.services.providers.base.NormalizedResource`.

Responses are parsed via each model's ``to_map()`` (the documented PascalCase
API shape) rather than SDK attribute names, which keeps parsing stable across
minor SDK releases.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, List, Optional

from app.models.enums import CloudType, ResourceType
from app.services.providers.billing import BillPages
from app.services.providers.base import (
    CloudProvider,
    ConnectionTestResult,
    CostItem,
    CostLineItem,
    CostLineItemsResult,
    CostResult,
    NormalizedResource,
    ProviderActionResult,
    ProductCatalogResult,
    ResourceMetricSample,
    ResourceMetricsResult,
)
from app.services.providers.status import normalize_status
from app.utils.parsing import join_ips, parse_datetime, recent_months, to_tag_dict

logger = logging.getLogger("opspilot.providers.aliyun")

# --- Guarded SDK imports: the app must boot even if a sub-SDK is absent ----- #
try:
    from alibabacloud_tea_openapi import models as open_api_models
    from alibabacloud_ecs20140526.client import Client as EcsClient
    from alibabacloud_ecs20140526 import models as ecs_models
    from alibabacloud_rds20140815.client import Client as RdsClient
    from alibabacloud_rds20140815 import models as rds_models
    from alibabacloud_r_kvstore20150101.client import Client as RKvClient
    from alibabacloud_r_kvstore20150101 import models as rkv_models
    from alibabacloud_slb20140515.client import Client as SlbClient
    from alibabacloud_slb20140515 import models as slb_models
    from alibabacloud_vpc20160428.client import Client as VpcClient
    from alibabacloud_vpc20160428 import models as vpc_models
    from alibabacloud_cs20151215.client import Client as CsClient
    from alibabacloud_cs20151215 import models as cs_models
    from alibabacloud_cms20190101.client import Client as CmsClient
    from alibabacloud_cms20190101 import models as cms_models

    _SDK_OK = True
    _SDK_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _SDK_OK = False
    _SDK_ERR = f"{type(exc).__name__}: {exc}"

try:
    import oss2  # type: ignore

    _OSS_OK = True
    _OSS_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _OSS_OK = False
    _OSS_ERR = f"{type(exc).__name__}: {exc}"

# Billing uses the legacy aliyunsdkcore (AcsClient) BSS OpenAPI, separate from
# the V2 resource SDKs above. Guarded so a missing billing SDK never blocks sync.
try:
    from aliyunsdkcore.client import AcsClient
    from aliyunsdkcore.http import protocol_type
    from aliyunsdkbssopenapi.request.v20171214.QueryBillOverviewRequest import (
        QueryBillOverviewRequest,
    )
    from aliyunsdkbssopenapi.request.v20171214.QueryInstanceBillRequest import QueryInstanceBillRequest

    _BSS_OK = True
    _BSS_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _BSS_OK = False
    _BSS_ERR = f"{type(exc).__name__}: {exc}"


_MAX_PAGES = 20  # safety cap: <= 2000 items per resource type per region


def instance_bill_id(row: dict) -> str:
    # QueryInstanceBill returns separate Item values (e.g. usage and discount)
    # for the same instance and date. Amounts can change on a later read.
    dimensions = (
        row.get("BillAccountID") or row.get("BillAccountName"),
        row.get("InstanceID") or row.get("InstanceId"),
        row.get("BillingDate"), row.get("ProductCode"), row.get("ProductType"),
        row.get("SubscriptionType"), row.get("BillingItemCode") or row.get("BillingItem"),
        row.get("Item"), row.get("Currency"),
    )
    if not any(dimensions):
        raise ValueError("阿里云账单缺少明细标识")
    return "ali-bss:" + hashlib.sha256(json.dumps(dimensions, ensure_ascii=False).encode()).hexdigest()


def _err_text(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    message = getattr(exc, "message", None)
    if code or message:
        return f"{code or ''}: {message or exc}".strip(": ")
    return str(exc)


class AliyunProvider(CloudProvider):
    cloud_type = CloudType.ALIYUN
    # https://help.aliyun.com/zh/user-center/product-overview/regional-name-change-announcement
    retired_regions = frozenset({"cn-fuzhou", "cn-nanjing"})

    def _format_error(self, exc: Exception) -> str:
        return _err_text(exc)

    # ------------------------------------------------------------------ #
    # client builders
    # ------------------------------------------------------------------ #
    def _config(
        self, endpoint: Optional[str] = None, *, region_id: Optional[str] = None
    ):
        if not _SDK_OK:
            raise RuntimeError(f"Aliyun SDK not available: {_SDK_ERR}")
        config = open_api_models.Config(
            access_key_id=self.access_key,
            access_key_secret=self.secret_key,
            region_id=region_id,
        )
        if endpoint:
            config.endpoint = endpoint
        config.read_timeout = 20000
        config.connect_timeout = 10000
        return config

    def _ecs(self, region: str):
        return EcsClient(self._config(f"ecs.{region}.aliyuncs.com"))

    @staticmethod
    def _request_id(body: dict[str, Any]) -> str | None:
        return body.get("RequestId") or body.get("requestId")

    def _rds(self, region: str):
        return RdsClient(self._config(f"rds.{region}.aliyuncs.com"))

    def _rkv(self, region: str):
        # Redis uses the SDK's regional endpoint map. For example, the
        # official endpoint for cn-hangzhou is r-kvstore.aliyuncs.com; the
        # mechanically constructed r-kvstore.cn-hangzhou... name has no DNS.
        return RKvClient(self._config(region_id=region))

    def _slb(self, region: str):
        return SlbClient(self._config(f"slb.{region}.aliyuncs.com"))

    def _vpc(self, region: str):
        return VpcClient(self._config(f"vpc.{region}.aliyuncs.com"))

    def _network_regions(self, product_type: str) -> List[str]:
        """Intersect the account scan scope with the network product catalogue."""
        regions = self.regions
        request = vpc_models.DescribeRegionsRequest(product_type=product_type)
        body = self._vpc("cn-hangzhou").describe_regions(request).body.to_map()
        rows = (body.get("Regions") or {}).get("Region") or []
        supported = {row["RegionId"] for row in rows if row.get("RegionId")}
        if not supported:
            raise RuntimeError(f"阿里云 {product_type} 地域目录未返回有效地域")
        for region in regions:
            if region not in supported:
                self._region_scan_skips.append((region, f"阿里云 {product_type} 地域目录未列出，未查询"))
        return [region for region in regions if region in supported]

    def _cs(self, region: str):
        return CsClient(self._config(f"cs.{region}.aliyuncs.com"))

    def _cms(self, region: str):
        return CmsClient(self._config(f"metrics.{region}.aliyuncs.com"))

    # ------------------------------------------------------------------ #
    # connection test
    # ------------------------------------------------------------------ #
    def test_connection(self) -> ConnectionTestResult:
        if not _SDK_OK:
            return ConnectionTestResult(False, f"阿里云 SDK 未安装: {_SDK_ERR}")
        import time

        start = time.monotonic()
        try:
            client = self._ecs("cn-hangzhou")
            client.describe_regions(ecs_models.DescribeRegionsRequest())
            latency = int((time.monotonic() - start) * 1000)
            return ConnectionTestResult(True, "连接成功", latency_ms=latency)
        except Exception as exc:  # noqa: BLE001
            return ConnectionTestResult(False, f"连接失败: {_err_text(exc)}")

    def discover_regions(self) -> List[str]:
        """Enumerate China-site regions available to this account."""
        client = self._ecs("cn-hangzhou")
        body = client.describe_regions(ecs_models.DescribeRegionsRequest()).body.to_map()
        rows = (body.get("Regions") or {}).get("Region") or []
        self._region_names = {str(row['RegionId']): str(row.get('LocalName') or row['RegionId'])
                              for row in rows if row.get('RegionId')}
        # Alibaba assigns the cn-* namespace to its China-site catalogue,
        # including China Hong Kong. The API also returns international-site
        # regions for China accounts, so those must not enter inventory scans.
        return [
            r.get("RegionId")
            for r in rows
            if str(r.get("RegionId") or "").startswith("cn-")
        ]

    def _billing_client(self):
        if not _BSS_OK:
            raise RuntimeError(f"阿里云账单 SDK 未安装: {_BSS_ERR}")
        return AcsClient(self.access_key, self.secret_key, "cn-hangzhou", verify=True)

    @staticmethod
    def _billing_call(client, request):
        request.set_protocol_type(protocol_type.HTTPS)
        payload = json.loads(client.do_action_with_exception(request))
        if str(payload.get("Success")).lower() == "false":
            raise ValueError(payload.get("Code") or "阿里云账单读取失败")
        return payload

    @staticmethod
    def _cost_amount(value: object) -> float:
        try:
            return float(Decimal(str(value or "0")))
        except (InvalidOperation, TypeError, ValueError):
            return 0.0

    def get_monthly_cost(self) -> CostResult:
        """Return the current bill cycle's pre-tax payable cost by product."""
        if not _BSS_OK:
            return CostResult(
                supported=False, message=f"阿里云账单 SDK 未安装: {_BSS_ERR}"
            )
        cycle = datetime.now(timezone.utc).strftime("%Y-%m")
        try:
            request = QueryBillOverviewRequest()
            request.set_BillingCycle(cycle)
            payload = self._billing_call(self._billing_client(), request)
            rows = payload["Data"]["Items"]["Item"]
            if not isinstance(rows, list):
                raise ValueError("阿里云未返回可用的费用列表")
            items = [
                CostItem(
                    name=str(row.get("ProductName") or row.get("ProductCode") or "未分类产品"),
                    # PretaxAmount is the BSS payable bill amount after
                    # discounts and before tax; it is the standard BSS
                    # product-level cost figure for the billing cycle.
                    amount=self._cost_amount(row.get("PretaxAmount")),
                )
                for row in rows
            ]
            return CostResult(
                supported=True,
                currency="CNY",
                total=sum(item.amount for item in items),
                items=items,
            )
        except Exception as exc:  # noqa: BLE001
            message = _err_text(exc)
            if any(token in message.lower() for token in ("forbidden", "nopermission", "unauthorized")):
                message = f"无阿里云费用中心读取权限: {message}"
            return CostResult(supported=False, message=message)

    def get_cost_line_items(self, billing_cycle: str) -> CostLineItemsResult:
        if not _BSS_OK:
            return CostLineItemsResult(supported=False, message=f"阿里云账单 SDK 未安装: {_BSS_ERR}")
        try:
            client, items = self._billing_client(), []
            pages = BillPages(100)
            while not pages.done:
                request = QueryInstanceBillRequest()
                request.set_BillingCycle(billing_cycle)
                request.set_PageNum(pages.number)
                request.set_PageSize(pages.size)
                payload = self._billing_call(client, request)
                data = payload["Data"]
                rows = (data.get("Items") or {}).get("Item")
                if rows is None and str(data.get("TotalCount")) == "0":
                    rows = []
                pages.advance(rows, data.get("TotalCount"))
                for row in rows:
                    resource_id = row.get("InstanceID") or row.get("InstanceId")
                    bill_id = instance_bill_id(row)
                    amount = self._cost_amount(row.get("PretaxAmount"))
                    items.append(CostLineItem(provider_bill_id=bill_id, resource_identifier=resource_id, product_name=str(row.get("ProductName") or row.get("ProductCode") or "未分类产品"), amount=amount, payable_amount=amount, paid_amount=self._cost_amount(row.get("PaymentAmount")), discount_amount=self._cost_amount(row.get("InvoiceDiscount")), billing_date=row.get("BillingDate"), region=row.get("Region"), raw_data=row))
            return CostLineItemsResult(supported=True, items=items, complete=True)
        except Exception as exc:  # noqa: BLE001
            return CostLineItemsResult(supported=False, failed=True, message=_err_text(exc))

    # ------------------------------------------------------------------ #
    # ECS lifecycle actions
    # ------------------------------------------------------------------ #
    def start_instance(self, *, region: str, instance_id: str) -> ProviderActionResult:
        try:
            body = self._ecs(region).start_instance(ecs_models.StartInstanceRequest(instance_id=instance_id)).body.to_map()
            return ProviderActionResult(True, True, "启动实例请求已提交", self._request_id(body), body)
        except Exception as exc:  # noqa: BLE001
            return ProviderActionResult(True, False, _err_text(exc))

    def stop_instance(self, *, region: str, instance_id: str, force: bool = False) -> ProviderActionResult:
        try:
            body = self._ecs(region).stop_instance(ecs_models.StopInstanceRequest(instance_id=instance_id, force_stop=force)).body.to_map()
            return ProviderActionResult(True, True, "停止实例请求已提交", self._request_id(body), body)
        except Exception as exc:  # noqa: BLE001
            return ProviderActionResult(True, False, _err_text(exc))

    def restart_instance(self, *, region: str, instance_id: str, force: bool = False) -> ProviderActionResult:
        try:
            body = self._ecs(region).reboot_instance(ecs_models.RebootInstanceRequest(instance_id=instance_id, force_stop=force)).body.to_map()
            return ProviderActionResult(True, True, "重启实例请求已提交", self._request_id(body), body)
        except Exception as exc:  # noqa: BLE001
            return ProviderActionResult(True, False, _err_text(exc))

    # ------------------------------------------------------------------ #
    # billing — products billed over the trailing window
    # ------------------------------------------------------------------ #
    def get_resource_metrics(self, *, resources: list[dict[str, Any]], start_time: datetime, end_time: datetime) -> ResourceMetricsResult:
        try:
            items: list[ResourceMetricSample] = []
            for resource in resources:
                if resource.get("resource_type") != ResourceType.ECS.value:
                    continue
                request = cms_models.DescribeMetricListRequest(
                    namespace="acs_ecs_dashboard", metric_name="CPUUtilization",
                    dimensions=json.dumps({"instanceId": resource["instance_id"]}, separators=(",", ":")),
                    start_time=start_time.strftime("%Y-%m-%d %H:%M:%S"), end_time=end_time.strftime("%Y-%m-%d %H:%M:%S"),
                    period="300", region_id=resource.get("region"),
                )
                body = self._cms(resource.get("region") or "cn-hangzhou").describe_metric_list(request).body.to_map()
                points = json.loads(body.get("Datapoints") or "[]")
                for point in points:
                    timestamp = point.get("timestamp") or point.get("Timestamp")
                    value = point.get("Average") or point.get("average")
                    if timestamp is not None and value is not None:
                        items.append(ResourceMetricSample(resource_identifier=resource["instance_id"], metric_name="cpu_utilization", value=self._cost_amount(value), collected_at=datetime.fromtimestamp(float(timestamp) / 1000, tz=timezone.utc), dimensions={"namespace":"acs_ecs_dashboard","native_metric":"CPUUtilization"}))
            return ResourceMetricsResult(supported=True, items=items)
        except Exception as exc:  # noqa: BLE001
            return ResourceMetricsResult(supported=False, message=_err_text(exc))

    def get_product_types(self, months: int = 6) -> ProductCatalogResult:
        if not _BSS_OK:
            return ProductCatalogResult(
                supported=False, message=f"阿里云账单 SDK 未安装: {_BSS_ERR}"
            )
        try:
            client = self._billing_client()
            products: list[str] = []
            seen: set[str] = set()
            for month in recent_months(months):
                req = QueryBillOverviewRequest()
                req.set_BillingCycle(month)
                data = self._billing_call(client, req)
                items = (
                    ((data.get("Data") or {}).get("Items") or {}).get("Item")
                ) or []
                for it in items:
                    name = it.get("ProductName")
                    if name and name not in seen:
                        seen.add(name)
                        products.append(name)
            return ProductCatalogResult(supported=True, products=products)
        except Exception as exc:  # noqa: BLE001
            msg = _err_text(exc)
            if "Forbidden" in msg or "NoPermission" in msg or "Unauthorized" in msg:
                msg = f"无账单权限（需开通费用中心读取权限）: {msg}"
            return ProductCatalogResult(supported=False, message=msg)

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # ECS
    # ------------------------------------------------------------------ #
    def get_ecs(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._ecs(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = ecs_models.DescribeInstancesRequest(
                    region_id=region, page_size=100, page_number=page
                )
                body = client.describe_instances(req).body.to_map()
                rows = (body.get("Instances") or {}).get("Instance") or []
                for r in rows:
                    items.append(self._map_ecs(region, r))
                if self._inventory_page_complete((page - 1) * 100, 100, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    def _map_ecs(self, region: str, r: dict) -> NormalizedResource:
        public = (r.get("PublicIpAddress") or {}).get("IpAddress") or []
        eip = (r.get("EipAddress") or {}).get("IpAddress")
        if eip:
            public = list(public) + [eip]
        private = (
            ((r.get("VpcAttributes") or {}).get("PrivateIpAddress") or {}).get("IpAddress")
            or (r.get("InnerIpAddress") or {}).get("IpAddress")
            or []
        )
        return NormalizedResource(
            resource_type=ResourceType.ECS,
            instance_id=r.get("InstanceId"),
            instance_name=r.get("InstanceName"),
            region=r.get("RegionId") or region,
            zone=r.get("ZoneId"),
            status=normalize_status(r.get("Status")),
            public_ip=join_ips(public),
            private_ip=join_ips(private),
            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
            raw_data=r,
            created_time=parse_datetime(r.get("CreationTime")),
        )

    # ------------------------------------------------------------------ #
    # RDS
    # ------------------------------------------------------------------ #
    def get_rds(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._rds(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = rds_models.DescribeDBInstancesRequest(
                    region_id=region, page_size=100, page_number=page
                )
                body = client.describe_dbinstances(req).body.to_map()
                rows = (body.get("Items") or {}).get("DBInstance") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.RDS,
                            instance_id=r.get("DBInstanceId"),
                            instance_name=r.get("DBInstanceDescription")
                            or r.get("DBInstanceId"),
                            region=r.get("RegionId") or region,
                            zone=r.get("ZoneId"),
                            status=normalize_status(r.get("DBInstanceStatus")),
                            public_ip=r.get("ConnectionString"),
                            private_ip=None,
                            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreateTime")),
                        )
                    )
                if self._inventory_page_complete((page - 1) * 100, 100, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # Redis (KVStore)
    # ------------------------------------------------------------------ #
    def get_redis(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._rkv(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = rkv_models.DescribeInstancesRequest(
                    region_id=region, page_size=50, page_number=page
                )
                body = client.describe_instances(req).body.to_map()
                rows = (body.get("Instances") or {}).get("KVStoreInstance") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.REDIS,
                            instance_id=r.get("InstanceId"),
                            instance_name=r.get("InstanceName"),
                            region=r.get("RegionId") or region,
                            zone=r.get("ZoneId"),
                            status=normalize_status(r.get("InstanceStatus")),
                            public_ip=r.get("ConnectionDomain"),
                            private_ip=r.get("PrivateIp"),
                            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreateTime")),
                        )
                    )
                if self._inventory_page_complete((page - 1) * 50, 50, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # SLB
    # ------------------------------------------------------------------ #
    def get_lb(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._slb(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = slb_models.DescribeLoadBalancersRequest(
                    region_id=region, page_size=100, page_number=page
                )
                body = client.describe_load_balancers(req).body.to_map()
                rows = (body.get("LoadBalancers") or {}).get("LoadBalancer") or []
                for r in rows:
                    internet = (r.get("AddressType") or "").lower() == "internet"
                    addr = r.get("Address")
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.LB,
                            instance_id=r.get("LoadBalancerId"),
                            instance_name=r.get("LoadBalancerName"),
                            region=r.get("RegionId") or region,
                            zone=r.get("MasterZoneId"),
                            status=normalize_status(r.get("LoadBalancerStatus")),
                            public_ip=addr if internet else None,
                            private_ip=addr if not internet else None,
                            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreateTime")),
                        )
                    )
                if self._inventory_page_complete((page - 1) * 100, 100, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # EIP
    # ------------------------------------------------------------------ #
    def get_eip(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._vpc(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = vpc_models.DescribeEipAddressesRequest(
                    region_id=region, page_size=100, page_number=page
                )
                body = client.describe_eip_addresses(req).body.to_map()
                rows = (body.get("EipAddresses") or {}).get("EipAddress") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.EIP,
                            instance_id=r.get("AllocationId"),
                            instance_name=r.get("Name") or r.get("IpAddress"),
                            region=r.get("RegionId") or region,
                            zone=None,
                            status=normalize_status(r.get("Status")),
                            public_ip=r.get("IpAddress"),
                            private_ip=None,
                            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("AllocationTime")),
                        )
                    )
                if self._inventory_page_complete((page - 1) * 100, 100, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self._network_regions("EIP"), scan)

    # ------------------------------------------------------------------ #
    # OSS (object storage) — global listing via oss2
    # ------------------------------------------------------------------ #
    def get_oss(self) -> List[NormalizedResource]:
        if not _OSS_OK:
            raise RuntimeError(f"oss2 not available: {_OSS_ERR}")
        auth = oss2.Auth(self.access_key, self.secret_key)
        service = oss2.Service(auth, "https://oss-cn-hangzhou.aliyuncs.com")
        items: List[NormalizedResource] = []
        for b in oss2.BucketIterator(service):
            location = getattr(b, "location", "") or ""
            region = location.replace("oss-", "") if location else None
            items.append(
                NormalizedResource(
                    resource_type=ResourceType.OSS,
                    instance_id=b.name,
                    instance_name=b.name,
                    region=region,
                    zone=None,
                    status="Available",
                    public_ip=None,
                    private_ip=None,
                    tags=None,
                    raw_data={
                        "name": b.name,
                        "location": location,
                        "storage_class": getattr(b, "storage_class", None),
                        "creation_date": getattr(b, "creation_date", None),
                    },
                    created_time=parse_datetime(getattr(b, "creation_date", None)),
                )
            )
        return items

    # ------------------------------------------------------------------ #
    # VPC
    # ------------------------------------------------------------------ #
    def get_vpc(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._vpc(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = vpc_models.DescribeVpcsRequest(
                    region_id=region, page_size=50, page_number=page
                )
                body = client.describe_vpcs(req).body.to_map()
                rows = (body.get("Vpcs") or {}).get("Vpc") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.VPC,
                            instance_id=r.get("VpcId"),
                            instance_name=r.get("VpcName") or r.get("VpcId"),
                            region=r.get("RegionId") or region,
                            zone=None,
                            status=normalize_status(r.get("Status")),
                            public_ip=None,
                            private_ip=r.get("CidrBlock"),
                            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreationTime")),
                        )
                    )
                if self._inventory_page_complete((page - 1) * 50, 50, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self._network_regions("VPC"), scan)

    # ------------------------------------------------------------------ #
    # Security Group
    # ------------------------------------------------------------------ #
    def get_security_group(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._ecs(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = ecs_models.DescribeSecurityGroupsRequest(
                    region_id=region, page_size=50, page_number=page
                )
                body = client.describe_security_groups(req).body.to_map()
                rows = (body.get("SecurityGroups") or {}).get("SecurityGroup") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.SECURITY_GROUP,
                            instance_id=r.get("SecurityGroupId"),
                            instance_name=r.get("SecurityGroupName")
                            or r.get("SecurityGroupId"),
                            region=r.get("RegionId") or region,
                            zone=None,
                            status="Available",
                            public_ip=None,
                            private_ip=None,
                            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreationTime")),
                        )
                    )
                if self._inventory_page_complete((page - 1) * 50, 50, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # Cloud disks
    # ------------------------------------------------------------------ #
    def get_disk(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._ecs(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = ecs_models.DescribeDisksRequest(
                    region_id=region, page_size=100, page_number=page
                )
                body = client.describe_disks(req).body.to_map()
                rows = (body.get("Disks") or {}).get("Disk") or []
                for r in rows:
                    size = r.get("Size")
                    category = r.get("Category") or r.get("DiskCategory")
                    disk_type = r.get("Type") or r.get("DiskType")
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.DISK,
                            instance_id=r.get("DiskId"),
                            instance_name=r.get("DiskName") or r.get("DiskId"),
                            region=r.get("RegionId") or region,
                            zone=r.get("ZoneId"),
                            status=normalize_status(r.get("Status")),
                            public_ip=None,
                            private_ip=r.get("InstanceId"),
                            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                            raw_data={
                                **r,
                                "normalized_size_gb": size,
                                "normalized_category": category,
                                "normalized_disk_type": disk_type,
                            },
                            created_time=parse_datetime(r.get("CreationTime")),
                        )
                    )
                if self._inventory_page_complete((page - 1) * 100, 100, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # Disk snapshots
    # ------------------------------------------------------------------ #
    def get_snapshot(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._ecs(region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                req = ecs_models.DescribeSnapshotsRequest(
                    region_id=region, page_size=100, page_number=page
                )
                body = client.describe_snapshots(req).body.to_map()
                rows = (body.get("Snapshots") or {}).get("Snapshot") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.SNAPSHOT,
                            instance_id=r.get("SnapshotId"),
                            instance_name=r.get("SnapshotName") or r.get("SnapshotId"),
                            region=region,
                            zone=None,
                            status=normalize_status(r.get("Status")),
                            public_ip=None,
                            private_ip=r.get("SourceDiskId"),
                            tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreationTime")),
                        )
                    )
                if self._inventory_page_complete((page - 1) * 100, 100, len(rows), body.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # ECS images
    # ------------------------------------------------------------------ #
    def get_image(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._ecs(region)
            items: List[NormalizedResource] = []
            seen_ids: set[str] = set()
            for owner_alias, image_scope in (("self", "custom"), ("others", "shared")):
                for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                    req = ecs_models.DescribeImagesRequest(
                        region_id=region,
                        page_size=100,
                        page_number=page,
                        image_owner_alias=owner_alias,
                    )
                    body = client.describe_images(req).body.to_map()
                    rows = (body.get("Images") or {}).get("Image") or []
                    for r in rows:
                        image_id = r.get("ImageId")
                        if not image_id or image_id in seen_ids:
                            continue
                        seen_ids.add(image_id)
                        raw = {**r, "normalized_image_scope": image_scope}
                        items.append(
                            NormalizedResource(
                                resource_type=ResourceType.IMAGE,
                                instance_id=image_id,
                                instance_name=r.get("ImageName") or image_id,
                                region=region,
                                zone=None,
                                status=normalize_status(r.get("Status")),
                                public_ip=None,
                                private_ip=r.get("OSType") or r.get("Platform"),
                                tags=to_tag_dict((r.get("Tags") or {}).get("Tag")),
                                raw_data=raw,
                                created_time=parse_datetime(r.get("CreationTime")),
                            )
                        )
                    if self._inventory_page_complete((page - 1) * 100, 100, len(rows), body.get("TotalCount")):
                        break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # ACK (managed Kubernetes)
    # ------------------------------------------------------------------ #
    def get_k8s(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._cs(region)
            req = cs_models.DescribeClustersV1Request(region_id=region)
            body = client.describe_clusters_v1(req).body.to_map()
            rows = body.get("clusters") or []
            items: List[NormalizedResource] = []
            for r in rows:
                items.append(
                    NormalizedResource(
                        resource_type=ResourceType.K8S,
                        instance_id=r.get("cluster_id"),
                        instance_name=r.get("name"),
                        region=r.get("region_id") or region,
                        zone=r.get("zone_id"),
                        status=normalize_status(r.get("state")),
                        public_ip=None,
                        private_ip=None,
                        tags=to_tag_dict(r.get("tags")),
                        raw_data=r,
                        created_time=parse_datetime(r.get("created")),
                    )
                )
            return items

        return self._scan_regions(self.regions, scan)
