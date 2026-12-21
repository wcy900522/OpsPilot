"""Global DNS zones and registered domains. No create/modify API is invoked."""
from __future__ import annotations
from datetime import datetime

from app.models.enums import ResourceType
from app.services.providers.inventory_api import aliyun_rpc, huawei_get, volc_get
from app.services.providers.sdk_utils import as_dict
from app.utils.parsing import parse_datetime

MAX_PAGES = 10000


def name_servers(value):
    if isinstance(value, dict):
        value = value.get('DnsList') or value.get('Dns') or value.get('DnsServer') or value.get('ExpectDnsServer')
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(
        name.strip().rstrip('.').lower()
        for item in value if isinstance(item, str)
        for name in item.split(',') if name.strip().strip('.')
    ))


def _registration_date(*values):
    for value in values:
        if isinstance(value, str) and len(value) == 10:
            parsed = parse_datetime(value)
            if parsed is not None:
                return parsed.date().isoformat()
        parsed = parse_datetime(int(value) if isinstance(value, str) and value.isdecimal() else value)
        if parsed is None and isinstance(value, str):
            try:
                parsed = datetime.strptime(value, '%b %d,%Y %H:%M:%S')
            except ValueError:
                continue
        if parsed is not None and parsed.year > 1970:
            return parsed.isoformat()
    return None


def registered_domain_summary(raw):
    auto_renew = raw.get('AutoRenewEnabled')
    if type(auto_renew) is not bool:
        auto_renew = raw.get('is_auto_renew')
    if type(auto_renew) is not bool:
        auto_renew = {'0': False, '1': True, '2': False}.get(str(raw.get('AutoRenew')))
    if auto_renew is None:
        auto_renew = {'0': False, '1': True}.get(str(raw.get('auto_renew')))
    return {
        'registered_at': _registration_date(raw.get('RegistrationDateLong'), raw.get('RegistrationDate'), raw.get('CreationDate'), raw.get('register_date'), raw.get('register_time')),
        'expires_at': _registration_date(raw.get('ExpirationDateLong'), raw.get('ExpirationDate'), raw.get('expire_date'), raw.get('expired_time')),
        'name_servers': name_servers(raw.get('DnsList') or raw.get('DnsServers') or raw.get('ns_list')),
        'auto_renew': auto_renew,
    }


def domain_status(row, source):
    """Read the domain API's own state, preserving absent-state semantics."""
    if source == "QueryDomainList":
        # Alibaba QueryDomainList documents 1=renewal due, 2=redemption due,
        # 3=normal; ExpirationDateStatus 2 explicitly means expired.
        state = str(row.get("DomainStatus") or "")
        if state == "2":
            return "RedemptionDue"
        if str(row.get("ExpirationDateStatus")) == "2":
            return "Expired"
        if state:
            return {"1": "RenewalDue", "3": "Normal"}.get(state, "Unknown")
    return str(row.get("Status") or row.get("status") or "Unreported")


def _domain_rows(rows, kind, *, id_keys, name_keys, region='global', source, created_keys=()):
    from app.services.providers.base import NormalizedResource
    result = []
    for native in rows:
        row = as_dict(native)
        name = next((row.get(k) for k in name_keys if row.get(k)), None)
        rid = next((row.get(k) for k in id_keys if row.get(k)), None) or name
        if not rid:
            raise ValueError(f'{source} returned domain without an identifier')
        # Never invent a lifecycle state or a region for a global product.
        result.append(NormalizedResource(resource_type=kind, instance_id=str(rid),
            instance_name=str(name or rid), region=region,
            status=domain_status(row, source),
            raw_data={**row,'inventory_source':source,'domain_kind':'registered' if kind==ResourceType.DOMAIN else 'dns_zone'},
            created_time=parse_datetime(next((row.get(k) for k in created_keys if row.get(k)),None))))
    return result


