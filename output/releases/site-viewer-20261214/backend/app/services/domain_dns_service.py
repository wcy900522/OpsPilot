"""Operate on a registered domain's matching public DNS zone."""
from __future__ import annotations

import re

from aliyunsdkcore.acs_exception.exceptions import ClientException, ServerException
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, CloudProviderError, ConflictError, NotFoundError
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import CloudType, ResourceType
from app.models.user import User
from app.schemas.cloud_resource_center import DnsRecordCreate, DnsRecordCreated, DnsRecordOut, DomainDnsRecordsOut
from app.schemas.common import Page
from app.services.providers import provider_from_account
from app.services.providers.domain_inventory import name_servers
from app.services.providers.inventory_api import aliyun_rpc
from app.services.rbac_service import RBACService

_ZONE_NAME = func.lower(func.rtrim(CloudResource.instance_name, "."))
_ACTIVE_ALIYUN_ZONES = (
    CloudResource.cloud_type == CloudType.ALIYUN.value,
    CloudResource.resource_type == ResourceType.DNS.value,
    CloudResource.inventory_state == "active",
)


def domain_dns_inventory(db: Session, domains: list[CloudResource], resource_ids: set[int] | None) -> dict:
    """Read record counts from the matching DNS inventory in one query per page."""
    domain_keys = {
        row.id: (row.account_id, row.instance_name.rstrip(".").lower())
        for row in domains
        if row.resource_type == ResourceType.DOMAIN.value and row.cloud_type == CloudType.ALIYUN.value
        and row.inventory_state == "active" and row.instance_name
    }
    if not domain_keys:
        return {}

    zones = db.execute(select(
        CloudResource.id, CloudResource.account_id, _ZONE_NAME,
        CloudResource.raw_data["RecordCount"].as_string(), CloudResource.sync_time,
    ).where(*_ACTIVE_ALIYUN_ZONES, tuple_(CloudResource.account_id, _ZONE_NAME).in_(set(domain_keys.values()))))
    counts = {}
    for zone_id, account_id, name, count, synced_at in zones:
        key = (account_id, name)
        # Any duplicate match is ambiguous, including a zone outside the user's scope.
        if key in counts or (resource_ids is not None and zone_id not in resource_ids):
            counts[key] = None
            continue
        count_text = str(count)
        counts[key] = {"dns_record_count": int(count_text), "dns_synced_at": synced_at} if count_text.isascii() and count_text.isdecimal() else None
    return {domain_id: counts[key] for domain_id, key in domain_keys.items() if counts.get(key) is not None}


def _matching_zone(db: Session, user: User, resource_id: int):
    RBACService.require_resource_access(db, user, resource_id, "view")
    domain = db.get(CloudResource, resource_id)
    if domain is None or domain.resource_type != ResourceType.DOMAIN.value or domain.inventory_state != "active":
        raise NotFoundError("有效的注册域名不存在")
    if domain.cloud_type != CloudType.ALIYUN.value:
        return None, "该云厂商暂未接入解析记录管理。"
    if not domain.instance_name:
        return None, "域名库存缺少名称，请刷新云账号同步。"

    zones = db.scalars(select(CloudResource).where(
        *_ACTIVE_ALIYUN_ZONES,
        CloudResource.account_id == domain.account_id,
        _ZONE_NAME == domain.instance_name.rstrip(".").lower(),
    ).limit(2)).all()
    if not zones:
        return None, "同一云账号暂无匹配的公网 DNS 托管域，请核对实际托管方与同步结果。"
    if len(zones) > 1:
        return None, "同一云账号存在多条托管域记录，请核对库存。"

    zone = zones[0]
    RBACService.require_resource_access(db, user, zone.id, "view")
    return zone, None


def _provider_for_zone(db: Session, zone: CloudResource):
    account = db.get(CloudAccount, zone.account_id)
    if account is None or account.cloud_type != CloudType.ALIYUN.value:
        raise ConflictError("托管域关联的云账号不可用。")
    return provider_from_account(account)


