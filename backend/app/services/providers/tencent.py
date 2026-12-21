"""Tencent Cloud provider implementation.

Uses the official ``tencentcloud-sdk-python`` plus ``cos-python-sdk-v5`` for
object storage. Responses are parsed from ``resp.to_json_string()`` (the
documented PascalCase API shape) into the unified resource model.
"""
from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, List, Optional

from app.models.enums import CloudType, ResourceStatus, ResourceType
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

logger = logging.getLogger("opspilot.providers.tencent")

# --- Guarded SDK imports ---------------------------------------------------- #
try:
    from tencentcloud.common import credential
    from tencentcloud.common.profile.client_profile import ClientProfile
    from tencentcloud.common.profile.http_profile import HttpProfile
    from tencentcloud.cvm.v20170312 import cvm_client, models as cvm_models
    from tencentcloud.cdb.v20170320 import cdb_client, models as cdb_models
    from tencentcloud.redis.v20180412 import redis_client, models as redis_models
    from tencentcloud.clb.v20180317 import clb_client, models as clb_models
    from tencentcloud.vpc.v20170312 import vpc_client, models as vpc_models
    from tencentcloud.tke.v20180525 import tke_client, models as tke_models
    from tencentcloud.cbs.v20170312 import cbs_client, models as cbs_models
    from tencentcloud.billing.v20180709 import (
        billing_client,
        models as billing_models,
    )
    from tencentcloud.monitor.v20180724 import (
        monitor_client,
        models as monitor_models,
    )

    _SDK_OK = True
    _SDK_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _SDK_OK = False
    _SDK_ERR = f"{type(exc).__name__}: {exc}"

try:
    from qcloud_cos import CosConfig, CosS3Client  # type: ignore

    _COS_OK = True
    _COS_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _COS_OK = False
    _COS_ERR = f"{type(exc).__name__}: {exc}"


_MAX_PAGES = 20
_LIMIT = 100


def _err_text(exc: Exception) -> str:
    code = getattr(exc, "code", None) or getattr(exc, "get_code", lambda: None)()
    message = getattr(exc, "message", None) or getattr(exc, "get_message", lambda: None)()
    if code or message:
        return f"{code or ''}: {message or exc}".strip(": ")
    return str(exc)


def _resp_dict(resp: Any) -> dict:
    try:
        return json.loads(resp.to_json_string())
    except Exception:  # noqa: BLE001
        return {}