def collect_domains(provider, registered=False):
    cloud = provider.cloud_type.value
    kind = ResourceType.DOMAIN if registered else ResourceType.DNS
    rows=[]
    if cloud == 'aliyun':
        action = 'QueryDomainList' if registered else 'DescribeDomains'
        for page in range(1, MAX_PAGES+1):
            data = aliyun_rpc(provider, 'domain' if registered else 'alidns', '2018-01-29' if registered else '2015-01-09', action,
                              {'PageNum' if registered else 'PageNumber':page,'PageSize':100})
            batch = (data.get('Data') or {}).get('Domain',[]) if registered else (data.get('Domains') or {}).get('Domain',[])
            rows.extend(batch)
            total = data.get('TotalItemNum' if registered else 'TotalCount')
            if (total is not None and len(rows)>=int(total)) or len(batch)<100:break
        else:raise RuntimeError(action+' pagination safety limit reached')
        return _domain_rows(rows,kind,id_keys=('InstanceId','DomainId','DomainName'),name_keys=('DomainName',),source=action,created_keys=('RegistrationDate','CreateTime'))
    if cloud == 'tencent':
        if registered:
            from tencentcloud.domain.v20180808.domain_client import DomainClient
            from tencentcloud.domain.v20180808.models import DescribeDomainNameListRequest as Request
            client=provider._client(DomainClient,'')
            action=client.DescribeDomainNameList;key='DomainSet'
        else:
            from tencentcloud.dnspod.v20210323.dnspod_client import DnspodClient
            from tencentcloud.dnspod.v20210323.models import DescribeDomainListRequest as Request
            client=provider._client(DnspodClient,'')
            action=client.DescribeDomainList;key='DomainList'
        for page in range(MAX_PAGES):
            request=Request();request.Offset=page*100;request.Limit=100
            import json
            data=json.loads(action(request).to_json_string());batch=data.get(key) or [];rows.extend(batch)
            total=data.get('TotalCount') if registered else (data.get('DomainCountInfo') or {}).get('AllTotal')
            if (total is not None and len(rows)>=int(total)) or len(batch)<100:break
        else:raise RuntimeError('domain pagination safety limit reached')
        return _domain_rows(rows,kind,id_keys=('DomainId','Id','DomainName','Name'),name_keys=('DomainName','Name'),source='domain' if registered else 'dnspod',created_keys=('CreationDate','CreatedOn'))
    if cloud == 'huawei':
        for page in range(MAX_PAGES):
            data=huawei_get(provider,'domain' if registered else 'dns','/v2/domains' if registered else '/v2/zones',
                            {'offset':page*200,'limit':200,**({} if registered else {'type':'public'})})
            batch=data.get('domains' if registered else 'zones') or [];rows.extend(batch)
            total=data.get('total') if registered else (data.get('metadata') or {}).get('total_count')
            if (total is not None and len(rows)>=int(total)) or len(batch)<200:break
        else:raise RuntimeError('Huawei domain pagination safety limit reached')
        return _domain_rows(rows,kind,id_keys=('id','domain_name','name'),name_keys=('domain_name','name'),source='domains' if registered else 'dns',created_keys=('register_date','created_at'))
    if cloud == 'volcengine':
        if registered:
            for page in range(1,MAX_PAGES+1):
                data=volc_get(provider,'domain_openapi','2022-12-12','ListDomains',{'page_number':page,'page_size':50},'domain-openapi.volcengineapi.com')
                batch=data.get('domain_info_list') or [];rows.extend(batch)
                if len(batch)<50 or (data.get('total') is not None and len(rows)>=int(data['total'])):break
            else:raise RuntimeError('Volcengine domain pagination safety limit reached')
        else:
            from volcenginesdkdns import DNSApi,ListZonesRequest
            from volcenginesdkcore import ApiClient
            client=DNSApi(ApiClient(provider._configuration('cn-beijing')))
            for page in range(1,MAX_PAGES+1):
                data=as_dict(client.list_zones(ListZonesRequest(page_number=page,page_size=100)))
                batch=data.get('zones') or [];rows.extend(batch)
                if len(batch)<100 or (data.get('total') is not None and len(rows)>=int(data['total'])):break
            else:raise RuntimeError('Volcengine DNS pagination safety limit reached')
        return _domain_rows(rows,kind,id_keys=('id','zid','zone_id','instance_no','domain'),name_keys=('domain','zone_name','name'),source='domain_openapi' if registered else 'dns',created_keys=('created_at','create_time'))
    if cloud == 'baidu' and not registered:
        client = provider._dns()
        marker=None
        for _ in range(MAX_PAGES):
            data=provider._response_body(client.list_zone(**provider._page_args(marker)));batch=data.get('zones') or data.get('zoneList') or data.get('zone_list') or [];rows.extend(batch)
            next_marker=data.get('nextMarker') or data.get('next_marker')
            if not (data.get('isTruncated') or data.get('is_truncated')) and not next_marker:break
            if not next_marker or next_marker==marker:raise RuntimeError('Baidu DNS invalid pagination marker')
            marker=next_marker
        else:raise RuntimeError('Baidu DNS pagination safety limit reached')
        return _domain_rows(rows,kind,id_keys=('id','name','zone_name'),name_keys=('name','zone_name'),source='dns',created_keys=('create_time',))
    return provider._unconnected_optional('域名注册' if registered else 'DNS 托管域名')
