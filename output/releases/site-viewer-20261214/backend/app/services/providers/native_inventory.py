"""Supplement dedicated collectors with vendor-wide inventory, without enabling services."""
from __future__ import annotations
from app.models.enums import ResourceType
from app.services.providers.inventory_api import aliyun_rpc, huawei_get, safe_error
from app.services.providers.native_types import native_type_code
from app.services.providers.sdk_utils import as_dict
from app.utils.parsing import parse_datetime,to_tag_dict,join_ips

MAX_PAGES=10000
# Canonical aliases avoid importing the same resource under a second type.
ALIASES={
 'aliyun':{'ACS::ECS::Instance':'ECS','ACS::RDS::DBInstance':'RDS','ACS::KVStore::DBInstance':'REDIS','ACS::SLB::LoadBalancer':'LB','ACS::VPC::EIP':'EIP','ACS::OSS::Bucket':'OSS','ACS::VPC::VPC':'VPC','ACS::ECS::SecurityGroup':'SECURITY_GROUP','ACS::ACK::Cluster':'K8S','ACS::ECS::Disk':'DISK','ACS::ECS::Snapshot':'SNAPSHOT','ACS::ECS::Image':'IMAGE','ACS::VPC::VSwitch':'SUBNET','ACS::Domain::Domain':'DOMAIN','ACS::Alidns::Domain':'DNS'},
 'huawei':{'ecs.cloudservers':'ECS','rds.instances':'RDS','dcs.instances':'REDIS','elb.loadbalancers':'LB','vpc.publicips':'EIP','obs.buckets':'OSS','vpc.vpcs':'VPC','vpc.securityGroups':'SECURITY_GROUP','cce.clusters':'K8S','evs.volumes':'DISK','evs.snapshots':'SNAPSHOT','ims.images':'IMAGE','vpc.subnets':'SUBNET','dns.publiczones':'DNS'},
 'tencent':{'QCS::CVM::Instance':'ECS','QCS::CDB::DBInstance':'RDS','QCS::REDIS::Instance':'REDIS','QCS::CLB::LoadBalancer':'LB','QCS::VPC::EIP':'EIP','QCS::COS::Bucket':'OSS','QCS::VPC::Vpc':'VPC','QCS::VPC::SecurityGroup':'SECURITY_GROUP','QCS::TKE::Cluster':'K8S','QCS::CBS::Disk':'DISK','QCS::CBS::Snapshot':'SNAPSHOT','QCS::CVM::Image':'IMAGE','QCS::VPC::Subnet':'SUBNET','QCS::DNSPOD::Domain':'DNS','QCS::DOMAIN::Domain':'DOMAIN'},
 'volcengine':{'ecs:instance':'ECS','rds_mysql:instance':'RDS','redis:instance':'REDIS','clb:loadbalancer':'LB','vpc:eip':'EIP','tos:bucket':'OSS','vpc:vpc':'VPC','vpc:securitygroup':'SECURITY_GROUP','vke:cluster':'K8S','ecs:volume':'DISK','ecs:snapshot':'SNAPSHOT','ecs:image':'IMAGE','vpc:subnet':'SUBNET'},
}

def canonical_type(cloud,native):
    mapping={k.lower():v for k,v in ALIASES.get(cloud,{}).items()}
    return ResourceType(mapping[native.lower()]) if native.lower() in mapping else native_type_code(cloud,native)


def _catalog(provider,native,label=None,service=None):
    cloud=provider.cloud_type.value
    return {'native_type':native,'resource_type':canonical_type(cloud,native).value,'label':label or native,
            'service':service or native.split('::')[1] if '::' in native else service or native.split('.')[0],
            'source':'native_inventory','status':'catalog_only','resource_count':None,'message':'类型目录不代表已开通服务或已授予读取权限'}


def _all_pages(call,rows_key,token_key='NextToken'):
    rows=[];token=None;seen=set()
    for _ in range(MAX_PAGES):
        data=call(token);batch=data.get(rows_key) or []
        if isinstance(batch,dict):batch=batch.get('Resource') or []
        rows.extend(batch)
        token=data.get(token_key)
        if not token:return rows
        if token in seen:raise RuntimeError('resource inventory pagination token repeated')
        seen.add(token)
    raise RuntimeError('resource inventory pagination safety limit reached')


