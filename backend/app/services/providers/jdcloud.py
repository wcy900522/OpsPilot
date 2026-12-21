"""JD Cloud provider backed by the official jdcloud-sdk package."""
from __future__ import annotations

import re
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import List

import httpx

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
from app.services.providers.sdk_utils import as_dict, value
from app.services.providers.billing import BillPages
from app.services.providers.status import normalize_status
from app.utils.parsing import join_ips, parse_datetime, to_tag_dict

try:
    from jdcloud_sdk.core.credential import Credential
    from jdcloud_sdk.services.vm.client.VmClient import VmClient
    from jdcloud_sdk.services.vm.apis.DescribeInstancesRequest import DescribeInstancesParameters, DescribeInstancesRequest
    from jdcloud_sdk.services.lavm.client.LavmClient import LavmClient
    from jdcloud_sdk.services.lavm.apis.DescribeInstancesRequest import DescribeInstancesParameters as LavmDescribeInstancesParameters, DescribeInstancesRequest as LavmDescribeInstancesRequest
    from jdcloud_sdk.services.lavm.apis.DescribeDisksRequest import DescribeDisksParameters as LavmDescribeDisksParameters, DescribeDisksRequest as LavmDescribeDisksRequest
    from jdcloud_sdk.services.vpc.client.VpcClient import VpcClient
    from jdcloud_sdk.services.vpc.apis.DescribeVpcsRequest import DescribeVpcsParameters, DescribeVpcsRequest
    from jdcloud_sdk.services.vpc.apis.DescribeNetworkSecurityGroupsRequest import DescribeNetworkSecurityGroupsParameters, DescribeNetworkSecurityGroupsRequest
    from jdcloud_sdk.services.vpc.apis.DescribeSubnetsRequest import DescribeSubnetsParameters, DescribeSubnetsRequest
    from jdcloud_sdk.services.rds.client.RdsClient import RdsClient
    from jdcloud_sdk.services.rds.apis.DescribeInstancesRequest import DescribeInstancesParameters as RdsDescribeInstancesParameters, DescribeInstancesRequest as RdsDescribeInstancesRequest
    from jdcloud_sdk.services.redis.client.RedisClient import RedisClient
    from jdcloud_sdk.services.redis.apis.DescribeCacheInstancesRequest import DescribeCacheInstancesParameters, DescribeCacheInstancesRequest
    from jdcloud_sdk.services.disk.client.DiskClient import DiskClient
    from jdcloud_sdk.services.disk.apis.DescribeDisksRequest import DescribeDisksParameters, DescribeDisksRequest
    from jdcloud_sdk.services.lb.client.LbClient import LbClient
    from jdcloud_sdk.services.lb.apis.DescribeLoadBalancersRequest import DescribeLoadBalancersParameters, DescribeLoadBalancersRequest
    from jdcloud_sdk.services.oss.client.OssClient import OssClient
    from jdcloud_sdk.services.oss.apis.ListBucketsRequest import ListBucketsParameters, ListBucketsRequest
    from jdcloud_sdk.services.kubernetes.client.KubernetesClient import KubernetesClient
    from jdcloud_sdk.services.kubernetes.apis.DescribeClustersRequest import DescribeClustersParameters, DescribeClustersRequest
    from jdcloud_sdk.services.vpc.apis.DescribeElasticIpsRequest import DescribeElasticIpsParameters, DescribeElasticIpsRequest
    from jdcloud_sdk.services.disk.apis.DescribeSnapshotsRequest import DescribeSnapshotsParameters, DescribeSnapshotsRequest
    from jdcloud_sdk.services.vm.apis.DescribeImagesRequest import DescribeImagesParameters, DescribeImagesRequest
    from jdcloud_sdk.services.domainservice.client.DomainserviceClient import DomainserviceClient
    from jdcloud_sdk.services.domainservice.apis.DescribeDomainsRequest import DescribeDomainsParameters, DescribeDomainsRequest
    from jdcloud_sdk.services.billing.client.BillingClient import BillingClient
    from jdcloud_sdk.services.billing.apis.DescribeBillSummarysRequest import DescribeBillSummarysParameters, DescribeBillSummarysRequest
    _SDK_OK, _SDK_ERR = True, None
