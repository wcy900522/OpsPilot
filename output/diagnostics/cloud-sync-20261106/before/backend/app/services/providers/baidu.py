"""Baidu AI Cloud provider backed by the official BCE Python SDK."""
from __future__ import annotations

import html
import re
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import List, Optional
from urllib.parse import urlsplit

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
from app.services.providers.status import normalize_status
from app.utils.parsing import join_ips, parse_datetime, to_tag_dict

try:
    from baidubce.auth.bce_credentials import BceCredentials
    from baidubce.bce_client_configuration import BceClientConfiguration
    from baidubce.services.bcc.bcc_client import BccClient
    from baidubce.services.vpc.vpc_client import VpcClient
    from baidubce.services.rds.rds_client import RDSClient
    from baidubce.services.bos.bos_client import BosClient
    from baidubce.services.scs.scs_client import ScsClient
    from baidubce.services.blb.blb_client import BlbClient
    from baidubce.services.eip.eip_client import EipClient
    from baidubce.services.subnet.subnet_client import SubnetClient
    from baidubce.services.dns.dns_client import DnsClient
    from baidubce import protocol
    from baidubce.auth import bce_v1_signer
    from baidubce.http import (
        bce_http_client,
        handler,
        http_content_types,
        http_headers,
        http_methods,
    )
    _SDK_OK, _SDK_ERR = True, None
except Exception as exc:  # noqa: BLE001
    _SDK_OK, _SDK_ERR = False, f"{type(exc).__name__}: {exc}"