def collect_native_inventory(provider):
    from app.services.providers.base import CloudProvider,NormalizedResource
    cloud=provider.cloud_type.value
    catalogue=[];rows=[]
    provider._native_catalog=[]
    try:
        if cloud=='aliyun':
            data=aliyun_rpc(provider,'resourcecenter','2022-12-01','ListResourceTypes',{'AcceptLanguage':'zh-CN','Query.1':'ResourceType','Query.2':'ProductName','Query.3':'ResourceTypeName'})
            catalogue=[_catalog(provider,r['ResourceType'],(r.get('ProductName','')+' / '+r.get('ResourceTypeName','')).strip(' /') or r['ResourceType'],r.get('ProductName')) for r in data.get('ResourceTypes') or [] if r.get('ResourceType')]
            provider._native_catalog=catalogue
            rows=_all_pages(lambda token:aliyun_rpc(provider,'resourcecenter','2022-12-01','SearchResources',{'MaxResults':500,'NextToken':token}),'Resources')
        elif cloud=='tencent':
            from tencentcloud.config.v20220802.config_client import ConfigClient
            from tencentcloud.config.v20220802.models import ListDiscoveredResourcesRequest
            import json
            client=provider._client(ConfigClient,'')
            def call(token):
                request=ListDiscoveredResourcesRequest();request.MaxResults=100;request.NextToken=token
                return json.loads(client.ListDiscoveredResources(request).to_json_string())
            rows=_all_pages(call,'Items')
            rows=[r for r in rows if r.get('ResourceDelete')!=1]
        elif cloud=='volcengine':
            from volcenginesdkresourcecenter import RESOURCECENTERApi,ListResourceTypesRequest,SearchResourcesRequest
            from volcenginesdkcore import ApiClient
            client=RESOURCECENTERApi(ApiClient(provider._configuration('cn-beijing')))
            data=as_dict(client.list_resource_types(ListResourceTypesRequest()))
            catalogue=[_catalog(provider,r.get('service','')+':'+r['resource_type'],r.get('resource_type_name'),r.get('service_name') or r.get('service')) for r in data.get('resource_types') or [] if r.get('resource_type')]
            provider._native_catalog=catalogue
            rows=_all_pages(lambda token:as_dict(client.search_resources(SearchResourcesRequest(max_results=100,next_token=token))),'resources','next_token')
        elif cloud=='huawei':
            from huaweicloudsdkiam.v3 import KeystoneListAuthDomainsRequest
            domains=as_dict(provider._iam().keystone_list_auth_domains(KeystoneListAuthDomainsRequest())).get('domains') or []
            if not domains:raise RuntimeError('IAM did not return an account domain ID')
            if len(domains)!=1:raise RuntimeError('IAM returned multiple account domains; configure domain_id explicitly')
            domain_id=str(provider.provider_config.get('domain_id') or domains[0]['id'])
            import re
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,36}',domain_id):raise ValueError('invalid Huawei account domain ID')
            prefix=f'/v1/resource-manager/domains/{domain_id}'
            for offset in range(0,100000,200):
                data=huawei_get(provider,'rms',prefix+'/providers',{'offset':offset,'limit':200})
                batch=data.get('resource_providers') or []
                for service in batch:
                    for r in service.get('resource_types') or []:
                        native=service['provider']+'.'+r['name']
                        catalogue.append(_catalog(provider,native,service.get('display_name',service['provider'])+' / '+r.get('display_name',r['name']),service['provider']))
                if len(batch)<200 or offset+len(batch)>=data.get('total_count',100000):break
            provider._native_catalog=catalogue
            marker=None;seen=set()
            for _ in range(MAX_PAGES):
                data=huawei_get(provider,'rms',prefix+'/all-resources',{'limit':200,**({'marker':marker} if marker else {})})
                rows.extend(data.get('resources') or [])
                marker=(data.get('page_info') or {}).get('next_marker')
                if not marker:break
                if marker in seen:raise RuntimeError('RMS pagination marker repeated')
                seen.add(marker)
            else:raise RuntimeError('RMS pagination safety limit reached')
        else:
            return provider._unconnected_optional('跨服务资源清单')
    except Exception as exc:
        message=safe_error(provider,exc)
        for entry in provider._native_catalog:
            entry.update(status='not_enabled' if any(t in message.lower() for t in ('servicenotenabled','not enabled','notactivated','not activated')) else 'access_denied' if any(t in message.lower() for t in ('403','accessdenied','unauthorized','forbidden','permission')) else 'unavailable',message=message)
        if cloud == 'volcengine' and message.partition(':')[0].strip() == 'ServiceNotEnabled':
            provider._region_scan_skips.append(('全部区域', '火山引擎资源中心服务未开通，未查询跨服务资源清单'))
            return []
        raise RuntimeError(message) from None
    out=[];counts={};known={entry['native_type']:entry for entry in catalogue};seen_ids=set()
    for row in rows:
        if cloud=='huawei':native=str(row.get('provider',''))+'.'+str(row.get('type',''))
        elif cloud=='volcengine':native=str(row.get('service',''))+':'+str(row.get('resource_type',''))
        else:native=str(row.get('ResourceType') or '')
        if not native or native in ('.',':'):raise ValueError('inventory resource has no native resource type')
        entry=known.setdefault(native,_catalog(provider,native))
        counts[native]=counts.get(native,0)+1
        rtype=canonical_type(cloud,native)
        if isinstance(rtype,ResourceType):
            collector=provider.collectors().get(rtype)
            # Supplement unconnected product families while preserving dedicated API facts.
            if not collector or not collector.__func__.__qualname__.startswith('CloudProvider.get_') or rtype not in {ResourceType.DISK,ResourceType.SNAPSHOT,ResourceType.IMAGE}:
                continue
        rid=row.get('ResourceId') or row.get('resource_id') or row.get('id')
        if not rid:raise ValueError('inventory resource has no resource ID')
        if (rtype.value,str(rid)) in seen_ids:continue
        seen_ids.add((rtype.value,str(rid)))
        region=row.get('RegionId') or row.get('ResourceRegion') or row.get('region') or row.get('region_id') or 'global'
        out.append(NormalizedResource(resource_type=rtype,instance_id=str(rid),
            instance_name=row.get('ResourceName') or row.get('resource_name') or row.get('name') or str(rid),
            region=region,status=row.get('ResourceStatus') or row.get('status') or 'Unreported',
            public_ip=join_ips(row.get('public_ip_address') or []),private_ip=join_ips(row.get('private_ip_address') or []),
            tags=to_tag_dict(row.get('Tags') or row.get('tags')),created_time=parse_datetime(row.get('CreateTime') or row.get('ResourceCreateTime') or row.get('create_time') or row.get('created')),
            raw_data={**row,'native_resource_type':native,'inventory_source':'native_inventory'}))
    provider._native_catalog=list(known.values())
    for entry in provider._native_catalog:
        count=counts.get(entry['native_type'],0)
        entry.update(status='observed' if count else 'not_observed',resource_count=count,
                     message='跨服务资源清单的可见结果；不替代专用采集器，不据此推断服务未开通或权限完整')
    return out