except Exception as exc:  # noqa: BLE001
    _SDK_OK, _SDK_ERR = False, f"{type(exc).__name__}: {exc}"


class _SilentSdkLogger:
    """Prevent jdcloud-sdk's default stdout logger from leaking signed headers."""

    def log(self, _level, _message) -> None:
        pass


_SILENT_SDK_LOGGER = _SilentSdkLogger()


class JDCloudProvider(CatalogProvider, CloudProvider):
    cloud_type = CloudType.JDCLOUD
    REGION_CATALOGUE_URL = (
        "https://docs.jdcloud.com/cn/virtual-machines/"
        "regions-and-availabilityzones"
    )
    REGION_CODE_RE = re.compile(r"\bcn-[a-z]+-[0-9]+\b")

    @staticmethod
    def _oss_not_available(exc: Exception) -> bool:
        message = str(exc).lower()
        return "403" in message and "user does not open oss storage service on oss console" in message

    def _format_error(self, exc: Exception) -> str:
        if self._oss_not_available(exc):
            return "OSS 未开通或开通尚不足 10 分钟（京东云 403）"
        return super()._format_error(exc)

    def discover_regions(self) -> List[str]:
        """Read the complete China-site CVM catalogue published by JD Cloud.

        VM's undocumented signed ``/v1/regions`` route is rejected by the
        production gateway. The official CVM region document is public and is
        the catalogue the vendor asks users to follow, so it is refreshed at
        runtime and every listed region is scanned with the account's AK/SK.
        """
        url = str(
            self.provider_config.get("region_catalogue_url")
            or self.REGION_CATALOGUE_URL
        ).strip()
        response = httpx.get(url, timeout=20, follow_redirects=True)
        response.raise_for_status()
        regions = self.REGION_CODE_RE.findall(response.text)
        if not regions:
            raise RuntimeError("京东云官方云主机区域目录格式异常，未解析到任何资源区")
        return list(dict.fromkeys(regions))

    def _is_skippable_region_error(self, region: str, exc: Exception) -> bool:
        # Skipped scopes remain incomplete and preserve historical inventory.
        message = str(exc).lower()
        return (
            ("400" in message and "invalid regionid" in message)
            or self._oss_not_available(exc)
        )

    def _credential(self):
        return Credential(self.access_key.strip(), self.secret_key.strip())

    def _client(self, client_class):
        """Create an SDK client without the SDK's credential-revealing logger."""
        return client_class(self._credential(), logger=_SILENT_SDK_LOGGER)

    def _billing(self):
        if not _SDK_OK:
            raise RuntimeError(f"京东云 SDK 未安装: {_SDK_ERR}")
        return self._client(BillingClient)

    def _bill_rows(self, start, end):
        client = self._billing()
        pages = BillPages(1000)
        while not pages.done:
            params = DescribeBillSummarysParameters(
                "cn-north-1", start.strftime("%Y-%m-%d %H:%M:%S"), end.strftime("%Y-%m-%d %H:%M:%S"),
            )
            params.setPageIndex(pages.number)
            params.setPageSize(pages.size)
            data = as_dict(self._send(client, DescribeBillSummarysRequest(params)))
            rows = value(data, "result", "billSummarys")
            pagination = as_dict(data.get("pagination"))
            pages.advance(rows, value(pagination, "numberRecords", "number_records"))
            yield rows

    @staticmethod
    def _cost_amount(value: object) -> float:
        try:
            return float(Decimal(str(value or "0")))
        except (InvalidOperation, TypeError, ValueError):
            return 0.0

    def get_monthly_cost(self) -> CostResult:
        """Aggregate every current-month JD Cloud bill summary by product."""
        if not _SDK_OK:
            return CostResult(supported=False, message=f"京东云 SDK 未安装: {_SDK_ERR}")
        now = datetime.now()
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        items_by_product: dict[str, float] = {}
        try:
            for rows in self._bill_rows(start, now):
                for native in rows:
                    row = as_dict(native)
                    name = (
                        value(row, "serviceCodeName", "appCodeName", "serviceCode", "appCode")
                        or "未分类产品"
                    )
                    amount = self._cost_amount(value(row, "realTotalFee", "real_total_fee"))
                    items_by_product[str(name)] = items_by_product.get(str(name), 0.0) + amount
            items = [CostItem(name=name, amount=amount) for name, amount in items_by_product.items()]
            return CostResult(
                supported=True,
                currency="CNY",
                total=sum(item.amount for item in items),
                items=items,
            )
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if any(token in message.lower() for token in ("forbidden", "permission", "unauthorized")):
                message = f"无京东云账单读取权限: {message}"
            return CostResult(supported=False, message=message)

    def get_cost_line_items(self, billing_cycle: str) -> CostLineItemsResult:
        """Normalize JD Cloud bill summaries, preserving the native resource ID."""
        if not _SDK_OK:
            return CostLineItemsResult(supported=False, message=f"京东云 SDK 未安装: {_SDK_ERR}")
        try:
            start = datetime.strptime(f"{billing_cycle}-01 00:00:00", "%Y-%m-%d %H:%M:%S")
            now = datetime.now()
            if start.year == now.year and start.month == now.month:
                end = now
            else:
                from calendar import monthrange
                end = start.replace(day=monthrange(start.year, start.month)[1], hour=23, minute=59, second=59)
            items = []
            for rows in self._bill_rows(start, end):
                for native in rows:
                    row = as_dict(native)
                    resource_id = value(row, "resourceId", "resource_id")
                    provider_bill_id = "-".join(str(value(row, key, default="") or "") for key in ("resourceId", "billTime", "startTime", "formula"))
                    if not provider_bill_id.strip("-"):
                        raise ValueError("京东云账单缺少明细标识")
                    payable = self._cost_amount(value(row, "realTotalFee", "real_total_fee"))
                    items.append(CostLineItem(
                        provider_bill_id=provider_bill_id,
                        resource_identifier=resource_id,
                        product_name=str(value(row, "serviceCodeName", "appCodeName", "serviceCode") or "未分类产品"),
                        amount=payable,
                        payable_amount=payable,
                        paid_amount=self._cost_amount(value(row, "cashPayFee", "cash_pay_fee")) + self._cost_amount(value(row, "balancePayFee", "balance_pay_fee")),
                        discount_amount=self._cost_amount(value(row, "discountFee", "discount_fee")),
                        billing_date=value(row, "billTime"),
                        region=value(row, "region"),
                        raw_data=row,
                    ))
            return CostLineItemsResult(supported=True, items=items, complete=True)
        except Exception as exc:  # noqa: BLE001
            return CostLineItemsResult(supported=False, failed=True, message=str(exc))

    @staticmethod
    def _network_cidrs(row: dict, *, include_subnets: bool = False) -> str | None:
        cidrs = [row.get("addressPrefix"), row.get("ipv6AddressPrefix")]
        if include_subnets:
            for subnet in row.get("subnets") or []:
                subnet = as_dict(subnet)
                cidrs.extend([
                    subnet.get("addressPrefix"),
                    subnet.get("ipv6AddressPrefix"),
                ])
        return join_ips(cidrs)

    def _instances(self, region: str, page_size: int = 100):
        if not _SDK_OK:
            raise RuntimeError(f"京东云 SDK 未安装: {_SDK_ERR}")
        params = DescribeInstancesParameters(region)
        params.setPageNumber(1)
        params.setPageSize(page_size)
        response = self._client(VmClient).send(
            DescribeInstancesRequest(params)
        )
        if response.error:
            raise RuntimeError(f"{response.error.code}: {response.error.message}")
        return response

    def test_connection(self) -> ConnectionTestResult:
        if not _SDK_OK:
            return ConnectionTestResult(False, f"京东云 SDK 未安装: {_SDK_ERR}")
        start = time.monotonic()
        try:
            self._instances(self.regions[0], 10)
            return ConnectionTestResult(True, "连接成功", int((time.monotonic() - start) * 1000))
        except Exception as exc:  # noqa: BLE001
            return ConnectionTestResult(False, f"连接失败: {exc}")

    def get_ecs(self) -> List[NormalizedResource]:
        def scan_vm(region: str):
            rows = self._paginated(region, self._client(VmClient), DescribeInstancesParameters, DescribeInstancesRequest, "instances")
            out = []
            for row in rows:
                public_ip = value(row, "elastic_ip_address", "elasticIpAddress", default=[])
                private_ip = value(row, "private_ip_address", "privateIpAddress", "privateIpAddresses", default=[])
                out.append(NormalizedResource(
                    resource_type=ResourceType.ECS, instance_id=value(row, "instance_id", "instanceId"),
                    instance_name=value(row, "instance_name", "instanceName", "name"), region=region, zone=value(row, "az"),
                    status=normalize_status(value(row, "status")),
                    public_ip=join_ips(public_ip if isinstance(public_ip, (list, tuple, set)) else [public_ip]),
                    private_ip=join_ips(private_ip if isinstance(private_ip, (list, tuple, set)) else [private_ip]),
                    tags=to_tag_dict(value(row, "tags")), raw_data=row,
                    created_time=parse_datetime(value(row, "launch_time", "launchTime", "createdTime")),
                ))
            return out

        def scan_lavm(region: str):
            rows = self._paginated(
                region,
                self._client(LavmClient),
                LavmDescribeInstancesParameters,
                LavmDescribeInstancesRequest,
                "instances",
            )
            out = []
            for row in rows:
                raw_data = dict(row)
                raw_data["resourceProduct"] = "lavm"
                out.append(NormalizedResource(
                    resource_type=ResourceType.ECS,
                    instance_id=value(row, "instanceId", "instance_id"),
                    instance_name=value(row, "instanceName", "instance_name"),
                    region=str(value(row, "regionId", "region_id") or region),
                    status=normalize_status(value(row, "status", "businessStatus")),
                    public_ip=value(row, "publicIpAddress", "public_ip_address"),
                    private_ip=value(row, "innerIpAddress", "inner_ip_address"),
                    raw_data=raw_data,
                    created_time=parse_datetime(value(row, "createdTime", "created_time")),
                ))
            return out

        return (
            self._scan_regions(self.regions, scan_vm)
            + self._scan_regions(self.regions, scan_lavm)
        )

    def _vpc_send(self, request):
        response = self._client(VpcClient).send(request)
        if response.error:
            raise RuntimeError(f"{response.error.code}: {response.error.message}")
        return response.result or {}

    def _send(self, client, request):
        response = client.send(request)
        if response.error:
            raise RuntimeError(f"{response.error.code}: {response.error.message}")
        return response.result or {}

    def _paginated(self, region: str, client, parameters_cls, request_cls, row_key: str) -> list[dict]:
        """Fetch every page from JDCloud's generated list APIs."""
        page, page_size, rows = 1, 100, []
        previous = None
        expected_total = None
        while page <= 1000:
            params = parameters_cls(region)
            params.setPageNumber(page)
            params.setPageSize(page_size)
            result = as_dict(self._send(client, request_cls(params)))
            batch = value(result, row_key)
            total = value(result, "totalCount", "total_count")
            if batch is None and str(total) == "0":
                batch = []
            if not isinstance(batch, list):
                raise ValueError(f"京东云响应缺少 {row_key} 列表")
            if batch and batch == previous:
                raise ValueError(f"京东云 {row_key} 重复返回同一页")
            rows.extend(as_dict(item) for item in batch)
            if total is not None:
                total = int(total)
                if expected_total is not None and total != expected_total:
                    raise ValueError(f"京东云 {row_key} 分页期间总数变化")
                expected_total = total
            if expected_total is not None:
                if len(rows) == expected_total:
                    return rows
                if not batch or len(rows) > expected_total:
                    raise ValueError(f"京东云 {row_key} 返回条数与总数不一致")
            elif len(batch) < page_size:
                return rows
            previous = batch
            page += 1
        raise RuntimeError(f"京东云 {row_key} 超过分页上限")

    def get_vpc(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paginated(region, self._client(VpcClient), DescribeVpcsParameters, DescribeVpcsRequest, "vpcs")
            return [NormalizedResource(
                resource_type=ResourceType.VPC, instance_id=row.get("vpcId"),
                instance_name=row.get("vpcName") or row.get("vpcId"), region=region,
                status="Available", private_ip=self._network_cidrs(row, include_subnets=True),
                tags=to_tag_dict(row.get("tags")), raw_data=row,
                created_time=parse_datetime(row.get("createdTime")),
            ) for row in rows if row.get("vpcId")]
        return self._scan_regions(self.regions, scan)

    def get_security_group(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paginated(region, self._client(VpcClient), DescribeNetworkSecurityGroupsParameters, DescribeNetworkSecurityGroupsRequest, "networkSecurityGroups")
            return [NormalizedResource(
                resource_type=ResourceType.SECURITY_GROUP, instance_id=row.get("networkSecurityGroupId"),
                instance_name=row.get("networkSecurityGroupName") or row.get("networkSecurityGroupId"),
                region=region, status="Available", raw_data=row,
                created_time=parse_datetime(row.get("createdTime")),
            ) for row in rows if row.get("networkSecurityGroupId")]
        return self._scan_regions(self.regions, scan)

    def get_subnet(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paginated(region, self._client(VpcClient), DescribeSubnetsParameters, DescribeSubnetsRequest, "subnets")
            return [NormalizedResource(
                resource_type=ResourceType.SUBNET, instance_id=row.get("subnetId"),
                instance_name=row.get("subnetName") or row.get("subnetId"), region=region,
                zone=row.get("az"), status="Available", private_ip=self._network_cidrs(row),
                tags=to_tag_dict(row.get("tags")), raw_data=row,
                created_time=parse_datetime(row.get("createdTime")),
            ) for row in rows if row.get("subnetId")]
        return self._scan_regions(self.regions, scan)

    def get_rds(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paginated(region, self._client(RdsClient), RdsDescribeInstancesParameters, RdsDescribeInstancesRequest, "instances")
            return [NormalizedResource(
                resource_type=ResourceType.RDS, instance_id=value(row, "instanceId", "instance_id"),
                instance_name=value(row, "instanceName", "instance_name"), region=region,
                zone=value(row, "az", "azId"), status=normalize_status(value(row, "instanceStatus", "status")),
                public_ip=join_ips(value(row, "publicIp", "publicIpAddress", default=[])),
                private_ip=join_ips(value(row, "privateIp", "privateIpAddress", "internalDomainName", default=[])),
                tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "createdTime")),
            ) for row in rows if value(row, "instanceId", "instance_id")]
        return self._scan_regions(self.regions, scan)

    def get_redis(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paginated(region, self._client(RedisClient), DescribeCacheInstancesParameters, DescribeCacheInstancesRequest, "cacheInstances")
            return [NormalizedResource(
                resource_type=ResourceType.REDIS, instance_id=value(row, "cacheInstanceId", "instanceId"),
                instance_name=value(row, "cacheInstanceName", "instanceName"), region=region,
                zone=value(row, "az", "azId"), status=normalize_status(value(row, "cacheInstanceStatus", "status")),
                public_ip=join_ips(value(row, "publicIp", "publicIpAddress", default=[])),
                private_ip=join_ips(value(row, "privateIp", "privateIpAddress", "internalDomainName", default=[])),
                tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "createdTime")),
            ) for row in rows if value(row, "cacheInstanceId", "instanceId")]
        return self._scan_regions(self.regions, scan)

    def get_disk(self) -> List[NormalizedResource]:
        def scan_disk(region: str):
            rows = self._paginated(region, self._client(DiskClient), DescribeDisksParameters, DescribeDisksRequest, "disks")
            return [NormalizedResource(
                resource_type=ResourceType.DISK, instance_id=value(row, "diskId", "id"),
                instance_name=value(row, "name", "diskName"), region=region, zone=value(row, "az"),
                status=normalize_status(value(row, "status")), tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "createdTime")),
            ) for row in rows if value(row, "diskId", "id")]

        def scan_lavm_disk(region: str):
            rows = self._paginated(
                region,
                self._client(LavmClient),
                LavmDescribeDisksParameters,
                LavmDescribeDisksRequest,
                "disks",
            )
            out = []
            for row in rows:
                raw_data = dict(row)
                raw_data["resourceProduct"] = "lavm"
                out.append(NormalizedResource(
                    resource_type=ResourceType.DISK,
                    instance_id=value(row, "diskId", "disk_id"),
                    instance_name=value(row, "diskName", "disk_name", "diskId", "disk_id"),
                    region=str(value(row, "regionId", "region_id") or region),
                    status=normalize_status(value(row, "status")),
                    raw_data=raw_data,
                    created_time=parse_datetime(value(row, "createdTime", "created_time")),
                ))
            return out

        return (
            self._scan_regions(self.regions, scan_disk)
            + self._scan_regions(self.regions, scan_lavm_disk)
        )

    def get_lb(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paginated(region, self._client(LbClient), DescribeLoadBalancersParameters, DescribeLoadBalancersRequest, "loadBalancers")
            return [NormalizedResource(
                resource_type=ResourceType.LB, instance_id=value(row, "loadBalancerId", "id"),
                instance_name=value(row, "loadBalancerName", "name"), region=region,
                status=normalize_status(value(row, "status", "loadBalancerStatus")),
                public_ip=join_ips(value(row, "elasticIpAddresses", "elasticIpAddress", default=[])),
                private_ip=join_ips(value(row, "privateIpAddresses", "privateIpAddress", default=[])),
                tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "createdTime")),
            ) for row in rows if value(row, "loadBalancerId", "id")]
        return self._scan_regions(self.regions, scan)

    def get_oss(self) -> List[NormalizedResource]:
        def scan(region: str):
            result = as_dict(self._send(self._client(OssClient), ListBucketsRequest(ListBucketsParameters(region))))
            rows = value(result, "buckets", "bucketList", default=[]) or []
            return [NormalizedResource(
                resource_type=ResourceType.OSS, instance_id=value(as_dict(row), "name"),
                instance_name=value(as_dict(row), "name"), region=region, status="Available",
                raw_data=as_dict(row), created_time=parse_datetime(value(as_dict(row), "creationDate", "creation_date")),
            ) for row in rows if value(as_dict(row), "name")]
        return self._scan_regions(self.regions, scan)

    def get_k8s(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paginated(region, self._client(KubernetesClient), DescribeClustersParameters, DescribeClustersRequest, "clusters")
            return [NormalizedResource(
                resource_type=ResourceType.K8S, instance_id=value(row, "clusterId", "id"),
                instance_name=value(row, "name"), region=region, zone=join_ips(value(row, "azs", default=[])),
                status=normalize_status(value(row, "clusterState", "status")),
                public_ip=value(row, "endpoint"), private_ip=value(row, "privateEndpoint"), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "createdTime")),
            ) for row in rows if value(row, "clusterId", "id")]
        return self._scan_regions(self.regions, scan)

    def get_eip(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows = self._paginated(region, self._client(VpcClient), DescribeElasticIpsParameters, DescribeElasticIpsRequest, "elasticIps")
            return [NormalizedResource(
                resource_type=ResourceType.EIP, instance_id=value(row, "elasticIpId", "id"),
                instance_name=value(row, "elasticIpName", "name") or value(row, "elasticIpAddress"),
                region=region, zone=value(row, "az"), status=normalize_status(value(row, "status")),
                public_ip=value(row, "elasticIpAddress", "ipAddress"), tags=to_tag_dict(value(row, "tags")),
                raw_data=row, created_time=parse_datetime(value(row, "createdTime", "createTime")),
            ) for row in rows if value(row, "elasticIpId", "id")]
        return self._scan_regions(self.regions, scan)

    def get_snapshot(self) -> List[NormalizedResource]:
        def scan(region: str):
            client, rows, seen = self._client(DiskClient), [], set()
            for source in ("private", "shared", "others"):
                page = 1
                while True:
                    params = DescribeSnapshotsParameters(region)
                    params.setPageNumber(page)
                    params.setPageSize(100)
                    params.setSnapshotSource(source)
                    result = as_dict(self._send(client, DescribeSnapshotsRequest(params)))
                    batch = value(result, "snapshots", default=[]) or []
                    for native in batch:
                        row = as_dict(native)
                        rid = value(row, "snapshotId", "id")
                        if rid and rid not in seen:
                            seen.add(rid)
                            rows.append(row)
                    if len(batch) < 100:
                        break
                    page += 1
            return [NormalizedResource(
                resource_type=ResourceType.SNAPSHOT, instance_id=value(row, "snapshotId", "id"),
                instance_name=value(row, "name", "snapshotName"), region=region, zone=value(row, "az"),
                status=normalize_status(value(row, "status")), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "createdTime")),
            ) for row in rows]
        return self._scan_regions(self.regions, scan)

    def get_image(self) -> List[NormalizedResource]:
        def scan(region: str):
            client, rows, seen = self._client(VmClient), [], set()
            for source in ("private", "shared"):
                page = 1
                while True:
                    params = DescribeImagesParameters(region)
                    params.setImageSource(source)
                    params.setPageNumber(page)
                    params.setPageSize(100)
                    result = as_dict(self._send(client, DescribeImagesRequest(params)))
                    batch = value(result, "images", default=[]) or []
                    for native in batch:
                        row = as_dict(native)
                        rid = value(row, "imageId", "id")
                        if rid and rid not in seen:
                            seen.add(rid)
                            row["normalized_image_scope"] = source
                            rows.append(row)
                    if len(batch) < 100:
                        break
                    page += 1
            return [NormalizedResource(
                resource_type=ResourceType.IMAGE, instance_id=value(row, "imageId", "id"),
                instance_name=value(row, "name", "imageName"), region=region,
                status=normalize_status(value(row, "status")), tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "createdTime")),
            ) for row in rows]
        return self._scan_regions(self.regions, scan)

    def get_dns(self) -> List[NormalizedResource]:
        region = self.regions[0]
        client, rows, page, page_size = self._client(DomainserviceClient), [], 1, 10
        while True:
            result = as_dict(self._send(client, DescribeDomainsRequest(DescribeDomainsParameters(region, page, page_size))))
            batch = value(result, "dataList", "domains", default=[]) or []
            rows.extend(as_dict(item) for item in batch)
            total = value(result, "totalCount")
            if len(batch) < page_size or (total is not None and len(rows) >= int(total)):
                break
            page += 1
        return [NormalizedResource(
            resource_type=ResourceType.DNS, instance_id=str(value(row, "id", "domainId", "domainName")),
            instance_name=value(row, "domainName", "name"), region="global",
            status=normalize_status(value(row, "status")), raw_data=row,
            created_time=parse_datetime(value(row, "createTime", "createdTime")),
        ) for row in rows if value(row, "id", "domainId", "domainName")]