def _aliyun_dns(provider, action: str, params: dict, *, write: bool = False) -> dict:
    try:
        return aliyun_rpc(provider, "alidns", "2015-01-09", action, params,
                          method="POST" if write else "GET", timeout=8, auto_retry=False)
    except ServerException as error:
        code = str(error.error_code or "")
        suffix = f"（{code}）" if re.fullmatch(r"[\w.-]{1,80}", code, re.ASCII) else ""
        lowered = code.lower()
        if error.http_status in {401, 403} or any(token in lowered for token in ("forbidden", "denied", "nopermission")):
            raise CloudProviderError(f"阿里云账号缺少此 DNS 操作权限或凭据不可用{suffix}。") from error
        if write and ("duplicate" in lowered or "conflict" in lowered):
            raise ConflictError(f"解析记录重复或与现有记录冲突{suffix}。") from error
        if write and error.http_status == 400:
            raise AppException(f"阿里云拒绝新增解析{suffix}，请核对记录参数和 DNS 套餐限制。", status_code=422) from error
        message = "新增结果暂无法确认，请刷新解析记录后再操作" if write else "阿里云 DNS 查询失败，请稍后重试"
        raise CloudProviderError(f"{message}{suffix}。") from error
    except (ClientException, OSError, ValueError) as error:
        message = "新增结果暂无法确认，请刷新解析记录后再操作。" if write else "阿里云 DNS 查询失败，请稍后重试。"
        raise CloudProviderError(message) from error


def list_dns_records(db: Session, user: User, resource_id: int, *, page: int, page_size: int) -> DomainDnsRecordsOut:
    zone, reason = _matching_zone(db, user, resource_id)
    if zone is None:
        return DomainDnsRecordsOut(reason=reason)

    provider = _provider_for_zone(db, zone)
    data = _aliyun_dns(provider, "DescribeDomainRecords", {
        "DomainName": zone.instance_name.rstrip("."), "PageNumber": page, "PageSize": page_size,
    })
    try:
        total = int(data["TotalCount"])
        records = [DnsRecordOut(
            id=str(item["RecordId"]), host=item["RR"], type=item["Type"], value=item["Value"],
            ttl=item.get("TTL"), priority=item.get("Priority"), line=item.get("Line"),
            enabled={"enable": True, "disable": False}.get(str(item.get("Status", "")).lower()),
        ) for item in (data.get("DomainRecords") or {}).get("Record", [])]
        if total < len(records):
            raise ValueError("Invalid total")
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise CloudProviderError("阿里云返回的解析列表无法识别。") from error

    return DomainDnsRecordsOut(
        records=Page.create(records, total=total, page=page, page_size=page_size),
        can_create=RBACService.check_permission(db, user.id, "cloud_resource", "update")
        and RBACService.check_resource_access(db, user, zone.id, "admin"),
    )


def add_dns_record(db: Session, user: User, resource_id: int, payload: DnsRecordCreate) -> DnsRecordCreated:
    zone, reason = _matching_zone(db, user, resource_id)
    if zone is None:
        raise ConflictError(reason)
    RBACService.require_resource_access(db, user, zone.id, "admin")
    provider = _provider_for_zone(db, zone)
    name = zone.instance_name.rstrip(".")
    delegation = _aliyun_dns(provider, "DescribeDomainNs", {"DomainName": name})
    current = set(name_servers(delegation.get("DnsServers")))
    assigned = set(name_servers(delegation.get("ExpectDnsServers")))
    if not current or not assigned:
        raise ConflictError("暂无法核验权威 DNS，请在阿里云核对域名委派后再试。")
    if current != assigned:
        raise ConflictError("当前权威 DNS 与该托管域分配的 DNS 服务器不一致，请在实际托管方添加记录。")

    result = _aliyun_dns(provider, "AddDomainRecord", {
        "DomainName": name, "RR": payload.host, "Type": payload.type, "Value": payload.value,
        "TTL": payload.ttl, "Priority": payload.priority, "Line": "default",
    }, write=True)
    if not result.get("RecordId"):
        raise CloudProviderError("云端未返回记录编号，请刷新解析记录后核对新增结果。")
    return DnsRecordCreated(record_id=str(result["RecordId"]), request_id=result.get("RequestId"))
