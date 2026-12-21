"""China Telecom Cloud provider using the CTYun EOP OpenAPI protocol."""
from __future__ import annotations

import base64
import hashlib
import hmac
import time
import uuid
from datetime import datetime, timezone
from typing import Any, List
from urllib.parse import quote, urlparse

import httpx

from app.models.enums import CloudType, ResourceType
from app.services.providers.base import CloudProvider, ConnectionTestResult, NormalizedResource
from app.services.providers.partial import PartialCloudProvider
from app.services.providers.status import normalize_status
from app.utils.parsing import join_ips, parse_datetime, to_tag_dict


class CtyunProvider(PartialCloudProvider, CloudProvider):
    cloud_type = CloudType.CTYUN
    DEFAULT_ENDPOINT = "https://ctecs-global.ctapi.ctyun.cn"
    ECS_PAGE_SIZE = 50
    PRODUCT_PATHS = {
        "regions": "/v4/region/list-regions",
        "ecs": "/v4/ecs/list-instances",
    }

    @property
    def endpoint(self) -> str:
        return str(
            self.provider_config.get("endpoint") or self.DEFAULT_ENDPOINT
        ).strip().rstrip("/")

    def _path(self, product: str) -> str:
        paths = self.provider_config.get("product_paths") or {}
        return str(paths.get(product) or self.PRODUCT_PATHS[product])

    @staticmethod
    def _hmac(key: bytes, message: str) -> bytes:
        return hmac.new(key, message.encode(), hashlib.sha256).digest()

    def _signed_headers(
        self, body: bytes, query: dict[str, Any] | None = None
    ) -> dict[str, str]:
        request_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        eop_date = now.strftime("%Y%m%dT%H%M%SZ")
        date = now.strftime("%Y%m%d")
        # EOP signs the sorted, percent-encoded query string.  This follows
        # the official example rather than an AWS-style canonical request.
        query_text = "&".join(
            f"{key}={quote(str(value))}"
            for key, value in sorted((query or {}).items())
        )
        body_hash = hashlib.sha256(body).hexdigest()
        # The EOP header block terminates with a newline; the signature
        # format then adds one more separator newline before the query.
        header_text = (
            f"ctyun-eop-request-id:{request_id}\n"
            f"eop-date:{eop_date}\n"
        )
        access_key = self.access_key.strip()
        secret_key = self.secret_key.strip()

        k_time = self._hmac(secret_key.encode(), eop_date)
        k_ak = self._hmac(k_time, access_key)
        k_date = self._hmac(k_ak, date)
        signature = base64.b64encode(
            self._hmac(k_date, f"{header_text}\n{query_text}\n{body_hash}")
        ).decode()
        authorization = (
            f"{access_key} Headers=ctyun-eop-request-id;eop-date "
            f"Signature={signature}"
        )
        return {
            "Content-Type": "application/json;charset=UTF-8",
            "ctyun-eop-request-id": request_id,
            "Eop-Date": eop_date,
            "Eop-Authorization": authorization,
        }

    def _post(self, path: str, payload: dict[str, Any]) -> dict:
        import json

        parsed_endpoint = urlparse(self.endpoint)
        hostname = (parsed_endpoint.hostname or "").lower()
        if parsed_endpoint.scheme != "https" or not (
            hostname == "ctyun.cn" or hostname.endswith(".ctyun.cn")
        ):
            raise ValueError("天翼云 API 网关必须是 ctyun.cn 的 HTTPS 地址")
        # Sign precisely the bytes transmitted to the EOP gateway.
        body = json.dumps(payload).encode("utf-8")
        response = httpx.post(
            f"{self.endpoint}{path}",
            content=body,
            headers=self._signed_headers(body),
            timeout=25,
        )
        if response.status_code in (401, 403):
            detail = response.text[:500]
            if response.status_code == 401:
                message = (
                    "天翼云 API 返回 401：AK/SK 无效、已禁用，或当前网关不接受该账号凭据"
                )
            else:
                message = "天翼云 API 返回 403：请确认 AK/SK、EOP 签名、服务权限和网关地址"
            raise PermissionError(
                message
                + (f"（{detail}）" if detail else "")
            )
        response.raise_for_status()
        data = response.json()
        code = data.get("statusCode") or data.get("code")
        if code not in (None, 0, "0", 200, "200", 800, "800"):
            raise RuntimeError(data.get("message") or data.get("msg") or str(data))
        return data

    def _get(
        self,
        endpoint: str,
        path: str,
        headers: dict[str, str] | None = None,
        query: dict[str, Any] | None = None,
    ) -> dict:
        parsed_endpoint = urlparse(endpoint)
        hostname = (parsed_endpoint.hostname or "").lower()
        if parsed_endpoint.scheme != "https" or not hostname.endswith(".ctyun.cn"):
            raise ValueError("天翼云 API 网关必须是 ctyun.cn 的 HTTPS 地址")
        signed = self._signed_headers(b"", query)
        signed.update(headers or {})
        response = httpx.get(
            f"{endpoint.rstrip('/')}{path}", params=query, headers=signed, timeout=25
        )
        if response.status_code in (401, 403):
            raise PermissionError(f"天翼云 API 返回 {response.status_code}: {response.text[:500]}")
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _result(data: dict) -> dict:
        result = data.get("returnObj") or data.get("return_object") or data.get("data") or {}
        return result if isinstance(result, dict) else {}

    def test_connection(self) -> ConnectionTestResult:
        start = time.monotonic()
        try:
            regions = self.regions
            self._post(
                self._path("ecs"),
                {"regionID": regions[0], "pageNo": 1, "pageSize": 1},
            )
            return ConnectionTestResult(
                True, "连接成功", latency_ms=int((time.monotonic() - start) * 1000)
            )
        except Exception as exc:  # noqa: BLE001
            return ConnectionTestResult(False, f"连接失败: {exc}")

    def discover_regions(self) -> List[str]:
        # The tenant-visible pool catalogue is a signed GET endpoint. It is
        # distinct from the regional ECS inventory POST endpoints.
        data = self._get(
            self.endpoint,
            self._path("regions"),
            query={"regionName": ""},
        )
        rows = self._result(data).get("regionList") or []
        self._region_names = {
            str(row.get('regionID') or row.get('regionId') or row.get('id')):
                str(row.get('regionName') or row.get('name') or row.get('regionID') or row.get('regionId') or row.get('id'))
            for row in rows if isinstance(row, dict) and (row.get('regionID') or row.get('regionId') or row.get('id'))
        }
        regions = [
            row.get("regionID") or row.get("regionId") or row.get("id")
            for row in rows if isinstance(row, dict)
        ]
        return [region for region in regions if region]

    def get_ecs(self) -> List[NormalizedResource]:
        def scan(region: str):
            out = []
            for page in range(1, 21):
                data = self._post(
                    self._path("ecs"),
                    {"regionID": region, "pageNo": page, "pageSize": self.ECS_PAGE_SIZE},
                )
                result = self._result(data)
                rows = result.get("results") or result.get("records") or result.get("list") or []
                for row in rows:
                    interfaces = row.get("networkInterfaces") or row.get("network_interfaces") or []
                    private_ips = []
                    for interface in interfaces:
                        private_ips.extend(interface.get("privateIpAddresses") or interface.get("private_ips") or [])
                    out.append(NormalizedResource(
                        resource_type=ResourceType.ECS,
                        instance_id=row.get("instanceID") or row.get("instanceId") or row.get("id"),
                        instance_name=row.get("displayName") or row.get("instanceName") or row.get("name"),
                        region=row.get("regionID") or row.get("regionId") or region,
                        zone=row.get("azName") or row.get("azNameID") or row.get("zoneId"),
                        status=normalize_status(row.get("instanceStatus") or row.get("status")),
                        public_ip=join_ips(row.get("publicIpAddresses") or row.get("public_ips") or []),
                        private_ip=join_ips(private_ips), tags=to_tag_dict(row.get("tags")),
                        raw_data=row, created_time=parse_datetime(row.get("createdTime") or row.get("createTime")),
                    ))
                if len(rows) < self.ECS_PAGE_SIZE:
                    break
            return out
        return self._scan_regions(self.regions, scan)

    # Product-specific EOP routes use separate service gateways. Do not guess
    # them against the ECS gateway: unsupported products stay empty until an
    # official endpoint/client is configured and therefore cannot poison a
    # full account sync with false 404 failures.
    def get_rds(self) -> List[NormalizedResource]: return []
    def get_redis(self) -> List[NormalizedResource]: return []
    def get_lb(self) -> List[NormalizedResource]: return []
    def get_eip(self) -> List[NormalizedResource]: return []
    def get_oss(self) -> List[NormalizedResource]: return []
    def get_vpc(self) -> List[NormalizedResource]:
        # The documented VPC route is not exposed by the default ECS gateway.
        # Keep the collector available for an explicitly supplied VPC gateway,
        # but do not turn a full account sync into a guaranteed 404.
        endpoint = str(
            (self.provider_config.get("product_endpoints") or {}).get("vpc") or ""
        ).strip().rstrip("/")
        if not endpoint:
            return []
        def scan(region: str):
            rows = []
            for page in range(1, 101):
                data = self._get(endpoint, "/v3/vpc/describe", query={"pageNum": page, "pageSize": 100, "regionId": region})
                result = data.get("returnObj") or {}
                batch = (result.get("list") if isinstance(result, dict) else []) or []
                rows.extend(batch)
                total = result.get("total") if isinstance(result, dict) else None
                if len(batch) < 100 or (total is not None and len(rows) >= int(total)):
                    break
            return [NormalizedResource(
                resource_type=ResourceType.VPC, instance_id=row.get("vpcOid") or row.get("vpcId"),
                instance_name=row.get("vpcName") or row.get("name") or row.get("vpcOid") or row.get("vpcId"),
                region=region, status=normalize_status(row.get("status") or "Available"),
                private_ip=row.get("cidr") or row.get("vpcIp"), raw_data=row,
            ) for row in rows if row.get("vpcOid") or row.get("vpcId")]
        return self._scan_regions(self.regions, scan)
    def get_security_group(self) -> List[NormalizedResource]: return []
    def get_k8s(self) -> List[NormalizedResource]: return []
    def get_disk(self) -> List[NormalizedResource]: return []
