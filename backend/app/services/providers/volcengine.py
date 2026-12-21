"""Volcengine resource provider using the official Python SDK."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import List, Optional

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
from app.services.providers.partial import PartialCloudProvider
from app.services.providers.sdk_utils import as_dict, value
from app.services.providers.billing import BillPages
from app.services.providers.status import normalize_status
from app.utils.parsing import join_ips, parse_datetime, to_tag_dict

try:
    from volcenginesdkcore import ApiClient, Configuration
    from volcenginesdkecs import ECSApi, DescribeInstancesRequest, DescribeRegionsRequest
    from volcenginesdkrdsmysql import RDSMYSQLApi, ListDBInstancesRequest
    from volcenginesdkredis import REDISApi, DescribeDBInstancesRequest
    from volcenginesdkclb import CLBApi, DescribeLoadBalancersRequest
    from volcenginesdkvke import VKEApi, ListClustersRequest
    from volcenginesdkvpc import (
        VPCApi,
        DescribeEipAddressesRequest,
        DescribeSecurityGroupsRequest,
        DescribeSubnetsRequest,
        DescribeVpcsRequest,
    )

    _SDK_OK = True
    _SDK_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _SDK_OK = False
    _SDK_ERR = f"{type(exc).__name__}: {exc}"

try:
    from volcenginesdkbilling import BILLINGApi, ListBillOverviewByCategoryRequest, ListBillDetailRequest

    _BILLING_OK = True
    _BILLING_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _BILLING_OK = False
    _BILLING_ERR = f"{type(exc).__name__}: {exc}"

try:
    import tos

    _TOS_OK = True
    _TOS_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _TOS_OK = False
    _TOS_ERR = f"{type(exc).__name__}: {exc}"


_MAX_PAGES = 20
_PAGE_SIZE = 100


class VolcengineProvider(PartialCloudProvider, CloudProvider):
    cloud_type = CloudType.VOLCENGINE

    @staticmethod
    def _api_error(exc: Exception) -> tuple[str | None, str | None, str | None]:
        body = getattr(exc, "body", None)
        if isinstance(body, bytes):
            body = body.decode("utf-8", errors="replace")
        try:
            payload = json.loads(body) if isinstance(body, str) else {}
        except (TypeError, ValueError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        metadata = payload.get("ResponseMetadata") or {}
        error = metadata.get("Error") or {}
        return error.get("Code"), error.get("Message"), metadata.get("Service")

    def _format_error(self, exc: Exception) -> str:
        code, message, service = self._api_error(exc)
        if code == "AccountPrivilegeInsufficient" and service == "rds_mysql":
            return (
                "AccountPrivilegeInsufficient: 火山引擎拒绝 RDS ListDBInstances 查询（账号权限不足）；"
                "请在云控制台核对该账号的 RDS 服务开通状态、账号资质及只读权限，不能据此认定资源为零"
            )
        if code or message:
            return f"{code or 'APIError'}: {message or '请求失败'}"
        return str(exc).split("HTTP response headers:", 1)[0].strip()

    def _is_skippable_region_error(self, region: str, exc: Exception) -> bool:
        code, _message, service = self._api_error(exc)
        if code != "AccountPrivilegeInsufficient" or service != "rds_mysql":
            return False
        # This error alone does not prove a product/region is unavailable.
        # Never suppress an authentication or permission denial by geography.
        return False

    def _configuration(self, region: str):
        if not _SDK_OK:
            raise RuntimeError(f"Volcengine SDK not available: {_SDK_ERR}")
        config = Configuration()
        config.ak = self.access_key
        config.sk = self.secret_key
        config.region = region
        config.connect_timeout = 10
        config.read_timeout = 25
        return config

    def _ecs(self, region: str):
        return ECSApi(ApiClient(self._configuration(region)))

    def _vpc(self, region: str):
        return VPCApi(ApiClient(self._configuration(region)))

    def _rds(self, region: str):
        return RDSMYSQLApi(ApiClient(self._configuration(region)))

    def _redis(self, region: str):
        return REDISApi(ApiClient(self._configuration(region)))

    def _clb(self, region: str):
        return CLBApi(ApiClient(self._configuration(region)))

    def _vke(self, region: str):
        return VKEApi(ApiClient(self._configuration(region)))

    def _billing(self):
        if not _BILLING_OK:
            raise RuntimeError(f"火山引擎账单 SDK 未安装: {_BILLING_ERR}")
        return BILLINGApi(ApiClient(self._configuration("cn-beijing")))

    @staticmethod
    def _cost_amount(value: object) -> float:
        try:
            return float(Decimal(str(value or "0")))
        except (InvalidOperation, TypeError, ValueError):
            return 0.0

    def get_monthly_cost(self) -> CostResult:
        """Read the official category overview for the current bill cycle."""
        if not _BILLING_OK:
            return CostResult(
                supported=False, message=f"火山引擎账单 SDK 未安装: {_BILLING_ERR}"
            )
        cycle = datetime.now(timezone.utc).strftime("%Y-%m")
        try:
            response = self._billing().list_bill_overview_by_category(
                ListBillOverviewByCategoryRequest(bill_period=cycle)
            )
            items = []
            currency = "CNY"
            rows = value(as_dict(response), "list", "List")
            if not isinstance(rows, list):
                raise ValueError("火山引擎未返回可用的费用列表")
            for native in rows:
                row = as_dict(native)
                items.append(
                    CostItem(
                        name=str(value(row, "bill_category_parent", "BillCategoryParent") or "未分类产品"),
                        # PretaxRealValue is the billed real value after the
                        # platform's discounts, before tax settlement.
                        amount=self._cost_amount(value(row, "pretax_real_value", "PretaxRealValue")),
                    )
                )
                currency = str(value(row, "currency", "Currency") or currency)
            return CostResult(
                supported=True,
                currency=currency,
                total=sum(item.amount for item in items),
                items=items,
            )
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if any(token in message.lower() for token in ("forbidden", "permission", "unauthorized")):
                message = f"无火山引擎账单读取权限: {message}"
            return CostResult(supported=False, message=message)

    def get_cost_line_items(self, billing_cycle: str) -> CostLineItemsResult:
        if not _BILLING_OK:
            return CostLineItemsResult(supported=False, message=f"火山引擎账单 SDK 未安装: {_BILLING_ERR}")
        try:
            api, items = self._billing(), []
            pages = BillPages(100)
            while not pages.done:
                data = as_dict(api.list_bill_detail(ListBillDetailRequest(
                    bill_period=billing_cycle, limit=pages.size, offset=pages.offset, need_record_num=1,
                )))
                rows = value(data, "list", "List")
                pages.advance(rows, value(data, "total", "Total"))
                for native in rows:
                    row = as_dict(native); resource_id = value(row, "instance_no", "InstanceNo")
                    bill_id = "-".join(str(value(row, key, default="") or "") for key in ("bill_no", "BillNo", "instance_no", "expense_date", "ExpenseDate"))
                    if not bill_id.strip("-"):
                        raise ValueError("火山引擎账单缺少明细标识")
                    amount = self._cost_amount(value(row, "pretax_real_value", "PretaxRealValue", "real_value", "RealValue"))
                    items.append(CostLineItem(provider_bill_id=bill_id, resource_identifier=resource_id, product_name=str(value(row, "product_name", "ProductName", "product", "Product") or "未分类产品"), amount=amount, payable_amount=amount, billing_date=value(row, "expense_date", "ExpenseDate"), region=value(row, "region", "Region"), currency=str(value(row, "currency", "Currency") or "CNY"), raw_data=row))
            return CostLineItemsResult(supported=True, items=items, complete=True)
        except Exception as exc:  # noqa: BLE001
            return CostLineItemsResult(supported=False, failed=True, message=str(exc))

    def _tos(self, region: str):
        if not _TOS_OK:
            raise RuntimeError(f"火山引擎 TOS SDK 未安装: {_TOS_ERR}")
        return tos.TosClientV2(
            self.access_key,
            self.secret_key,
            f"tos-{region}.volces.com",
            region,
        )

    def discover_regions(self) -> List[str]:
        """Return the complete region catalogue visible to this China-site account."""
        response = self._ecs("cn-beijing").describe_regions(DescribeRegionsRequest())
        data = as_dict(response)
        rows = value(data, "regions", "Regions", default=[]) or []
        self._region_names = {
            str(value(as_dict(row), 'region_id', 'RegionId')):
                str(value(as_dict(row), 'region_name', 'RegionName') or value(as_dict(row), 'region_id', 'RegionId'))
            for row in rows if value(as_dict(row), 'region_id', 'RegionId')
        }
        return [
            value(as_dict(row), "region_id", "RegionId")
            for row in rows
            if value(as_dict(row), "region_id", "RegionId")
        ]

    def test_connection(self) -> ConnectionTestResult:
        if not _SDK_OK:
            return ConnectionTestResult(False, f"火山引擎 SDK 未安装: {_SDK_ERR}")
        start = time.monotonic()
        try:
            self._ecs("cn-beijing").describe_regions(DescribeRegionsRequest())
            return ConnectionTestResult(
                True, "连接成功", latency_ms=int((time.monotonic() - start) * 1000)
            )
        except Exception as exc:  # noqa: BLE001
            return ConnectionTestResult(False, f"连接失败: {exc}")

    @staticmethod
    def _addresses(row: dict) -> tuple[str | None, str | None]:
        public = []
        eip = as_dict(value(row, "eip_address", "EipAddress", default={}))
        address = value(eip, "ip_address", "eip_address", "IpAddress", "EipAddress")
        if address:
            public.append(address)
        private = []
        for interface in value(row, "network_interfaces", "NetworkInterfaces", default=[]) or []:
            nic = as_dict(interface)
            private.extend(
                value(nic, "private_ip_addresses", "PrivateIpAddresses", default=[]) or []
            )
            primary = value(nic, "primary_ip_address", "PrimaryIpAddress")
            if primary:
                private.append(primary)
        return join_ips(public), join_ips(private)

    def get_ecs(self) -> List[NormalizedResource]:
        def scan(region: str):
            out = []
            token = None
            for _ in self._inventory_pages(region, range(20)):
                response = self._ecs(region).describe_instances(
                    DescribeInstancesRequest(max_results=100, next_token=token)
                )
                data = as_dict(response)
                for native in value(data, "instances", "Instances", default=[]) or []:
                    row = as_dict(native)
                    public_ip, private_ip = self._addresses(row)
                    placement = as_dict(value(row, "placement", "Placement", default={}))
                    out.append(NormalizedResource(
                        resource_type=ResourceType.ECS,
                        instance_id=value(row, "instance_id", "InstanceId"),
                        instance_name=value(row, "instance_name", "InstanceName"),
                        region=region,
                        zone=value(row, "zone_id", "ZoneId") or value(placement, "zone_id", "ZoneId"),
                        status=normalize_status(value(row, "status", "Status")),
                        public_ip=public_ip,
                        private_ip=private_ip,
                        tags=to_tag_dict(value(row, "tags", "Tags")),
                        raw_data=row,
                        created_time=parse_datetime(value(row, "created_at", "CreatedAt")),
                    ))
                token = value(data, "next_token", "NextToken")
                if not token:
                    break
            return out
        return self._scan_regions(self.regions, scan)

    def get_rds(self) -> List[NormalizedResource]:
        def scan(region: str):
            out = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                response = self._rds(region).list_db_instances(
                    ListDBInstancesRequest(region=region, limit=_PAGE_SIZE, offset=page * _PAGE_SIZE)
                )
                rows = value(as_dict(response), "datas", "Datas", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    instance_id = value(row, "instance_id", "InstanceId")
                    out.append(NormalizedResource(
                        resource_type=ResourceType.RDS,
                        instance_id=instance_id,
                        instance_name=value(row, "instance_name", "InstanceName") or instance_id,
                        region=value(row, "region", "Region") or region,
                        zone=value(row, "zone", "Zone"),
                        status=normalize_status(value(row, "instance_status", "InstanceStatus")),
                        tags=None,
                        raw_data=row,
                        created_time=parse_datetime(value(row, "create_time", "CreateTime")),
                    ))
                if len(rows) < _PAGE_SIZE:
                    break
            return out

        return self._scan_regions(self.regions, scan)

    def get_redis(self) -> List[NormalizedResource]:
        def scan(region: str):
            out = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                response = self._redis(region).describe_db_instances(
                    DescribeDBInstancesRequest(
                        region_id=region, page_number=page, page_size=_PAGE_SIZE
                    )
                )
                rows = value(as_dict(response), "instances", "Instances", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    instance_id = value(row, "instance_id", "InstanceId")
                    out.append(NormalizedResource(
                        resource_type=ResourceType.REDIS,
                        instance_id=instance_id,
                        instance_name=value(row, "instance_name", "InstanceName") or instance_id,
                        region=value(row, "region_id", "RegionId") or region,
                        zone=join_ips(value(row, "zone_ids", "ZoneIds", default=[])),
                        status=normalize_status(value(row, "status", "Status")),
                        public_ip=value(row, "vip", "Vip"),
                        private_ip=value(row, "private_address", "PrivateAddress"),
                        tags=to_tag_dict(value(row, "tags", "Tags")),
                        raw_data=row,
                        created_time=parse_datetime(value(row, "create_time", "CreateTime")),
                    ))
                if len(rows) < _PAGE_SIZE:
                    break
            return out

        return self._scan_regions(self.regions, scan)

    def get_lb(self) -> List[NormalizedResource]:
        def scan(region: str):
            out = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                response = self._clb(region).describe_load_balancers(
                    DescribeLoadBalancersRequest(page_number=page, page_size=_PAGE_SIZE)
                )
                rows = value(as_dict(response), "load_balancers", "LoadBalancers", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    instance_id = value(row, "load_balancer_id", "LoadBalancerId")
                    eni_addresses = value(row, "eni_addresses", "EniAddresses", default=[]) or []
                    private_ips = [
                        value(as_dict(address), "eni_address", "EniAddress", "address", "Address")
                        for address in eni_addresses
                    ]
                    out.append(NormalizedResource(
                        resource_type=ResourceType.LB,
                        instance_id=instance_id,
                        instance_name=value(row, "load_balancer_name", "LoadBalancerName") or instance_id,
                        region=region,
                        zone=value(row, "master_zone_id", "MasterZoneId"),
                        status=normalize_status(value(row, "status", "Status", "business_status", "BusinessStatus")),
                        public_ip=value(row, "eip_address", "EipAddress"),
                        private_ip=value(row, "eni_address", "EniAddress") or join_ips(private_ips),
                        tags=to_tag_dict(value(row, "tags", "Tags")),
                        raw_data=row,
                        created_time=parse_datetime(value(row, "create_time", "CreateTime")),
                    ))
                if len(rows) < _PAGE_SIZE:
                    break
            return out

        return self._scan_regions(self.regions, scan)

    def get_oss(self) -> List[NormalizedResource]:
        if not _TOS_OK:
            raise RuntimeError(f"火山引擎 TOS SDK 未安装: {_TOS_ERR}")

        # TOS returns the account bucket catalog; query one endpoint and use
        # each bucket's own Location as its CMDB region.
        region = self.regions[0] if self.regions else "cn-beijing"
        response = self._tos(region).list_buckets()
        buckets = getattr(response, "buckets", None)
        if buckets is None:
            buckets = value(as_dict(response), "buckets", "Buckets", default=[])

        out = []
        for native in buckets or []:
            row = as_dict(native)
            name = value(row, "name", "Name")
            if not name:
                continue
            out.append(NormalizedResource(
                resource_type=ResourceType.OSS,
                instance_id=name,
                instance_name=name,
                region=value(row, "location", "Location"),
                status="Available",
                tags=None,
                raw_data=row,
                created_time=parse_datetime(value(row, "creation_date", "CreationDate")),
            ))
        return out

    def get_k8s(self) -> List[NormalizedResource]:
        def scan(region: str):
            out = []
            for page in self._inventory_pages(region, range(1, _MAX_PAGES + 1)):
                response = self._vke(region).list_clusters(
                    ListClustersRequest(page_number=page, page_size=_PAGE_SIZE)
                )
                rows = value(as_dict(response), "items", "Items", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    status = as_dict(value(row, "status", "Status", default={}))
                    cluster_id = value(row, "id", "Id")
                    out.append(NormalizedResource(
                        resource_type=ResourceType.K8S,
                        instance_id=cluster_id,
                        instance_name=value(row, "name", "Name") or cluster_id,
                        region=region,
                        status=normalize_status(value(status, "phase", "Phase")),
                        tags=to_tag_dict(value(row, "tags", "Tags")),
                        raw_data=row,
                        created_time=parse_datetime(value(row, "create_time", "CreateTime")),
                    ))
                if len(rows) < _PAGE_SIZE:
                    break
            return out

        return self._scan_regions(self.regions, scan)

    def _collect_vpc_family(self, resource_type: ResourceType, request_cls, method: str, rows_key: str):
        def scan(region: str):
            out = []
            token = None
            for _ in self._inventory_pages(region, range(20)):
                response = getattr(self._vpc(region), method)(
                    request_cls(max_results=100, next_token=token)
                )
                data = as_dict(response)
                for native in value(data, rows_key, default=[]) or []:
                    row = as_dict(native)
                    if resource_type == ResourceType.VPC:
                        rid = value(row, "vpc_id", "VpcId")
                        name = value(row, "vpc_name", "VpcName") or rid
                        public_ip = private_ip = None
                    elif resource_type == ResourceType.EIP:
                        rid = value(row, "allocation_id", "AllocationId")
                        name = value(row, "name", "Name") or value(row, "eip_address", "EipAddress")
                        public_ip = value(row, "eip_address", "EipAddress")
                        private_ip = None
                    elif resource_type == ResourceType.SUBNET:
                        rid = value(row, "subnet_id", "SubnetId")
                        name = value(row, "subnet_name", "SubnetName") or rid
                        public_ip = None
                        private_ip = value(row, "cidr_block", "CidrBlock")
                    else:
                        rid = value(row, "security_group_id", "SecurityGroupId")
                        name = value(row, "security_group_name", "SecurityGroupName") or rid
                        public_ip = private_ip = None
                    out.append(NormalizedResource(
                        resource_type=resource_type, instance_id=rid, instance_name=name,
                        region=region, status=normalize_status(value(row, "status", "Status")),
                        public_ip=public_ip, private_ip=private_ip,
                        tags=to_tag_dict(value(row, "tags", "Tags")), raw_data=row,
                        created_time=parse_datetime(value(row, "creation_time", "CreationTime", "allocation_time", "AllocationTime")),
                    ))
                token = value(data, "next_token", "NextToken")
                if not token:
                    break
            return out
        return self._scan_regions(self.regions, scan)

    def get_vpc(self):
        return self._collect_vpc_family(ResourceType.VPC, DescribeVpcsRequest, "describe_vpcs", "vpcs")

    def get_eip(self):
        return self._collect_vpc_family(ResourceType.EIP, DescribeEipAddressesRequest, "describe_eip_addresses", "eip_addresses")

    def get_security_group(self):
        return self._collect_vpc_family(ResourceType.SECURITY_GROUP, DescribeSecurityGroupsRequest, "describe_security_groups", "security_groups")

    def get_subnet(self):
        return self._collect_vpc_family(ResourceType.SUBNET, DescribeSubnetsRequest, "describe_subnets", "subnets")
