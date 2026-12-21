"""Huawei Cloud provider using the official Huawei Cloud Python SDK."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import List, Optional

from app.models.enums import CloudType, ResourceType
from app.services.providers.base import (
    CloudProvider,
    CollectResult,
    ConnectionTestResult,
    CostItem,
    CostLineItem,
    CostLineItemsResult,
    CostResult,
    NormalizedResource,
    ResourceMetricSample,
    ResourceMetricsResult,
)
from app.services.providers.partial import PartialCloudProvider
from app.services.providers.inventory_api import huawei_get
from app.services.providers.sdk_utils import as_dict, value
from app.services.providers.billing import BillPages
from app.services.providers.status import normalize_status
from app.utils.parsing import join_ips, parse_datetime, to_tag_dict

try:
    from huaweicloudsdkcore.auth.credentials import BasicCredentials
    from huaweicloudsdkcore.auth.credentials import GlobalCredentials
    from huaweicloudsdkecs.v2 import EcsClient, ListServersDetailsRequest
    from huaweicloudsdkecs.v2.region.ecs_region import EcsRegion
    from huaweicloudsdkrds.v3 import RdsClient, ListInstancesRequest as ListRdsInstancesRequest
    from huaweicloudsdkrds.v3.region.rds_region import RdsRegion
    from huaweicloudsdkdcs.v2 import DcsClient, ListInstancesRequest as ListDcsInstancesRequest
    from huaweicloudsdkdcs.v2.region.dcs_region import DcsRegion
    from huaweicloudsdkelb.v3 import ElbClient, ListLoadBalancersRequest
    from huaweicloudsdkelb.v3.region.elb_region import ElbRegion
    from huaweicloudsdkeip.v3 import EipClient, ListPublicipsRequest
    from huaweicloudsdkeip.v3.region.eip_region import EipRegion
    from huaweicloudsdkcce.v3 import CceClient, ListClustersRequest
    from huaweicloudsdkcce.v3.region.cce_region import CceRegion
    from huaweicloudsdkvpc.v2 import (
        ListSecurityGroupsRequest,
        ListSubnetsRequest,
        ListVpcsRequest,
        VpcClient,
    )
    from huaweicloudsdkvpc.v2.region.vpc_region import VpcRegion
    from huaweicloudsdkiam.v3 import (
        IamClient,
        KeystoneListProjectsRequest,
        KeystoneListRegionsRequest,
    )

    _SDK_OK = True
    _SDK_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _SDK_OK = False
    _SDK_ERR = f"{type(exc).__name__}: {exc}"

try:
    from huaweicloudsdkcore.auth.credentials import GlobalCredentials
    from huaweicloudsdkbssintl.v2 import (
        BssintlClient,
        GroupBy,
        ListCostsReq,
        ListCostsRequest,
        TimeCondition,
    )

    _BILLING_OK = True
    _BILLING_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _BILLING_OK = False
    _BILLING_ERR = f"{type(exc).__name__}: {exc}"

try:
    from obs import ObsClient

    _OBS_OK = True
    _OBS_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _OBS_OK = False
    _OBS_ERR = f"{type(exc).__name__}: {exc}"

try:
    from huaweicloudsdkevs.v2 import EvsClient, ListSnapshotsRequest, ListVolumesRequest
    from huaweicloudsdkevs.v2.region.evs_region import EvsRegion
    from huaweicloudsdkims.v2 import ImsClient, ListImagesRequest
    from huaweicloudsdkims.v2.region.ims_region import ImsRegion

    _STORAGE_SDK_ERROR: str | None = None
except ImportError as exc:
    _STORAGE_SDK_ERROR = str(exc)

try:
    from huaweicloudsdkces.v1 import CesClient, ShowMetricDataRequest
    from huaweicloudsdkces.v1.region.ces_region import CesRegion

    _CES_OK = True
    _CES_ERR: Optional[str] = None
except Exception as exc:  # noqa: BLE001
    _CES_OK = False
    _CES_ERR = f"{type(exc).__name__}: {exc}"


_MAX_PAGES = 20
_PAGE_SIZE = 100
_DCS_CAIRO_ENDPOINT = "https://dcs.af-north-1.myhuaweicloud.com"


class HuaweiProvider(PartialCloudProvider, CloudProvider):
    cloud_type = CloudType.HUAWEI
    # Region discovery is bounded by this account's IAM projects/permissions, so
    # it is account-scoped rather than an authoritative provider-wide catalogue:
    # one account's view must not disable a shared region that still holds
    # another account's active assets.
    region_discovery_is_authoritative = False

    def _iam(self):
        endpoint = str(
            self.provider_config.get("iam_endpoint")
            or "https://iam.myhuaweicloud.com"
        ).strip()
        return (
            IamClient.new_builder()
            .with_credentials(GlobalCredentials(self.access_key, self.secret_key))
            .with_endpoint(endpoint)
            .build()
        )

    def discover_regions(self) -> List[str]:
        """Read the current public-region catalogue from Huawei IAM.

        The China-site IAM endpoint also returns dedicated financial-cloud
        regions such as ``cn-east-201``.  Those regions are not available in
        the public console catalogue and cannot be constructed by the public
        service SDKs, so use the SDK's live public-region metadata as the
        capability boundary instead of maintaining another static list here.
        """
        if not _SDK_OK:
            raise RuntimeError(f"华为云 SDK 未安装: {_SDK_ERR}")
        response = self._iam().keystone_list_regions(KeystoneListRegionsRequest())
        rows = value(as_dict(response), "regions", default=[]) or []
        public_regions = set(EcsRegion.static_fields)
        regions: List[str] = []
        self._region_names = {}
        for native in rows:
            row = as_dict(native)
            region_id = str(value(row, "id", "region_id") or "").strip()
            if region_id in public_regions:
                locales = as_dict(value(row, "locales", default={}) or {})
                self._region_names[region_id] = str(
                    value(locales, "zh_cn", "zh-cn") or region_id
                ).strip()
                regions.append(region_id)
        projects = self._region_project_ids()
        self._unopened_regions = [region for region in regions if region not in projects]
        return [region for region in regions if region in projects]

    def _region_project_ids(self) -> dict[str, str]:
        cached = getattr(self, "_region_project_ids_cache", None)
        if cached is not None:
            return cached
        response = self._iam().keystone_list_projects(
            KeystoneListProjectsRequest(enabled=True, page=1, per_page=5000)
        )
        rows = value(as_dict(response), "projects", default=[]) or []
        self._region_project_ids_cache = {
            str(value(as_dict(native), "name") or "").strip():
            str(value(as_dict(native), "id") or "").strip()
            for native in rows
            if value(as_dict(native), "name") and value(as_dict(native), "id")
        }
        return self._region_project_ids_cache

    def _credentials(self, region: str | None = None):
        if not _SDK_OK:
            raise RuntimeError(f"Huawei SDK not available: {_SDK_ERR}")
        # Huawei project IDs are region-scoped.  Never reuse the legacy
        # provider_config project_id for a full-account scan. Resolve the live
        # region-to-project mapping from IAM using only the account AK/SK.
        project_id = self._region_project_ids().get(region) if region else None
        if region and not project_id:
            name = getattr(self, "_region_names", {}).get(region, region)
            raise RuntimeError(
                f"账号在区域 {region}({name}) 未创建 IAM 项目，"
                "请管理员在华为云控制台开通该区域/服务权限"
            )
        return BasicCredentials(self.access_key, self.secret_key, project_id)

    def _service_regions(self, region_cls, *, extra_regions=()) -> List[str]:
        """Return discovered regions supported by one installed service SDK."""
        supported = set(getattr(region_cls, "static_fields", {}) or {}).union(extra_regions)
        regions = [region for region in self.regions if region in supported]
        for region in self.regions:
            if region not in supported:
                self._region_scan_skips.append((region, '当前产品 SDK 未提供该区域端点，未查询'))
        # Explicit overrides are lifecycle operations and unit-test fixtures;
        # their client call will resolve the one requested project directly.
        if self._regions_override:
            return regions
        projects = self._region_project_ids()
        return [region for region in regions if region in projects]

    def sync_resources(self) -> CollectResult:
        """Unopened projects are scope information, never permission failures."""
        result = super().sync_resources()
        unavailable = getattr(self, '_unopened_regions', [])
        if unavailable:
            names = self.region_names
            result.notices['未开通区域'] = (
                'IAM 区域目录中以下区域未返回已启用项目，未扫描且未认定其资源为零: '
                + ', '.join(f'{region}({names.get(region, region)})' for region in unavailable)
            )
        return result

    def _ecs(self, region: str):
        return (
            EcsClient.new_builder()
            .with_credentials(self._credentials(region))
            .with_region(EcsRegion.value_of(region))
            .build()
        )

    def _vpc(self, region: str):
        return (
            VpcClient.new_builder()
            .with_credentials(self._credentials(region))
            .with_region(VpcRegion.value_of(region))
            .build()
        )

    def _rds(self, region: str):
        return (
            RdsClient.new_builder()
            .with_credentials(self._credentials(region))
            .with_region(RdsRegion.value_of(region))
            .build()
        )

    def _dcs(self, region: str):
        builder = DcsClient.new_builder().with_credentials(self._credentials(region))
        # The current official SDK lists Cairo, but the installed pin predates it.
        if region == "af-north-1" and region not in DcsRegion.static_fields:
            return builder.with_endpoint(_DCS_CAIRO_ENDPOINT).build()
        return builder.with_region(DcsRegion.value_of(region)).build()

    def _evs(self, region: str):
        return EvsClient.new_builder().with_credentials(self._credentials(region)).with_region(EvsRegion.value_of(region)).build()

    def _ims(self, region: str):
        return ImsClient.new_builder().with_credentials(self._credentials(region)).with_region(ImsRegion.value_of(region)).build()

    def _elb(self, region: str):
        return (
            ElbClient.new_builder()
            .with_credentials(self._credentials(region))
            .with_region(ElbRegion.value_of(region))
            .build()
        )

    def _eip(self, region: str):
        return (
            EipClient.new_builder()
            .with_credentials(self._credentials(region))
            .with_region(EipRegion.value_of(region))
            .build()
        )

    def _cce(self, region: str):
        return (
            CceClient.new_builder()
            .with_credentials(self._credentials(region))
            .with_region(CceRegion.value_of(region))
            .build()
        )

    def _obs(self, region: str):
        if not _OBS_OK:
            raise RuntimeError(f"华为云 OBS SDK 未安装: {_OBS_ERR}")
        return ObsClient(
            access_key_id=self.access_key,
            secret_access_key=self.secret_key,
            server=f"obs.{region}.myhuaweicloud.com",
        )

    def _ces(self, region: str):
        if not _CES_OK:
            raise RuntimeError(f"华为云 CES SDK 未安装: {_CES_ERR}")
        return (
            CesClient.new_builder()
            .with_credentials(self._credentials(region))
            .with_region(CesRegion.value_of(region))
            .build()
        )

    def _billing(self):
        if not _BILLING_OK:
            raise RuntimeError(f"华为云账单 SDK 未安装: {_BILLING_ERR}")
        # Billing is a global service, independent of the project-scoped
        # resource APIs. Permit endpoint overrides for sovereign/partner clouds.
        endpoint = str(
            self.provider_config.get("billing_endpoint")
            or "https://bss.myhuaweicloud.com"
        ).strip()
        return (
            BssintlClient.new_builder()
            .with_credentials(GlobalCredentials(self.access_key.strip(), self.secret_key.strip()))
            .with_endpoint(endpoint)
            .build()
        )

    @staticmethod
    def _cost_amount(value: object) -> float:
        try:
            return float(Decimal(str(value or "0")))
        except (InvalidOperation, TypeError, ValueError):
            return 0.0

    def _cost_pages(self, cycle, dimensions):
        client = self._billing()
        pages = BillPages(100)
        while not pages.done:
            response = client.list_costs(ListCostsRequest(
                x_language="zh_cn",
                body=ListCostsReq(
                    time_condition=TimeCondition(time_measure_id=2, begin_time=cycle, end_time=cycle),
                    groupby=[GroupBy(type="dimension", key=key) for key in dimensions],
                    cost_type="ORIGINAL_COST", amount_type="NET_AMOUNT",
                    offset=pages.offset, limit=pages.size,
                ),
            ))
            rows = response.cost_data
            pages.advance(rows, getattr(response, "total_count", None))
            yield rows, str(getattr(response, "currency", None) or "CNY")

    def get_monthly_cost(self) -> CostResult:
        """Return current-month net cost grouped by Huawei cloud service."""
        if not _BILLING_OK:
            return CostResult(
                supported=False, message=f"华为云账单 SDK 未安装: {_BILLING_ERR}"
            )
        cycle = datetime.now(timezone.utc).strftime("%Y-%m")
        try:
            items: list[CostItem] = []
            for rows, currency in self._cost_pages(cycle, ["CLOUD_SERVICE_TYPE"]):
                for row in rows:
                    name = next((d.value for d in row.dimensions or []
                                 if d.key == "CLOUD_SERVICE_TYPE" and d.value), "未分类产品")
                    items.append(CostItem(name=name, amount=self._cost_amount(row.amount_by_costs)))
            total = sum(item.amount for item in items)
            return CostResult(
                supported=True,
                currency=currency,
                total=total,
                items=items,
            )
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if any(token in message.lower() for token in ("forbidden", "unauthorized", "permission")):
                message = f"无华为云费用中心读取权限: {message}"
            return CostResult(supported=False, message=message)

    def get_cost_line_items(self, billing_cycle: str) -> CostLineItemsResult:
        """Return Huawei Cost Center's resource-level monthly aggregates.

        ``ListCosts`` is a grouping API, not a transaction export. Grouping by
        resource, service and region is therefore represented as one documented
        monthly aggregate per tuple, never as synthetic invoice line details.
        """
        if not _BILLING_OK:
            return CostLineItemsResult(supported=False, message=f"华为云账单 SDK 未安装: {_BILLING_ERR}")
        try:
            items: list[CostLineItem] = []
            for rows, currency in self._cost_pages(billing_cycle, ["RESOURCE_ID", "CLOUD_SERVICE_TYPE", "REGION_CODE"]):
                for row in rows:
                    dimensions = {
                        str(getattr(dimension, "key", "") or ""): str(getattr(dimension, "value", "") or "")
                        for dimension in (getattr(row, "dimensions", None) or [])
                    }
                    resource_id = dimensions.get("RESOURCE_ID") or None
                    service = dimensions.get("CLOUD_SERVICE_TYPE") or "未分类产品"
                    region = dimensions.get("REGION_CODE") or None
                    amount = self._cost_amount(getattr(row, "amount_by_costs", None))
                    official_amount = self._cost_amount(getattr(row, "official_amount_by_costs", None))
                    # A resource may have multiple returned Cost periods. The
                    # query is monthly today, but include its period value to
                    # keep the upsert key stable if the API expands results.
                    costs = getattr(row, "costs", None) or [None]
                    for cost_index, cost in enumerate(costs):
                        billing_date = getattr(cost, "time_dimension_value", None) if cost else billing_cycle
                        cost_amount = self._cost_amount(getattr(cost, "amount", None)) if cost else amount
                        bill_id = "|".join((billing_cycle, resource_id or "unattributed", service, region or "global", str(billing_date or cost_index)))
                        items.append(
                            CostLineItem(
                                provider_bill_id=bill_id,
                                resource_identifier=resource_id,
                                product_name=service,
                                amount=cost_amount,
                                payable_amount=official_amount or None,
                                discount_amount=(official_amount - cost_amount) if official_amount else None,
                                billing_date=str(billing_date or billing_cycle),
                                region=region,
                                currency=currency,
                                raw_data={"dimensions": dimensions, "aggregation": "resource_monthly"},
                            )
                        )
            return CostLineItemsResult(supported=True, items=items, complete=True)
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if any(token in message.lower() for token in ("forbidden", "unauthorized", "permission")):
                message = f"无华为云费用中心资源成本读取权限: {message}"
            return CostLineItemsResult(supported=False, failed=True, message=message)

    def get_resource_metrics(
        self,
        *,
        resources: list[dict],
        start_time: datetime,
        end_time: datetime,
    ) -> ResourceMetricsResult:
        """Collect official CES ECS CPU samples at a five-minute grain."""
        if not _CES_OK:
            return ResourceMetricsResult(supported=False, message=f"华为云 CES SDK 未安装: {_CES_ERR}")
        try:
            samples: list[ResourceMetricSample] = []
            clients = {}
            for resource in resources:
                if resource.get("resource_type") != ResourceType.ECS.value or not resource.get("instance_id"):
                    continue
                region = resource.get("region") or self.regions[0]
                client = clients.setdefault(region, self._ces(region))
                response = client.show_metric_data(ShowMetricDataRequest(
                    namespace="SYS.ECS", metric_name="cpu_util",
                    dim_0=f"instance_id,{resource['instance_id']}", filter="average", period=300,
                    _from=int(start_time.timestamp() * 1000), to=int(end_time.timestamp() * 1000),
                ))
                datapoints = getattr(response, "datapoints", None)
                if datapoints is None:
                    datapoints = value(as_dict(response), "datapoints", default=[])
                for point in datapoints or []:
                    row = as_dict(point)
                    timestamp = value(row, "timestamp")
                    metric_value = value(row, "average")
                    if timestamp is None or metric_value is None:
                        continue
                    samples.append(ResourceMetricSample(
                        resource_identifier=resource["instance_id"], metric_name="cpu_utilization",
                        value=self._cost_amount(metric_value),
                        collected_at=datetime.fromtimestamp(float(timestamp) / 1000, tz=timezone.utc),
                        unit=value(row, "unit") or "percent",
                        dimensions={"namespace": "SYS.ECS", "native_metric": "cpu_util", "region": region},
                    ))
            return ResourceMetricsResult(supported=True, items=samples)
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if any(token in message.lower() for token in ("403", "forbidden", "unauthorized", "permission")):
                message = f"无华为云 CES 监控读取权限: {message}"
            return ResourceMetricsResult(supported=False, message=message)

    def test_connection(self) -> ConnectionTestResult:
        if not _SDK_OK:
            return ConnectionTestResult(False, f"华为云 SDK 未安装: {_SDK_ERR}")
        start = time.monotonic()
        try:
            self._ecs(self.regions[0]).list_servers_details(
                ListServersDetailsRequest(limit=1)
            )
            return ConnectionTestResult(
                True, "连接成功", latency_ms=int((time.monotonic() - start) * 1000)
            )
        except Exception as exc:  # noqa: BLE001
            return ConnectionTestResult(False, f"连接失败: {exc}")

    @staticmethod
    def _server_ips(row: dict) -> tuple[str | None, str | None]:
        public, private = [], []
        for addresses in (value(row, "addresses", default={}) or {}).values():
            for native in addresses or []:
                address = as_dict(native)
                ip = value(address, "addr")
                ip_type = value(address, "os_ext_ip_stype", "OS-EXT-IPS:type")
                (public if ip_type == "floating" else private).append(ip)
        access = value(row, "access_i_pv4", "accessIPv4")
        if access:
            public.append(access)
        return join_ips(public), join_ips(private)

    def get_ecs(self) -> List[NormalizedResource]:
        def scan(region: str):
            out, offset = [], 0
            for _ in self._inventory_pages(region, range(20)):
                response = self._ecs(region).list_servers_details(
                    ListServersDetailsRequest(limit=100, offset=offset)
                )
                data = as_dict(response)
                rows = value(data, "servers", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    public_ip, private_ip = self._server_ips(row)
                    raw_tags = value(row, "tags", default=[])
                    tags = {}
                    for item in raw_tags or []:
                        key, _, val = str(item).partition("=")
                        tags[key] = val
                    out.append(NormalizedResource(
                        resource_type=ResourceType.ECS,
                        instance_id=value(row, "id"),
                        instance_name=value(row, "name"),
                        region=region,
                        zone=value(row, "os_ext_a_zavailability_zone", "OS-EXT-AZ:availability_zone"),
                        status=normalize_status(value(row, "status")),
                        public_ip=public_ip,
                        private_ip=private_ip,
                        tags=tags or None,
                        raw_data=row,
                        created_time=parse_datetime(value(row, "created")),
                    ))
                if len(rows) < 100:
                    break
                offset += 100
            return out
        return self._scan_regions(self._service_regions(EcsRegion), scan)

    def get_rds(self) -> List[NormalizedResource]:
        def scan(region: str):
            out = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                response = self._rds(region).list_instances(
                    ListRdsInstancesRequest(offset=page * _PAGE_SIZE, limit=_PAGE_SIZE)
                )
                rows = value(as_dict(response), "instances", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    instance_id = value(row, "id")
                    out.append(NormalizedResource(
                        resource_type=ResourceType.RDS,
                        instance_id=instance_id,
                        instance_name=value(row, "name") or instance_id,
                        region=value(row, "region") or region,
                        status=normalize_status(value(row, "status")),
                        public_ip=join_ips(value(row, "public_ips", default=[])),
                        private_ip=join_ips(value(row, "private_ips", default=[])),
                        tags=to_tag_dict(value(row, "tags")),
                        raw_data=row,
                        created_time=parse_datetime(value(row, "created")),
                    ))
                if len(rows) < _PAGE_SIZE:
                    break
            return out

        return self._scan_regions(self._service_regions(RdsRegion), scan)

    def get_redis(self) -> List[NormalizedResource]:
        def scan(region: str):
            out = []
            for page in self._inventory_pages(region, range(_MAX_PAGES)):
                response = self._dcs(region).list_instances(
                    ListDcsInstancesRequest(offset=page * _PAGE_SIZE, limit=_PAGE_SIZE)
                )
                rows = value(as_dict(response), "instances", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    instance_id = value(row, "instance_id")
                    out.append(NormalizedResource(
                        resource_type=ResourceType.REDIS,
                        instance_id=instance_id,
                        instance_name=value(row, "name") or instance_id,
                        region=region,
                        zone=join_ips(value(row, "az_codes", default=[])),
                        status=normalize_status(value(row, "status")),
                        public_ip=value(row, "publicip_address"),
                        private_ip=value(row, "ip"),
                        tags=to_tag_dict(value(row, "tags")),
                        raw_data=row,
                        created_time=parse_datetime(value(row, "created_at")),
                    ))
                if len(rows) < _PAGE_SIZE:
                    break
            return out

        return self._scan_regions(self._service_regions(DcsRegion, extra_regions=("af-north-1",)), scan)

    @staticmethod
    def _storage_pages(fetch, rows_key: str, *, offset_pagination: bool = False):
        """Read all pages or fail the scope so reconciliation preserves inventory."""
        rows = {}
        marker = None
        for _ in range(_MAX_PAGES):
            response = fetch(len(rows) if offset_pagination else marker)
            # Some SDK response models omit page_info even when the API sends it.
            raw = response.to_json_object() if getattr(response, "raw_content", None) else None
            data = raw if raw is not None else as_dict(response)
            batch = data.get(rows_key)
            if not isinstance(batch, list):
                raise RuntimeError(f"华为云响应缺少有效的 {rows_key} 列表")
            for row in batch:
                resource_id = row.get("id")
                if not resource_id or resource_id in rows:
                    raise RuntimeError(f"华为云 {rows_key} 分页含缺失或重复的资源 ID")
                rows[resource_id] = row
            next_marker = (data.get("page_info") or {}).get("next_marker")
            links = data.get(f"{rows_key}_links") or []
            has_more = bool(next_marker or any(link.get("rel") == "next" for link in links))
            if data.get("count") is not None:
                has_more |= len(rows) < int(data["count"])
            if not has_more and len(batch) < _PAGE_SIZE:
                return rows.values()
            if not batch:
                raise RuntimeError(f"华为云 {rows_key} 分页提前结束")
            marker = next_marker or batch[-1]["id"]
        raise RuntimeError(f"华为云 {rows_key} 超过分页安全限制")

    @staticmethod
    def _storage_resources(rows, resource_type: ResourceType, region: str) -> List[NormalizedResource]:
        return [NormalizedResource(
            resource_type=resource_type,
            instance_id=row["id"],
            instance_name=row.get("name") or row["id"],
            region=region,
            zone=row.get("availability_zone"),
            status=normalize_status(row.get("status")),
            tags=to_tag_dict(row.get("tags")),
            raw_data=row,
            created_time=parse_datetime(row.get("created_at")),
        ) for row in rows]

    def get_disk(self) -> List[NormalizedResource]:
        if _STORAGE_SDK_ERROR:
            raise RuntimeError(f"华为云 EVS/IMS SDK 未安装: {_STORAGE_SDK_ERROR}")

        def scan(region):
            client = self._evs(region)
            rows = self._storage_pages(
                lambda marker: client.list_volumes(ListVolumesRequest(limit=_PAGE_SIZE, marker=marker)), "volumes",
            )
            return self._storage_resources(rows, ResourceType.DISK, region)

        return self._scan_regions(self._service_regions(EvsRegion), scan)

    def get_snapshot(self) -> List[NormalizedResource]:
        if _STORAGE_SDK_ERROR:
            raise RuntimeError(f"华为云 EVS/IMS SDK 未安装: {_STORAGE_SDK_ERROR}")

        def legacy(region):
            client = self._evs(region)
            rows = self._storage_pages(
                lambda offset: client.list_snapshots(ListSnapshotsRequest(limit=_PAGE_SIZE, offset=offset)),
                "snapshots", offset_pagination=True,
            )
            return self._storage_resources(rows, ResourceType.SNAPSHOT, region)

        def standard(region):
            project_id = self._credentials(region).project_id
            def fetch(marker):
                return huawei_get(
                    self, "evs", f"/v5/{project_id}/snapshots/detail",
                    {"limit": _PAGE_SIZE, **({"marker": marker} if marker else {})}, region=region,
                )

            try:
                rows = self._storage_pages(fetch, "snapshots")
            except RuntimeError as exc:
                if not str(exc).startswith("evs HTTP 404 APIGW.0101:"):
                    raise
                with self._region_scan_failures_lock:
                    self._region_scan_skips.append((region, "标准快照接口未在该区域开放，未查询该范围"))
                return []
            return self._storage_resources(rows, ResourceType.SNAPSHOT, region)

        regions = self._service_regions(EvsRegion)
        results = self._scan_regions(regions, legacy) + self._scan_regions(regions, standard)
        return list({(item.region, item.instance_id): item for item in results}.values())

    def get_image(self) -> List[NormalizedResource]:
        if _STORAGE_SDK_ERROR:
            raise RuntimeError(f"华为云 EVS/IMS SDK 未安装: {_STORAGE_SDK_ERROR}")

        def scan(region):
            client = self._ims(region)
            owner = self._credentials(region).project_id
            rows = self._storage_pages(
                lambda marker: client.list_images(ListImagesRequest(owner=owner, limit=_PAGE_SIZE, marker=marker)),
                "images",
            )
            return self._storage_resources(rows, ResourceType.IMAGE, region)

        return self._scan_regions(self._service_regions(ImsRegion), scan)

    @staticmethod
    def _load_balancer_public_ips(row: dict) -> str | None:
        addresses = []
        for item in value(row, "eips", "publicips", default=[]) or []:
            data = as_dict(item)
            addresses.append(value(data, "eip_address", "publicip_address"))
        return join_ips(addresses)

    def get_lb(self) -> List[NormalizedResource]:
        def scan(region: str):
            out, marker = [], None
            for _ in self._inventory_pages(region, range(_MAX_PAGES)):
                response = self._elb(region).list_load_balancers(
                    ListLoadBalancersRequest(marker=marker, limit=_PAGE_SIZE)
                )
                data = as_dict(response)
                rows = value(data, "loadbalancers", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    instance_id = value(row, "id")
                    out.append(NormalizedResource(
                        resource_type=ResourceType.LB,
                        instance_id=instance_id,
                        instance_name=value(row, "name") or instance_id,
                        region=region,
                        zone=join_ips(value(row, "availability_zone_list", default=[])),
                        status=normalize_status(value(row, "operating_status", "provisioning_status")),
                        public_ip=self._load_balancer_public_ips(row),
                        private_ip=value(row, "vip_address"),
                        tags=to_tag_dict(value(row, "tags")),
                        raw_data=row,
                        created_time=parse_datetime(value(row, "created_at")),
                    ))
                page_info = as_dict(value(data, "page_info", default={}))
                marker = value(page_info, "next_marker")
                if not marker:
                    break
            return out

        return self._scan_regions(self._service_regions(ElbRegion), scan)

    def get_eip(self) -> List[NormalizedResource]:
        def scan(region: str):
            out, marker = [], None
            for _ in self._inventory_pages(region, range(_MAX_PAGES)):
                response = self._eip(region).list_publicips(
                    ListPublicipsRequest(marker=marker, limit=_PAGE_SIZE)
                )
                data = as_dict(response)
                rows = value(data, "publicips", default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    vnic = as_dict(value(row, "vnic", default={}))
                    address = value(row, "public_ip_address", "public_ipv6_address")
                    instance_id = value(row, "id")
                    out.append(NormalizedResource(
                        resource_type=ResourceType.EIP,
                        instance_id=instance_id,
                        instance_name=value(row, "alias", "description") or address or instance_id,
                        region=region,
                        status=normalize_status(value(row, "status")),
                        public_ip=address,
                        private_ip=value(vnic, "private_ip_address"),
                        tags=None,
                        raw_data=row,
                        created_time=parse_datetime(value(row, "created_at")),
                    ))
                page_info = as_dict(value(data, "page_info", default={}))
                marker = value(page_info, "next_marker")
                if not marker:
                    break
            return out

        return self._scan_regions(self._service_regions(EipRegion), scan)

    def get_oss(self) -> List[NormalizedResource]:
        if not _OBS_OK:
            raise RuntimeError(f"华为云 OBS SDK 未安装: {_OBS_ERR}")

        region = self.regions[0] if self.regions else "cn-north-4"
        response = self._obs(region).listBuckets(isQueryLocation=True)
        status = getattr(response, "status", 200)
        if status >= 300:
            raise RuntimeError(f"OBS ListBuckets 请求失败: HTTP {status}")
        body = getattr(response, "body", response)
        buckets = getattr(body, "buckets", None)
        if buckets is None:
            buckets = value(as_dict(body), "buckets", default=[])

        out = []
        for native in buckets or []:
            row = as_dict(native)
            name = value(row, "name")
            if not name:
                continue
            out.append(NormalizedResource(
                resource_type=ResourceType.OSS,
                instance_id=name,
                instance_name=name,
                region=value(row, "location") or None,
                status="Available",
                tags=None,
                raw_data=row,
                created_time=parse_datetime(value(row, "create_date")),
            ))
        return out

    def get_k8s(self) -> List[NormalizedResource]:
        def scan(region: str):
            response = self._cce(region).list_clusters(ListClustersRequest())
            rows = value(as_dict(response), "items", default=[]) or []
            out = []
            for native in rows:
                row = as_dict(native)
                metadata = as_dict(value(row, "metadata", default={}))
                spec = as_dict(value(row, "spec", default={}))
                status = as_dict(value(row, "status", default={}))
                cluster_id = value(metadata, "uid")
                out.append(NormalizedResource(
                    resource_type=ResourceType.K8S,
                    instance_id=cluster_id,
                    instance_name=value(metadata, "alias", "name") or cluster_id,
                    region=region,
                    zone=value(spec, "az"),
                    status=normalize_status(value(status, "phase")),
                    tags=to_tag_dict(value(metadata, "labels")),
                    raw_data=row,
                    created_time=parse_datetime(value(metadata, "creation_timestamp")),
                ))
            return out

        return self._scan_regions(self._service_regions(CceRegion), scan)

    def _collect_vpc_family(self, resource_type: ResourceType, request_cls, method: str, rows_key: str):
        def scan(region: str):
            out, marker = [], None
            for _ in self._inventory_pages(region, range(20)):
                response = getattr(self._vpc(region), method)(
                    request_cls(limit=100, marker=marker)
                )
                rows = value(as_dict(response), rows_key, default=[]) or []
                for native in rows:
                    row = as_dict(native)
                    rid = value(row, "id")
                    raw_status = value(row, "status")
                    status = (
                        "Available"
                        if resource_type == ResourceType.SECURITY_GROUP and not raw_status
                        else normalize_status(raw_status)
                    )
                    network_cidrs = None
                    if resource_type in (ResourceType.VPC, ResourceType.SUBNET):
                        network_cidrs = join_ips([
                            value(row, "cidr"),
                            value(row, "cidr_v6"),
                        ])
                    out.append(NormalizedResource(
                        resource_type=resource_type,
                        instance_id=rid,
                        instance_name=value(row, "name") or rid,
                        region=region,
                        zone=value(row, "availability_zone") if resource_type == ResourceType.SUBNET else None,
                        status=status,
                        private_ip=network_cidrs,
                        tags=to_tag_dict(value(row, "tags")),
                        raw_data=row,
                        created_time=parse_datetime(value(row, "created_at")),
                    ))
                if len(rows) < 100:
                    break
                marker = value(as_dict(rows[-1]), "id")
            return out
        return self._scan_regions(self._service_regions(VpcRegion), scan)

    def get_vpc(self):
        return self._collect_vpc_family(ResourceType.VPC, ListVpcsRequest, "list_vpcs", "vpcs")

    def get_security_group(self):
        return self._collect_vpc_family(
            ResourceType.SECURITY_GROUP,
            ListSecurityGroupsRequest,
            "list_security_groups",
            "security_groups",
        )

    def get_subnet(self):
        return self._collect_vpc_family(
            ResourceType.SUBNET,
            ListSubnetsRequest,
            "list_subnets",
            "subnets",
        )