class BaiduProvider(CatalogProvider, CloudProvider):
    cloud_type = CloudType.BAIDU
    REGION_CATALOGUE_URL = (
        "https://cloud.baidu.com/doc/Reference/s/2jwvz23xx"
    )
    CONSOLE_LOADER_URL = "https://bce.bdstatic.com/console/fe-framework/loadjs.js"
    # BCE creates one of these platform-managed subnets for the default VPC in
    # every enabled region. They are not user-managed inventory.
    SYSTEM_PREDEFINED_SUBNET_NAMES = frozenset({
        "系统预定义子网",
        "system predefined subnet",
    })
    REGION_CODE_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")

    @staticmethod
    def _bce_error(exc: Exception) -> Exception:
        return getattr(exc, "last_error", None) or exc

    def _format_error(self, exc: Exception) -> str:
        error = self._bce_error(exc)
        message = str(error).splitlines()[0].strip()
        status = getattr(error, "status_code", None)
        code = getattr(error, "code", None)
        prefix = " ".join(str(part) for part in (status, code) if part)
        return f"{prefix}: {message}" if prefix else message

    def _is_skippable_region_error(self, region: str, exc: Exception) -> bool:
        # A region returned by BCE is part of the scan contract. Permission,
        # unopened-service and gateway errors must be visible to operators.
        return False

    def _endpoint(self, service: str, region: str, default_prefix: str) -> str:
        """Resolve a product endpoint with per-region override support."""
        configured = (self.provider_config.get("product_endpoints") or {}).get(service)
        if configured is None:
            configured = self.provider_config.get(f"{service}_endpoint")
        if isinstance(configured, dict):
            configured = configured.get(region) or configured.get("default")
        if configured:
            return str(configured).format(region=region).strip()
        return f"{default_prefix}.{region}.baidubce.com"

    def _regions_for(self, service: str) -> List[str]:
        """Scan the live region catalogue for every regional product."""
        return self.regions

    def discover_regions(self) -> List[str]:
        """Read Baidu's current public China-site catalogue and code mapping."""
        catalogue_url = str(
            self.provider_config.get("region_catalogue_url")
            or self.REGION_CATALOGUE_URL
        ).strip()
        catalogue = httpx.get(
            catalogue_url, timeout=20, follow_redirects=True
        )
        catalogue.raise_for_status()
        paragraph = re.search(
            r"区域\(Region\).*?</p>", catalogue.text, flags=re.DOTALL
        )
        region_names = re.findall(
            r"<strong>([^<]+)</strong>", paragraph.group(0) if paragraph else ""
        )
        if not region_names:
            raise RuntimeError("百度智能云官方区域目录格式异常，未解析到中国站资源区")

        loader_url = str(
            self.provider_config.get("console_loader_url")
            or self.CONSOLE_LOADER_URL
        ).strip()
        loader = httpx.get(loader_url, timeout=20, follow_redirects=True)
        loader.raise_for_status()
        framework_path = re.search(
            r"FW_PATH_PREFIX\s*=\s*[^;\n]*?[`'\"]"
            r"(/console/fe-framework/[A-Za-z0-9._-]+)[`'\"]",
            loader.text,
        )
        if not framework_path:
            raise RuntimeError("百度智能云控制台区域映射版本解析失败")
        configured_bundle_url = self.provider_config.get("console_bundle_url")
        if configured_bundle_url:
            bundle_url = str(configured_bundle_url).strip()
        else:
            loader_origin = urlsplit(loader_url)
            if loader_origin.scheme not in {"http", "https"} or not loader_origin.netloc:
                raise RuntimeError("百度智能云控制台区域映射地址不是有效 HTTP URL")
            bundle_url = (
                f"{loader_origin.scheme}://{loader_origin.netloc}"
                f"{framework_path.group(1)}/bundle.js"
            )
        bundle = httpx.get(bundle_url, timeout=20, follow_redirects=True)
        bundle.raise_for_status()
        enum = re.search(
            r"\.AllRegion=\[(.*?)\],\w+\.DEFAULT_REGION",
            bundle.text,
            flags=re.DOTALL,
        )
        pairs = re.findall(
            r'text:\w+\.getText\("([^"]+)"\),value:"([^"]+)"',
            enum.group(1) if enum else "",
        )

        def normalized(label: str) -> str:
            label = html.unescape(label).replace("金融", "")
            return re.sub(r"[\s\-（）()]", "", label)

        codes_by_name: dict[str, str] = {}
        for name, code in pairs:
            # The framework can retain internal compatibility aliases after
            # the public entry. Its first entry is the code shown by the
            # China-site console, so later aliases must not overwrite it.
            codes_by_name.setdefault(normalized(name), code)
        regions = [codes_by_name.get(normalized(name)) for name in region_names]
        missing = [name for name, code in zip(region_names, regions) if not code]
        if missing:
            raise RuntimeError(
                "百度智能云官方区域目录与控制台代码映射不一致: "
                + ", ".join(missing)
            )
        discovered = list(dict.fromkeys(str(code) for code in regions if code))
        excluded = {
            str(code).strip()
            for code in (self.provider_config.get("excluded_regions") or [])
            if str(code).strip()
        }
        return [code for code in discovered if code not in excluded]

    def _bcc(self, region: str):
        if not _SDK_OK:
            raise RuntimeError(f"百度智能云 SDK 未安装: {_SDK_ERR}")
        endpoint = self.provider_config.get("endpoint") or self._endpoint("bcc", region, "bcc")
        config = BceClientConfiguration(
            credentials=BceCredentials(self.access_key.strip(), self.secret_key.strip()), endpoint=endpoint, region=region
        )
        return BccClient(config)

    def _vpc(self, region: str):
        # BCE VPC is served by the BCC regional gateway. There is no
        # vpc.<region>.baidubce.com DNS endpoint.
        endpoint = self._endpoint("vpc", region, "bcc")
        config = BceClientConfiguration(
            credentials=BceCredentials(self.access_key.strip(), self.secret_key.strip()), endpoint=endpoint, region=region
        )
        return VpcClient(config)

    def _rds(self, region: str):
        config = BceClientConfiguration(
            credentials=BceCredentials(self.access_key.strip(), self.secret_key.strip()),
            endpoint=self._endpoint("rds", region, "rds"),
            region=region,
        )
        return RDSClient(config)

    def _bos(self):
        config = BceClientConfiguration(
            credentials=BceCredentials(self.access_key.strip(), self.secret_key.strip()), endpoint=self.provider_config.get("bos_endpoint") or "bj.bcebos.com"
        )
        return BosClient(config)

    def _service_client(self, client_cls, service: str, region: str, endpoint_prefix: Optional[str] = None):
        endpoint = self._endpoint(service, region, endpoint_prefix or service)
        config = BceClientConfiguration(
            credentials=BceCredentials(self.access_key.strip(), self.secret_key.strip()),
            endpoint=endpoint,
            region=region,
        )
        return client_cls(config)

    def _scs(self, region: str):
        return self._service_client(ScsClient, "scs", region, "redis")

    def _blb(self, region: str):
        return self._service_client(BlbClient, "blb", region)

    def _eip(self, region: str):
        return self._service_client(EipClient, "eip", region)

    def _subnet(self, region: str):
        # Subnet is part of the VPC API and shares the BCC gateway.
        return self._service_client(SubnetClient, "subnet", region, "bcc")

    def _dns(self):
        endpoint = self.provider_config.get("dns_endpoint") or "dns.baidubce.com"
        config = BceClientConfiguration(
            credentials=BceCredentials(self.access_key.strip(), self.secret_key.strip()),
            endpoint=endpoint,
        )
        return DnsClient(config)

    def _billing_config(self):
        """Official BCE configuration for the global Billing API."""
        return BceClientConfiguration(
            credentials=BceCredentials(self.access_key.strip(), self.secret_key.strip()),
            endpoint=str(
                self.provider_config.get("billing_endpoint") or "billing.baidubce.com"
            ).strip(),
            protocol=protocol.HTTPS,
            connection_timeout_in_mills=10000,
        )

    def _billing_month_page(self, cycle: str, product_type: str, page_no: int) -> dict:
        """Fetch one documented ``GetResourceMonthBill`` page via BCE SDK signing."""
        response = bce_http_client.send_request(
            self._billing_config(),
            bce_v1_signer.sign,
            [handler.parse_error, handler.parse_json],
            http_methods.GET,
            b"/v1/bill/resource/month",
            None,
            {http_headers.CONTENT_TYPE: http_content_types.JSON},
            {
                "month": cycle,
                "productType": product_type,
                "pageNo": page_no,
                "pageSize": 100,
            },
        )
        return self._response_body(response)

    @staticmethod
    def _cost_amount(value: object) -> float:
        try:
            return float(Decimal(str(value or "0")))
        except (InvalidOperation, TypeError, ValueError):
            return 0.0

    def get_monthly_cost(self) -> CostResult:
        """Aggregate all prepaid and postpaid monthly bills by product."""
        if not _SDK_OK:
            return CostResult(
                supported=False, message=f"百度智能云 SDK 未安装: {_SDK_ERR}"
            )
        cycle = datetime.now(timezone.utc).strftime("%Y-%m")
        product_costs: dict[str, float] = {}
        try:
            for product_type in ("prepay", "postpay"):
                for page_no in range(1, 1001):
                    data = self._billing_month_page(cycle, product_type, page_no)
                    bills = value(data, "bills", "Bills", default=[]) or []
                    for native in bills:
                        bill = as_dict(native)
                        name = (
                            value(bill, "serviceTypeName", "service_type_name")
                            or value(bill, "serviceType", "service_type")
                            or "未分类产品"
                        )
                        # financePrice is the documented payable amount. It
                        # includes cash, credit and other settlement portions.
                        product_costs[str(name)] = product_costs.get(str(name), 0.0) + self._cost_amount(
                            value(bill, "financePrice", "finance_price")
                        )
                    total_count = value(data, "totalCount", "total_count")
                    if not bills or len(bills) < 100 or (
                        total_count is not None and page_no * 100 >= int(total_count)
                    ):
                        break
            items = [CostItem(name=name, amount=amount) for name, amount in product_costs.items()]
            return CostResult(
                supported=True,
                currency="CNY",
                total=sum(item.amount for item in items),
                items=items,
            )
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if any(token in message.lower() for token in ("accessdenied", "forbidden", "unauthorized", "permission")):
                message = f"无百度智能云账单读取权限: {message}"
            return CostResult(supported=False, message=message)

    def get_cost_line_items(self, billing_cycle: str) -> CostLineItemsResult:
        """Use BCE GetResourceMonthBill for prepaid and postpaid resource bills."""
        if not _SDK_OK:
            return CostLineItemsResult(supported=False, message=f"百度智能云 SDK 未安装: {_SDK_ERR}")
        try:
            items = []
            for product_type in ("prepay", "postpay"):
                for page_no in range(1, 1001):
                    data = self._billing_month_page(billing_cycle, product_type, page_no)
                    bills = value(data, "bills", "Bills", default=[]) or []
                    for native in bills:
                        row = as_dict(native)
                        resource_id = value(row, "instanceId", "instance_id")
                        provider_bill_id = "-".join(str(value(row, key, default="") or "") for key in ("orderId", "instanceId", "chargeItem", "startTime"))
                        if not provider_bill_id.strip("-"):
                            continue
                        payable = self._cost_amount(value(row, "financePrice", "finance_price"))
                        items.append(CostLineItem(
                            provider_bill_id=provider_bill_id,
                            resource_identifier=resource_id,
                            product_name=str(value(row, "serviceTypeName", "serviceType") or "未分类产品"),
                            amount=payable,
                            payable_amount=payable,
                            paid_amount=self._cost_amount(value(row, "cash")),
                            discount_amount=self._cost_amount(value(row, "noPaidPrice", "discountPrice")),
                            billing_date=value(row, "startTime"),
                            region=value(row, "region"),
                            raw_data=row,
                        ))
                    total = value(data, "totalCount", "total_count")
                    if not bills or len(bills) < 100 or (total is not None and page_no * 100 >= int(total)):
                        break
            return CostLineItemsResult(supported=True, items=items)
        except Exception as exc:  # noqa: BLE001
            return CostLineItemsResult(supported=False, message=str(exc))

    def _cce_list_clusters(self, region: str, page_no: int) -> dict:
        """Call CCE v2 using BCE SDK signing (official Go SDK parity)."""
        raw_config = BceClientConfiguration(
            credentials=BceCredentials(self.access_key.strip(), self.secret_key.strip()),
            endpoint=self._endpoint("cce", region, "cce"),
            region=region,
        )
        # Direct bce_http_client usage must receive the protocol/timeouts that
        # normal SDK clients merge from DEFAULT_CONFIG in their constructor.
        config = BccClient(raw_config).config
        response = bce_http_client.send_request(
            config, bce_v1_signer.sign, [handler.parse_error, handler.parse_json], http_methods.GET,
            b"/api/cce/service/v2/clusters", None,
            {b"Accept": b"application/json"}, {"pageNo": page_no, "pageSize": 100},
        )
        return self._response_body(response)

    @staticmethod
    def _response_body(response) -> dict:
        """BCE responses expose ``to_map``; do not use generic ``hasattr`` conversion."""
        data = response.to_map().get("body") or {}
        return data if isinstance(data, dict) else {}

    def _marker_pages(self, fetch, *row_keys: str) -> list[dict]:
        """Consume every BCE marker page, including the final short page."""
        marker, rows = None, []
        for _ in range(1000):
            data = self._response_body(fetch(marker))
            batch = value(data, *row_keys, default=[]) or []
            rows.extend(as_dict(item) for item in batch)
            next_marker = value(data, "nextMarker", "next_marker")
            is_truncated = value(data, "isTruncated", "is_truncated")
            if is_truncated is True and not next_marker:
                raise RuntimeError("百度智能云分页响应标记为未结束但缺少 nextMarker")
            if not next_marker or next_marker == marker:
                return rows
            marker = str(next_marker)
        raise RuntimeError("百度智能云列表分页超过安全上限")

    @staticmethod
    def _page_args(marker: Optional[str], max_keys: int = 1000) -> dict:
        """BCE's validated SDK methods reject an explicit ``marker=None``."""
        args = {"max_keys": max_keys}
        if marker:
            args["marker"] = marker
        return args

    def test_connection(self) -> ConnectionTestResult:
        if not _SDK_OK:
            return ConnectionTestResult(False, f"百度智能云 SDK 未安装: {_SDK_ERR}")
        start = time.monotonic()
        try:
            self._bcc(self.regions[0]).list_instances(max_keys=1)
            return ConnectionTestResult(True, "连接成功", int((time.monotonic() - start) * 1000))
        except Exception as exc:  # noqa: BLE001
            return ConnectionTestResult(False, f"连接失败: {exc}")

    def get_ecs(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._bcc(region)
            rows = self._marker_pages(lambda marker: client.list_instances(**self._page_args(marker)), "instances", "Instances")
            return [NormalizedResource(
                resource_type=ResourceType.ECS,
                instance_id=value(as_dict(row), "instance_id", "instanceId", "id"),
                instance_name=value(as_dict(row), "name", "instance_name", "instanceName"),
                region=region,
                zone=value(as_dict(row), "zone_name", "zoneName"),
                status=normalize_status(value(as_dict(row), "status")),
                public_ip=join_ips(value(as_dict(row), "public_ip", "publicIp", default=[])),
                private_ip=join_ips(value(as_dict(row), "internal_ip", "internalIp", default=[])),
                tags=to_tag_dict(value(as_dict(row), "tags")), raw_data=as_dict(row),
                created_time=parse_datetime(value(as_dict(row), "create_time", "createTime")),
            ) for row in rows]
        return self._scan_regions(self.regions, scan)

    def get_vpc(self) -> List[NormalizedResource]:
        def scan(region: str):
            vpc_client = self._vpc(region)
            rows = self._marker_pages(lambda marker: vpc_client.list_vpcs(**self._page_args(marker)), "vpcs", "Vpcs", "vpcList", "VpcList")
            out = [NormalizedResource(
                resource_type=ResourceType.VPC, instance_id=value(as_dict(row), "vpc_id", "vpcId"),
                instance_name=value(as_dict(row), "name", "vpc_name", "vpcName"), region=region,
                status=normalize_status(value(as_dict(row), "status") or "Available"),
                private_ip=value(as_dict(row), "cidr", "cidr_block", "cidrBlock"),
                tags=to_tag_dict(value(as_dict(row), "tags")), raw_data=as_dict(row),
                created_time=parse_datetime(value(as_dict(row), "create_time", "createTime")),
            ) for row in rows if value(as_dict(row), "vpc_id", "vpcId")]

            # Security-group records include their owning VPC. This preserves
            # VPC visibility when a BCE account returns a sparse VPC listing.
            seen = {item.instance_id for item in out}
            for row in self._marker_pages(lambda marker: self._bcc(region).list_security_groups(**self._page_args(marker)), "security_groups", "securityGroups"):
                vpc_id = value(row, "vpc_id", "vpcId")
                if vpc_id and vpc_id not in seen:
                    seen.add(vpc_id)
                    out.append(NormalizedResource(
                        resource_type=ResourceType.VPC, instance_id=vpc_id,
                        instance_name=vpc_id, region=region, status="Available",
                        raw_data={"source": "security_group", "security_group": row},
                    ))
            return out
        return self._scan_regions(self.regions, scan)

    def get_security_group(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._bcc(region)
            rows = self._marker_pages(lambda marker: client.list_security_groups(**self._page_args(marker)), "security_groups", "securityGroups")
            return [NormalizedResource(
                resource_type=ResourceType.SECURITY_GROUP,
                instance_id=value(as_dict(row), "id", "security_group_id", "securityGroupId"),
                instance_name=value(as_dict(row), "name"), region=region, status="Available",
                tags=to_tag_dict(value(as_dict(row), "tags")), raw_data=as_dict(row),
            ) for row in rows if value(as_dict(row), "id", "security_group_id", "securityGroupId")]
        return self._scan_regions(self.regions, scan)

    def get_rds(self) -> List[NormalizedResource]:
        def scan(region: str):
            data = self._response_body(self._rds(region).list_instances())
            rows = value(data, "instances", "Instances", default=[]) or []
            return [NormalizedResource(
                resource_type=ResourceType.RDS, instance_id=value(as_dict(row), "instance_id", "instanceId"),
                instance_name=value(as_dict(row), "instance_name", "instanceName"), region=region,
                status=normalize_status(value(as_dict(row), "status")), raw_data=as_dict(row),
                created_time=parse_datetime(value(as_dict(row), "create_time", "createTime")),
            ) for row in rows if value(as_dict(row), "instance_id", "instanceId")]
        return self._scan_regions(self._regions_for("rds"), scan)

    def get_oss(self) -> List[NormalizedResource]:
        try:
            data = self._response_body(self._bos().list_buckets())
        except Exception as exc:  # noqa: BLE001
            if "active bos service" in str(exc).lower():
                raise RuntimeError("百度智能云 BOS 服务未开通，开通后即可同步对象存储桶") from exc
            raise
        rows = value(data, "buckets", "Buckets", default=[]) or []
        return [NormalizedResource(
            resource_type=ResourceType.OSS, instance_id=value(as_dict(row), "name", "Name"),
            instance_name=value(as_dict(row), "name", "Name"),
            region=value(as_dict(row), "location", "Location"), status="Available", raw_data=as_dict(row),
            created_time=parse_datetime(value(as_dict(row), "creation_date", "creationDate", "CreationDate")),
        ) for row in rows if value(as_dict(row), "name", "Name")]

    def get_disk(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._bcc(region)
            rows = self._marker_pages(lambda marker: client.list_volumes(**self._page_args(marker)), "volumes", "Volumes")
            return [NormalizedResource(
                resource_type=ResourceType.DISK, instance_id=value(row, "volume_id", "volumeId", "id"),
                instance_name=value(row, "name", "volume_name", "volumeName"), region=region,
                zone=value(row, "zone_name", "zoneName"), status=normalize_status(value(row, "status")),
                tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "create_time", "createTime")),
            ) for row in rows if value(row, "volume_id", "volumeId", "id")]
        return self._scan_regions(self.regions, scan)

    def get_snapshot(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._bcc(region)
            rows = self._marker_pages(lambda marker: client.list_snapshots(**self._page_args(marker)), "snapshots", "Snapshots")
            return [NormalizedResource(
                resource_type=ResourceType.SNAPSHOT, instance_id=value(row, "snapshot_id", "snapshotId", "id"),
                instance_name=value(row, "name", "snapshot_name", "snapshotName"), region=region,
                zone=value(row, "zone_name", "zoneName"), status=normalize_status(value(row, "status")),
                raw_data=row, created_time=parse_datetime(value(row, "create_time", "createTime")),
            ) for row in rows if value(row, "snapshot_id", "snapshotId", "id")]
        return self._scan_regions(self.regions, scan)

    def get_image(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._bcc(region)
            # BCE's Custom scope is the account-created image catalogue. Do
            # not call All: it mixes hundreds of system and marketplace images.
            rows = self._marker_pages(
                lambda marker: client.list_images(image_type="Custom", **self._page_args(marker)),
                "images", "Images",
            )
            return [NormalizedResource(
                resource_type=ResourceType.IMAGE, instance_id=value(row, "image_id", "imageId", "id"),
                instance_name=value(row, "name", "image_name", "imageName"), region=region,
                status=normalize_status(value(row, "status")), tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "create_time", "createTime")),
            ) for row in rows if self._is_custom_image(row)]
        return self._scan_regions(self.regions, scan)

    @staticmethod
    def _is_custom_image(row: dict) -> bool:
        if not value(row, "image_id", "imageId", "id"):
            return False
        public = value(row, "is_public", "isPublic", "public")
        return not (public is True or str(public).lower() in {"true", "1", "yes"})


    def get_redis(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._scs(region)
            rows = self._marker_pages(lambda marker: client.list_instances(**self._page_args(marker)), "instances", "Instances")
            return [NormalizedResource(
                resource_type=ResourceType.REDIS, instance_id=value(row, "instance_id", "instanceId"),
                instance_name=value(row, "instance_name", "instanceName"), region=region,
                zone=value(row, "zone_name", "zoneName"), status=normalize_status(value(row, "instance_status", "status")),
                private_ip=value(row, "vnet_ip", "vnetIp"), tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "create_time", "createTime")),
            ) for row in rows if value(row, "instance_id", "instanceId")]
        return self._scan_regions(self._regions_for("scs"), scan)

    def get_lb(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._blb(region)
            rows = self._marker_pages(lambda marker: client.describe_loadbalancers(**self._page_args(marker)), "blbList", "blbs", "loadBalancers")
            return [NormalizedResource(
                resource_type=ResourceType.LB, instance_id=value(row, "blbId", "blb_id", "id"),
                instance_name=value(row, "name", "blbName"), region=region,
                status=normalize_status(value(row, "status")), public_ip=value(row, "publicIp", "public_ip"),
                private_ip=value(row, "address", "privateIp"), tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "create_time")),
            ) for row in rows if value(row, "blbId", "blb_id", "id")]
        return self._scan_regions(self._regions_for("blb"), scan)

    def get_eip(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._eip(region)
            rows = self._marker_pages(lambda marker: client.list_eips(**self._page_args(marker)), "eipList", "eips")
            return [NormalizedResource(
                resource_type=ResourceType.EIP, instance_id=value(row, "eipId", "eip_id", "eip"),
                instance_name=value(row, "name") or value(row, "eip"), region=region,
                status=normalize_status(value(row, "status")), public_ip=value(row, "eip"),
                tags=to_tag_dict(value(row, "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "createTime", "create_time")),
            ) for row in rows if value(row, "eipId", "eip_id", "eip")]
        return self._scan_regions(self._regions_for("eip"), scan)

    def get_subnet(self) -> List[NormalizedResource]:
        def scan(region: str):
            client = self._subnet(region)
            rows = self._marker_pages(lambda marker: client.list_subnets(**self._page_args(marker)), "subnets", "Subnets")
            return [NormalizedResource(
                resource_type=ResourceType.SUBNET, instance_id=value(row, "subnet_id", "subnetId", "id"),
                instance_name=value(row, "name", "subnet_name", "subnetName"), region=region,
                zone=value(row, "zone_name", "zoneName"),
                status=normalize_status(value(row, "status")) if value(row, "status") else "Available",
                private_ip=value(row, "cidr", "cidr_block", "cidrBlock"), tags=to_tag_dict(value(row, "tags")),
                raw_data=row, created_time=parse_datetime(value(row, "create_time", "createTime")),
            ) for row in rows if (
                value(row, "subnet_id", "subnetId", "id")
                and not self._is_system_predefined_subnet(row)
            )]
        return self._scan_regions(self.regions, scan)

    @classmethod
    def _is_system_predefined_subnet(cls, row: dict) -> bool:
        """Exclude BCE's per-region default subnet, not user BCC subnets."""
        name = str(value(row, "name", "subnet_name", "subnetName") or "").strip().casefold()
        return name in cls.SYSTEM_PREDEFINED_SUBNET_NAMES

    def get_dns(self) -> List[NormalizedResource]:
        rows = self._marker_pages(lambda marker: self._dns().list_zone(**self._page_args(marker)), "zones", "zoneList", "Zones")
        return [NormalizedResource(
            resource_type=ResourceType.DNS, instance_id=value(row, "name", "zoneName", "id"),
            instance_name=value(row, "name", "zoneName"), region="global", status=normalize_status(value(row, "status")),
            raw_data=row, created_time=parse_datetime(value(row, "createTime", "create_time")),
        ) for row in rows if value(row, "name", "zoneName", "id")]

    def get_k8s(self) -> List[NormalizedResource]:
        def scan(region: str):
            rows, page = [], 1
            while True:
                data = self._cce_list_clusters(region, page)
                cluster_page = value(data, "clusterPage", "cluster_page", default={}) or {}
                batch = value(cluster_page, "clusterList", "cluster_list", default=[]) or []
                rows.extend(as_dict(item) for item in batch)
                total = value(cluster_page, "totalCount", "total_count")
                if not batch or len(batch) < 100 or (total is not None and len(rows) >= int(total)):
                    break
                page += 1
            return [NormalizedResource(
                resource_type=ResourceType.K8S,
                instance_id=value(as_dict(value(row, "spec", default={})), "clusterID", "clusterId"),
                instance_name=value(as_dict(value(row, "spec", default={})), "clusterName", "cluster_name"),
                region=region,
                status=normalize_status(value(as_dict(value(row, "status", default={})), "status", "phase")),
                tags=to_tag_dict(value(as_dict(value(row, "spec", default={})), "tags")), raw_data=row,
                created_time=parse_datetime(value(row, "createdAt", "created_at")),
            ) for row in rows if value(as_dict(value(row, "spec", default={})), "clusterID", "clusterId")]
        return self._scan_regions(self._regions_for("cce"), scan)