class TencentProvider(CloudProvider):
    cloud_type = CloudType.TENCENT
    # DescribeRegions is filtered to this account's China-site regions, so it is
    # not an authoritative provider-wide catalogue: one account's view must not
    # disable a shared region that still holds another account's active assets.
    region_discovery_is_authoritative = False

    def _format_error(self, exc: Exception) -> str:
        return _err_text(exc)

    # ------------------------------------------------------------------ #
    # client builders
    # ------------------------------------------------------------------ #
    def _profile(self):
        http_profile = HttpProfile()
        http_profile.reqTimeout = 25
        profile = ClientProfile()
        profile.httpProfile = http_profile
        return profile

    def _cred(self):
        if not _SDK_OK:
            raise RuntimeError(f"Tencent SDK not available: {_SDK_ERR}")
        return credential.Credential(self.access_key, self.secret_key)

    def _client(self, builder, region: str):
        return builder(self._cred(), region, self._profile())

    @staticmethod
    def _request_id(data: dict[str, Any]) -> str | None:
        return data.get("RequestId") or (data.get("Response") or {}).get("RequestId")

    def discover_regions(self) -> List[str]:
        """Enumerate every China-site CVM region for this account."""
        client = self._client(cvm_client.CvmClient, "ap-guangzhou")
        data = _resp_dict(client.DescribeRegions(cvm_models.DescribeRegionsRequest()))
        self._region_names = {str(row['Region']): str(row.get('RegionName') or row['Region'])
                              for row in data.get('RegionSet') or [] if row.get('Region')}
        china_site_name = re.compile(
            r"^(?:华北|华东|华南|华中|西南|西北|东北|港澳台)|中国"
        )
        regions = [
            r.get("Region")
            for r in (data.get("RegionSet") or [])
            if r.get("Region")
            and china_site_name.search(str(r.get("RegionName") or ""))
        ]
        return regions

    # ------------------------------------------------------------------ #
    # connection test
    # ------------------------------------------------------------------ #
    def test_connection(self) -> ConnectionTestResult:
        if not _SDK_OK:
            return ConnectionTestResult(False, f"腾讯云 SDK 未安装: {_SDK_ERR}")
        start = time.monotonic()
        try:
            client = self._client(cvm_client.CvmClient, "ap-guangzhou")
            client.DescribeRegions(cvm_models.DescribeRegionsRequest())
            latency = int((time.monotonic() - start) * 1000)
            return ConnectionTestResult(True, "连接成功", latency_ms=latency)
        except Exception as exc:  # noqa: BLE001
            return ConnectionTestResult(False, f"连接失败: {_err_text(exc)}")

    # ------------------------------------------------------------------ #
    # CVM lifecycle actions
    # ------------------------------------------------------------------ #
    def start_instance(self, *, region: str, instance_id: str) -> ProviderActionResult:
        try:
            req = cvm_models.StartInstancesRequest()
            req.InstanceIds = [instance_id]
            data = _resp_dict(self._client(cvm_client.CvmClient, region).StartInstances(req))
            return ProviderActionResult(True, True, "启动实例请求已提交", self._request_id(data), data)
        except Exception as exc:  # noqa: BLE001
            return ProviderActionResult(True, False, _err_text(exc))

    def stop_instance(self, *, region: str, instance_id: str, force: bool = False) -> ProviderActionResult:
        try:
            req = cvm_models.StopInstancesRequest()
            req.InstanceIds = [instance_id]
            req.ForceStop = force
            data = _resp_dict(self._client(cvm_client.CvmClient, region).StopInstances(req))
            return ProviderActionResult(True, True, "停止实例请求已提交", self._request_id(data), data)
        except Exception as exc:  # noqa: BLE001
            return ProviderActionResult(True, False, _err_text(exc))

    def restart_instance(self, *, region: str, instance_id: str, force: bool = False) -> ProviderActionResult:
        try:
            req = cvm_models.RebootInstancesRequest()
            req.InstanceIds = [instance_id]
            req.ForceReboot = force
            data = _resp_dict(self._client(cvm_client.CvmClient, region).RebootInstances(req))
            return ProviderActionResult(True, True, "重启实例请求已提交", self._request_id(data), data)
        except Exception as exc:  # noqa: BLE001
            return ProviderActionResult(True, False, _err_text(exc))

    # ------------------------------------------------------------------ #
    # billing — current-month spend by product
    # ------------------------------------------------------------------ #
    def get_monthly_cost(self) -> CostResult:
        if not _SDK_OK:
            return CostResult(supported=False, message=f"腾讯云 SDK 未安装: {_SDK_ERR}")
        try:
            # Billing is a region-agnostic global API; any region works.
            client = self._client(billing_client.BillingClient, "ap-guangzhou")
            today = datetime.now(timezone.utc).date()
            begin = today.replace(day=1).isoformat()
            end = today.isoformat()
            req = billing_models.DescribeBillSummaryByProductRequest()
            req.BeginTime = begin
            req.EndTime = end
            data = _resp_dict(client.DescribeBillSummaryByProduct(req))
            if str(data.get("Ready")) == "0":
                raise ValueError("腾讯云账单正在生成，请稍后重试")
            total_value = (data.get("SummaryTotal") or {}).get("RealTotalCost")
            if data.get("SummaryOverview") is None and total_value is None:
                raise ValueError("腾讯云未返回可用的费用汇总")
            items: List[CostItem] = []
            for r in data.get("SummaryOverview") or []:
                amount = float(r["RealTotalCost"])
                name = r.get("BusinessCodeName") or r.get("BusinessCode") or "其他"
                items.append(CostItem(name=name, amount=amount))
            total = float(total_value) if total_value is not None else sum(i.amount for i in items)
            return CostResult(supported=True, total=total, items=items)
        except Exception as exc:  # noqa: BLE001
            msg = _err_text(exc)
            # Finance permission is a separate grant from resource read access.
            if "AuthFailure" in msg or "UnauthorizedOperation" in msg:
                msg = f"无财务权限（需开通财务/账单读取权限）: {msg}"
            return CostResult(supported=False, message=msg)

    @staticmethod
    def _cost_amount(raw: object) -> float:
        """Normalize vendor decimal strings without propagating SDK quirks."""
        try:
            return float(Decimal(str(raw or "0")))
        except (InvalidOperation, TypeError, ValueError):
            return 0.0

    def get_cost_line_items(self, billing_cycle: str) -> CostLineItemsResult:
        """Read documented bill details and retain the provider resource ID.

        Tencent exposes payable/paid amounts on each component rather than the
        parent bill record. Persisting a component as a line prevents silently
        dropping CPU, disk, bandwidth or discount portions of the same resource.
        """
        if not _SDK_OK:
            return CostLineItemsResult(supported=False, message=f"腾讯云 SDK 未安装: {_SDK_ERR}")
        try:
            client = self._client(billing_client.BillingClient, "ap-guangzhou")
            items: list[CostLineItem] = []
            pages = BillPages(300)
            while not pages.done:
                request = billing_models.DescribeBillDetailRequest()
                request.Month = billing_cycle
                request.Offset = pages.offset
                request.Limit = pages.size
                request.NeedRecordNum = int(pages.number == 1)
                response = _resp_dict(client.DescribeBillDetail(request))
                rows = response["DetailSet"]
                pages.advance(rows, response.get("Total") if request.NeedRecordNum else None)
                for row in rows:
                    resource_id = row.get("ResourceId")
                    base_id = row.get("Id") or row.get("BillId") or row.get("OrderId")
                    for component_index, component in enumerate(row.get("ComponentSet") or []):
                        real_amount = self._cost_amount(component.get("RealCost"))
                        payable_amount = self._cost_amount(component.get("Cost"))
                        paid_amount = sum(
                            self._cost_amount(component.get(key))
                            for key in ("CashPayAmount", "VoucherPayAmount", "IncentivePayAmount", "TransferPayAmount")
                        )
                        identifier = "-".join(
                            str(part)
                            for part in (
                                base_id or resource_id or "bill",
                                row.get("BillDay") or row.get("PayTime") or billing_cycle,
                                component.get("ComponentCode") or component.get("ItemCode") or "component",
                                component_index,
                            )
                        )
                        product = component.get("ItemCodeName") or component.get("ComponentCodeName") or row.get("BusinessCodeName") or "未分类产品"
                        items.append(
                            CostLineItem(
                                provider_bill_id=identifier,
                                resource_identifier=resource_id,
                                product_name=str(product),
                                amount=real_amount,
                                payable_amount=payable_amount,
                                paid_amount=paid_amount or None,
                                discount_amount=payable_amount - real_amount if payable_amount else None,
                                billing_date=row.get("BillDay"),
                                region=row.get("RegionId") or row.get("RegionName"),
                                raw_data={"bill": row, "component": component},
                            )
                        )
            return CostLineItemsResult(supported=True, items=items, complete=True)
        except Exception as exc:  # noqa: BLE001
            message = _err_text(exc)
            if "AuthFailure" in message or "UnauthorizedOperation" in message:
                message = f"无财务权限（需开通财务/账单明细读取权限）: {message}"
            return CostLineItemsResult(supported=False, failed=True, message=message)

    def get_resource_metrics(
        self,
        *,
        resources: list[dict[str, Any]],
        start_time: datetime,
        end_time: datetime,
    ) -> ResourceMetricsResult:
        """Collect documented CVM CPU utilization points from Cloud Monitor."""
        if not _SDK_OK:
            return ResourceMetricsResult(supported=False, message=f"腾讯云 SDK 未安装: {_SDK_ERR}")
        try:
            samples: list[ResourceMetricSample] = []
            by_region: dict[str, list[dict[str, Any]]] = {}
            for resource in resources:
                if resource.get("resource_type") != ResourceType.ECS.value or not resource.get("instance_id"):
                    continue
                by_region.setdefault(resource.get("region") or "ap-guangzhou", []).append(resource)
            for region, region_resources in by_region.items():
                client = self._client(monitor_client.MonitorClient, region)
                for batch_start in range(0, len(region_resources), 20):
                    batch = region_resources[batch_start:batch_start + 20]
                    request = monitor_models.GetMonitorDataRequest()
                    request.Namespace = "QCE/CVM"
                    request.MetricName = "CPUUsage"
                    request.Period = 300
                    request.StartTime = start_time.strftime("%Y-%m-%d %H:%M:%S")
                    request.EndTime = end_time.strftime("%Y-%m-%d %H:%M:%S")
                    instances = []
                    for resource in batch:
                        instance = monitor_models.Instance()
                        dimension = monitor_models.Dimension()
                        dimension.Name = "InstanceId"
                        dimension.Value = resource["instance_id"]
                        instance.Dimensions = [dimension]
                        instances.append(instance)
                    request.Instances = instances
                    data = _resp_dict(client.GetMonitorData(request))
                    for point in data.get("DataPoints") or []:
                        dimensions = {
                            str(item.get("Name") or "").lower(): str(item.get("Value") or "")
                            for item in (point.get("Dimensions") or [])
                        }
                        resource_identifier = dimensions.get("instanceid") or (batch[0]["instance_id"] if len(batch) == 1 else None)
                        if not resource_identifier:
                            continue
                        timestamps = point.get("Timestamps") or []
                        values = point.get("Values") or point.get("AvgValues") or []
                        for timestamp, metric_value in zip(timestamps, values):
                            samples.append(ResourceMetricSample(
                                resource_identifier=resource_identifier,
                                metric_name="cpu_utilization",
                                value=self._cost_amount(metric_value),
                                collected_at=datetime.fromtimestamp(float(timestamp), tz=timezone.utc),
                                unit="percent",
                                dimensions={"namespace": "QCE/CVM", "native_metric": "CPUUsage"},
                            ))
            return ResourceMetricsResult(supported=True, items=samples)
        except Exception as exc:  # noqa: BLE001
            message = _err_text(exc)
            if "AuthFailure" in message or "UnauthorizedOperation" in message:
                message = f"无腾讯云监控读取权限: {message}"
            return ResourceMetricsResult(supported=False, message=message)

    def get_product_types(self, months: int = 6) -> ProductCatalogResult:
        if not _SDK_OK:
            return ProductCatalogResult(
                supported=False, message=f"腾讯云 SDK 未安装: {_SDK_ERR}"
            )
        try:
            client = self._client(billing_client.BillingClient, "ap-guangzhou")
            products: list[str] = []
            seen: set[str] = set()
            for month in recent_months(months):
                req = billing_models.DescribeBillSummaryByProductRequest()
                req.BeginTime = month
                req.EndTime = month
                data = _resp_dict(client.DescribeBillSummaryByProduct(req))
                for r in data.get("SummaryOverview") or []:
                    name = r.get("BusinessCodeName") or r.get("BusinessCode")
                    if name and name not in seen:
                        seen.add(name)
                        products.append(name)
            return ProductCatalogResult(supported=True, products=products)
        except Exception as exc:  # noqa: BLE001
            msg = _err_text(exc)
            if "AuthFailure" in msg or "UnauthorizedOperation" in msg:
                msg = f"无财务权限（需开通财务/账单读取权限）: {msg}"
            return ProductCatalogResult(supported=False, message=msg)

    # ------------------------------------------------------------------ #
    # CVM
    # ------------------------------------------------------------------ #
    def get_ecs(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(cvm_client.CvmClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = cvm_models.DescribeInstancesRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeInstances(req))
                rows = data.get("InstanceSet") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.ECS,
                            instance_id=r.get("InstanceId"),
                            instance_name=r.get("InstanceName"),
                            region=region,
                            zone=(r.get("Placement") or {}).get("Zone"),
                            status=normalize_status(r.get("InstanceState")),
                            public_ip=join_ips(r.get("PublicIpAddresses")),
                            private_ip=join_ips(r.get("PrivateIpAddresses")),
                            tags=to_tag_dict(r.get("Tags")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreatedTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # CDB (MySQL)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _cdb_status(code: Any) -> str:
        try:
            code = int(code)
        except (TypeError, ValueError):
            return ResourceStatus.UNKNOWN.value
        if code == 1:
            return ResourceStatus.RUNNING.value
        if code in (4, 5):
            return ResourceStatus.STOPPED.value
        return ResourceStatus.AVAILABLE.value

    def get_rds(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(cdb_client.CdbClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = cdb_models.DescribeDBInstancesRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeDBInstances(req))
                rows = data.get("Items") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.RDS,
                            instance_id=r.get("InstanceId"),
                            instance_name=r.get("InstanceName"),
                            region=r.get("Region") or region,
                            zone=r.get("Zone"),
                            status=self._cdb_status(r.get("Status")),
                            public_ip=r.get("WanDomain"),
                            private_ip=r.get("Vip"),
                            tags=to_tag_dict(r.get("ResourceTags")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreateTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # Redis
    # ------------------------------------------------------------------ #
    @staticmethod
    def _redis_status(code: Any) -> str:
        try:
            code = int(code)
        except (TypeError, ValueError):
            return ResourceStatus.UNKNOWN.value
        if code == 2:
            return ResourceStatus.RUNNING.value
        if code in (-2, -3):
            return ResourceStatus.STOPPED.value
        return ResourceStatus.AVAILABLE.value

    def get_redis(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(redis_client.RedisClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = redis_models.DescribeInstancesRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeInstances(req))
                rows = data.get("InstanceSet") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.REDIS,
                            instance_id=r.get("InstanceId"),
                            instance_name=r.get("InstanceName"),
                            region=region,
                            zone=str(r.get("ZoneId")) if r.get("ZoneId") else None,
                            status=self._redis_status(r.get("Status")),
                            public_ip=r.get("WanIp") or None,
                            private_ip=r.get("Vip"),
                            tags=to_tag_dict(r.get("InstanceTags")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("Createtime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # CLB
    # ------------------------------------------------------------------ #
    @staticmethod
    def _clb_status(code: Any) -> str:
        try:
            return (
                ResourceStatus.RUNNING.value
                if int(code) == 1
                else ResourceStatus.AVAILABLE.value
            )
        except (TypeError, ValueError):
            return ResourceStatus.AVAILABLE.value

    def get_lb(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(clb_client.ClbClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = clb_models.DescribeLoadBalancersRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeLoadBalancers(req))
                rows = data.get("LoadBalancerSet") or []
                for r in rows:
                    public = (r.get("LoadBalancerType") or "").lower() == "open"
                    vips = r.get("LoadBalancerVips") or []
                    addr = join_ips(vips)
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.LB,
                            instance_id=r.get("LoadBalancerId"),
                            instance_name=r.get("LoadBalancerName"),
                            region=region,
                            zone=None,
                            status=self._clb_status(r.get("Status")),
                            public_ip=addr if public else None,
                            private_ip=addr if not public else None,
                            tags=to_tag_dict(r.get("Tags")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreateTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # EIP
    # ------------------------------------------------------------------ #
    def get_eip(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(vpc_client.VpcClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = vpc_models.DescribeAddressesRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeAddresses(req))
                rows = data.get("AddressSet") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.EIP,
                            instance_id=r.get("AddressId"),
                            instance_name=r.get("AddressName") or r.get("AddressIp"),
                            region=region,
                            zone=None,
                            status=normalize_status(r.get("AddressStatus")),
                            public_ip=r.get("AddressIp"),
                            private_ip=None,
                            tags=to_tag_dict(r.get("TagSet")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreatedTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # COS (object storage) — global listing
    # ------------------------------------------------------------------ #
    def get_oss(self) -> List[NormalizedResource]:
        if not _COS_OK:
            raise RuntimeError(f"cos-python-sdk-v5 not available: {_COS_ERR}")
        config = CosConfig(
            Region=self.regions[0] if self.regions else "ap-guangzhou",
            SecretId=self.access_key,
            SecretKey=self.secret_key,
        )
        client = CosS3Client(config)
        data = client.list_buckets()
        buckets = ((data or {}).get("Buckets") or {}).get("Bucket") or []
        if isinstance(buckets, dict):
            buckets = [buckets]
        items: List[NormalizedResource] = []
        for b in buckets:
            items.append(
                NormalizedResource(
                    resource_type=ResourceType.OSS,
                    instance_id=b.get("Name"),
                    instance_name=b.get("Name"),
                    region=b.get("Location"),
                    zone=None,
                    status="Available",
                    public_ip=None,
                    private_ip=None,
                    tags=None,
                    raw_data=b,
                    created_time=parse_datetime(b.get("CreationDate")),
                )
            )
        return items

    # ------------------------------------------------------------------ #
    # VPC
    # ------------------------------------------------------------------ #
    def get_vpc(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(vpc_client.VpcClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = vpc_models.DescribeVpcsRequest()
                req.Limit = str(_LIMIT)
                req.Offset = str(page * _LIMIT)
                data = _resp_dict(client.DescribeVpcs(req))
                rows = data.get("VpcSet") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.VPC,
                            instance_id=r.get("VpcId"),
                            instance_name=r.get("VpcName") or r.get("VpcId"),
                            region=region,
                            zone=None,
                            status="Available",
                            public_ip=None,
                            private_ip=r.get("CidrBlock"),
                            tags=to_tag_dict(r.get("TagSet")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreatedTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    def get_subnet(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(vpc_client.VpcClient, region)
            items: dict[str, NormalizedResource] = {}
            expected_total = None
            for _ in range(_MAX_PAGES):
                request = vpc_models.DescribeSubnetsRequest()
                request.Limit = str(_LIMIT)
                request.Offset = str(len(items))
                data = json.loads(client.DescribeSubnets(request).to_json_string())
                rows, total = data.get("SubnetSet"), data.get("TotalCount")
                if not isinstance(rows, list) or type(total) is not int or total < 0:
                    raise RuntimeError("腾讯云子网响应缺少列表或总数")
                if expected_total is not None and total != expected_total:
                    raise RuntimeError("腾讯云子网总数在分页期间变化")
                expected_total = total
                for row in rows:
                    subnet_id = row.get("SubnetId")
                    if not subnet_id or subnet_id in items:
                        raise RuntimeError("腾讯云子网分页含缺失或重复的子网 ID")
                    items[subnet_id] = NormalizedResource(
                        resource_type=ResourceType.SUBNET,
                        instance_id=subnet_id,
                        instance_name=row.get("SubnetName") or subnet_id,
                        region=region,
                        zone=row.get("Zone"),
                        status="Available",
                        private_ip=join_ips([row.get("CidrBlock"), row.get("Ipv6CidrBlock")]),
                        tags=to_tag_dict(row.get("TagSet")),
                        raw_data=row,
                        created_time=parse_datetime(row.get("CreatedTime")),
                    )
                if len(items) == total:
                    return list(items.values())
                if not rows or len(items) > total:
                    raise RuntimeError("腾讯云子网分页结果与总数不一致")
            raise RuntimeError("腾讯云子网查询超过分页安全限制")

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # Security Group
    # ------------------------------------------------------------------ #
    def get_security_group(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(vpc_client.VpcClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = vpc_models.DescribeSecurityGroupsRequest()
                req.Limit = str(_LIMIT)
                req.Offset = str(page * _LIMIT)
                data = _resp_dict(client.DescribeSecurityGroups(req))
                rows = data.get("SecurityGroupSet") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.SECURITY_GROUP,
                            instance_id=r.get("SecurityGroupId"),
                            instance_name=r.get("SecurityGroupName")
                            or r.get("SecurityGroupId"),
                            region=region,
                            zone=None,
                            status="Available",
                            public_ip=None,
                            private_ip=None,
                            tags=to_tag_dict(r.get("TagSet")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreatedTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # CBS disks
    # ------------------------------------------------------------------ #
    def get_disk(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(cbs_client.CbsClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = cbs_models.DescribeDisksRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeDisks(req))
                rows = data.get("DiskSet") or []
                for r in rows:
                    placement = r.get("Placement") or {}
                    attached_instances = r.get("AttachedInstances") or []
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.DISK,
                            instance_id=r.get("DiskId"),
                            instance_name=r.get("DiskName") or r.get("DiskId"),
                            region=region,
                            zone=placement.get("Zone"),
                            status=normalize_status(r.get("DiskState")),
                            public_ip=None,
                            private_ip=join_ips(attached_instances),
                            tags=to_tag_dict(r.get("Tags")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreateTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # CBS snapshots
    # ------------------------------------------------------------------ #
    def get_snapshot(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(cbs_client.CbsClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = cbs_models.DescribeSnapshotsRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeSnapshots(req))
                rows = data.get("SnapshotSet") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.SNAPSHOT,
                            instance_id=r.get("SnapshotId"),
                            instance_name=r.get("SnapshotName") or r.get("SnapshotId"),
                            region=region,
                            zone=None,
                            status=normalize_status(r.get("SnapshotState")),
                            public_ip=None,
                            private_ip=r.get("DiskId"),
                            tags=to_tag_dict(r.get("Tags")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreateTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # CVM images
    # ------------------------------------------------------------------ #
    def get_image(self) -> List[NormalizedResource]:
        allowed_image_types = {"PRIVATE_IMAGE", "SHARED_IMAGE"}

        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(cvm_client.CvmClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = cvm_models.DescribeImagesRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeImages(req))
                rows = data.get("ImageSet") or []
                for r in rows:
                    image_type = str(r.get("ImageType") or "").upper()
                    if image_type not in allowed_image_types:
                        continue
                    image_scope = "custom" if image_type == "PRIVATE_IMAGE" else "shared"
                    raw = {**r, "normalized_image_scope": image_scope}
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.IMAGE,
                            instance_id=r.get("ImageId"),
                            instance_name=r.get("ImageName") or r.get("ImageId"),
                            region=region,
                            zone=None,
                            status=normalize_status(r.get("ImageState")),
                            public_ip=None,
                            private_ip=r.get("OsName") or r.get("Platform"),
                            tags=to_tag_dict(r.get("Tags")),
                            raw_data=raw,
                            created_time=parse_datetime(r.get("CreatedTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)

    # ------------------------------------------------------------------ #
    # TKE (managed Kubernetes)
    # ------------------------------------------------------------------ #
    def get_k8s(self) -> List[NormalizedResource]:
        def scan(region: str) -> List[NormalizedResource]:
            client = self._client(tke_client.TkeClient, region)
            items: List[NormalizedResource] = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                req = tke_models.DescribeClustersRequest()
                req.Limit = _LIMIT
                req.Offset = page * _LIMIT
                data = _resp_dict(client.DescribeClusters(req))
                rows = data.get("Clusters") or []
                for r in rows:
                    items.append(
                        NormalizedResource(
                            resource_type=ResourceType.K8S,
                            instance_id=r.get("ClusterId"),
                            instance_name=r.get("ClusterName"),
                            region=region,
                            zone=None,
                            status=normalize_status(r.get("ClusterStatus")),
                            public_ip=None,
                            private_ip=(r.get("ClusterNetworkSettings") or {}).get(
                                "ClusterCIDR"
                            ),
                            tags=to_tag_dict(r.get("TagSpecification")),
                            raw_data=r,
                            created_time=parse_datetime(r.get("CreatedTime")),
                        )
                    )
                if self._inventory_page_complete(page * _LIMIT, _LIMIT, len(rows), data.get("TotalCount")):
                    break
            return items

        return self._scan_regions(self.regions, scan)
