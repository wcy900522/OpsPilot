"""Resource coverage must distinguish empty, inaccessible and unconnected services."""
from types import SimpleNamespace
import json,logging
import pytest
from sqlalchemy import select,func
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.resource_type_catalog import CloudResourceTypeCatalog
from app.models.enums import ResourceType
from app.services.providers import build_provider
from app.services.providers.base import CollectResult,NormalizedResource
from app.services.providers import domain_inventory,native_inventory
from app.services.providers.native_types import native_type_code
from app.services.providers.resource_catalog import build_scan_catalog
from app.services.providers.inventory_api import _SdkCredentialFilter,safe_error
from app.services.resource_catalog_service import record_scan_catalog,list_scan_catalog


def test_aliyun_dns_is_global_and_has_no_region_discovery_dependency(monkeypatch):
    provider=build_provider('aliyun','ak','sk')
    monkeypatch.setattr(provider,'discover_regions',lambda:(_ for _ in ()).throw(AssertionError('not regional')))
    calls=[]
    def rpc(*args):
        calls.append(args)
        return {'TotalCount':1,'Domains':{'Domain':[{'DomainId':'dns-1','DomainName':'example.test','DnsServers':{'DnsServer':['ns1.example.test']}}]}}
    monkeypatch.setattr(domain_inventory,'aliyun_rpc',rpc)
    resource=provider.get_dns()[0]
    assert (resource.resource_type,resource.instance_name,resource.region)==(ResourceType.DNS,'example.test','global')
    assert calls[0][3]=='DescribeDomains'
    assert resource.raw_data['domain_kind']=='dns_zone'


def test_registered_domains_read_every_page_and_stay_separate_from_dns(monkeypatch):
    provider=build_provider('aliyun','ak','sk');pages=[]
    def rpc(p,product,version,action,params):
        pages.append(params['PageNum'])
        n=100 if params['PageNum']==1 else 1
        return {'TotalItemNum':101,'Data':{'Domain':[{'DomainName':f"d{params['PageNum']}-{i}.test",'InstanceId':f"reg-{params['PageNum']}-{i}",'ExpirationDate':'2027-01-01'} for i in range(n)]}}
    monkeypatch.setattr(domain_inventory,'aliyun_rpc',rpc)
    resources=provider.get_domain()
    assert pages==[1,2] and len(resources)==101
    assert all(r.resource_type==ResourceType.DOMAIN and r.raw_data['domain_kind']=='registered' for r in resources)
    assert resources[0].raw_data['ExpirationDate']=='2027-01-01'


def test_huawei_domain_endpoint_is_singular(monkeypatch):
    provider=build_provider('huawei','ak','sk');calls=[]
    monkeypatch.setattr(domain_inventory,'huawei_get',lambda p,service,path,params:(calls.append((service,path)) or {'domains':[],'total':0}))
    assert provider.get_domain()==[]
    assert calls==[('domain','/v2/domains')]


def test_huawei_dns_offset_pagination(monkeypatch):
    provider=build_provider('huawei','ak','sk');offsets=[]
    def get(p,service,path,params):
        offsets.append(params['offset']);n=200 if params['offset']==0 else 1
        return {'zones':[{'id':str(params['offset']+i),'name':f"z{params['offset']+i}.test."} for i in range(n)],'metadata':{'total_count':201}}
    monkeypatch.setattr(domain_inventory,'huawei_get',get)
    assert len(provider.get_dns())==201 and offsets==[0,200]


def test_native_inventory_deduplicates_dedicated_types_and_keeps_zero_types(monkeypatch):
    provider=build_provider('aliyun','ak','sk')
    def rpc(p,product,version,action,params):
        if action=='ListResourceTypes':return {'ResourceTypes':[{'ResourceType':t,'ProductName':'云服务','ResourceTypeName':t} for t in ['ACS::Domain::Domain','ACS::Alidns::Domain','ACS::VPC::RouteTable','ACS::Unused::Service']]}
        return {'Resources':[{'ResourceType':t,'ResourceId':str(i),'ResourceName':'resource','RegionId':'cn-hangzhou'} for i,t in enumerate(['ACS::Domain::Domain','ACS::Alidns::Domain','ACS::VPC::RouteTable'])]}
    monkeypatch.setattr(native_inventory,'aliyun_rpc',rpc)
    resources=provider.get_native_inventory()
    assert len(resources)==1
    assert resources[0].raw_data['native_resource_type']=='ACS::VPC::RouteTable'
    assert resources[0].resource_type.value==native_type_code('aliyun','ACS::VPC::RouteTable')
    unused=next(c for c in provider._native_catalog if c['native_type']=='ACS::Unused::Service')
    assert unused['status']=='not_observed' and unused['resource_count']==0


def test_permission_failure_retains_native_type_directory_without_fake_zero(monkeypatch):
    provider=build_provider('aliyun','private-ak','private-sk')
    def rpc(p,product,version,action,params):
        if action=='ListResourceTypes':return {'ResourceTypes':[{'ResourceType':'ACS::Test::Type'}]}
        raise PermissionError('403 AccessDenied private-ak private-sk')
    monkeypatch.setattr(native_inventory,'aliyun_rpc',rpc)
    with pytest.raises(RuntimeError,match='403 AccessDenied') as exc:provider.get_native_inventory()
    assert 'private-ak' not in str(exc.value) and 'private-sk' not in str(exc.value)
    assert provider._native_catalog[0]['status']=='access_denied'
    assert provider._native_catalog[0]['resource_count'] is None


def test_repeated_pagination_token_does_not_silently_truncate():
    with pytest.raises(RuntimeError,match='repeated'):
        native_inventory._all_pages(lambda token:{'Resources':[{'id':'r'}],'NextToken':'same'},'Resources')


def test_native_type_storage_keys_are_stable_bounded_and_cloud_scoped():
    native='VeryLong::Resource::'+('Name'*60)
    code=native_type_code('volcengine',native)
    assert len(code)<=32 and code==native_type_code('volcengine',native)
    assert code!=native_type_code('aliyun',native)


def test_not_scanned_optional_type_has_unknown_count_not_zero():
    provider=build_provider('aliyun','ak','sk')
    result=CollectResult(scanned_types={'DNS'},incomplete_types={'DNS'},notices={'DNS':'未查询'})
    rows=build_scan_catalog(provider,result)
    dns=next(r for r in rows if r['native_type']=='DNS')
    assert dns['status']=='not_scanned' and dns['resource_count'] is None
    assert next(r for r in rows if r['native_type']=='DOMAIN')['resource_count'] is None


def test_sdk_http_log_redacts_signatures_and_access_key_ids():
    record=logging.LogRecord('aliyunsdkcore.client',logging.ERROR,'x',1,'Request: https://example.test/?AccessKeyId=secret-ak&Signature=secret-sig&Action=Read',(),None)
    _SdkCredentialFilter().filter(record)
    assert 'secret-ak' not in record.msg and 'secret-sig' not in record.msg
    assert 'Action=Read' in record.msg


def _account(db,name):
    account=CloudAccount(name=name,cloud_type='aliyun',access_key='encrypted',secret_key='encrypted');db.add(account);db.flush();return account

def _entry(native='DNS',count=0):
    return {'native_type':native,'resource_type':native,'label':native,'service':'dns','source':'product_api','status':'empty','resource_count':count,'message':'已查询'}


def test_catalogue_does_not_create_resources_and_retains_missing_types(db):
    account=_account(db,'catalog')
    record_scan_catalog(db,account,[_entry(),_entry('DOMAIN')]);db.flush()
    assert db.scalar(select(func.count()).select_from(CloudResource))==0
    record_scan_catalog(db,account,[_entry()]);db.flush()
    rows=list(db.scalars(select(CloudResourceTypeCatalog)))
    assert len(rows)==2
    stale=next(r for r in rows if r.native_type=='DOMAIN')
    assert stale.status=='not_scanned' and stale.resource_count is None


def test_catalogue_scope_hides_other_accounts_and_whole_account_counts(db):
    first=_account(db,'allowed');second=_account(db,'hidden')
    record_scan_catalog(db,first,[_entry(count=100)]);record_scan_catalog(db,second,[_entry(count=999)])
    resource=CloudResource(account_id=first.id,cloud_type='aliyun',resource_type='DNS',instance_id='dns-1',instance_name='allowed.test');db.add(resource);db.flush()
    result=list_scan_catalog(db,{resource.id},page=1)
    assert result['total']==1 and result['items'][0]['account_name']=='allowed'
    assert result['items'][0]['resource_count'] is None
    assert list_scan_catalog(db,set(),page=1)['total']==0


def test_catalogue_search_status_and_pagination(db):
    account=_account(db,'catalog')
    record_scan_catalog(db,account,[_entry(),_entry('DOMAIN')]);db.flush()
    result=list_scan_catalog(db,None,keyword='DOMAIN',status='empty',page=1,page_size=1)
    assert result['total']==1 and len(result['items'])==1
    assert result['items'][0]['native_type']=='DOMAIN'


def test_catalogue_endpoint_preserves_permission_guard(api_client,db,auth_header):
    from app.models.user import User
    admin=User(username='catalog-admin',password_hash='unused',role='admin',is_active=True)
    viewer=User(username='catalog-viewer',password_hash='unused',role='viewer',is_active=True)
    db.add_all([admin,viewer]);db.commit()
    assert api_client.get('/api/resources/type-catalog').status_code==401
    assert api_client.get('/api/resources/type-catalog',headers=auth_header(viewer)).status_code==403
    response=api_client.get('/api/resources/type-catalog',headers=auth_header(admin))
    assert response.status_code==200 and response.json()['data']['total']==0
    assert api_client.get('/api/resources/filters',headers=auth_header(admin)).status_code==200


@pytest.mark.parametrize('denied',[False,True])
def test_global_dns_reconciliation_respects_successful_scan_scope(db,monkeypatch,denied):
    from app.services import sync_service
    from app.models.enums import SyncTrigger,SyncStatus
    account=_account(db,'global-dns');account.cloud_type='tencent';db.flush()
    resource=CloudResource(account_id=account.id,cloud_type='tencent',resource_type='DNS',instance_id='old-domain',region='global',inventory_state='active')
    db.add(resource);db.commit()
    provider=build_provider('tencent','ak','sk',regions=['ap-guangzhou'])
    def dns():
        if denied:raise PermissionError('403 AccessDenied')
        return []
    monkeypatch.setattr(provider,'collectors',lambda:{ResourceType.DNS:dns})
    monkeypatch.setattr(sync_service,'provider_from_account',lambda _:provider)
    task,_=sync_service._create_task(db,account,SyncTrigger.MANUAL,status=SyncStatus.RUNNING)
    sync_service._execute(db,account,task);db.refresh(resource)
    assert resource.inventory_state==('active' if denied else 'missing')


def test_nonzero_catalog_uses_scoped_inventory_before_pagination(db):
    account = _account(db, 'nonzero')
    record_scan_catalog(db, account, [_entry('DNS',100),_entry('DOMAIN',999),_entry('ECS',0)])
    resource = CloudResource(account_id=account.id, cloud_type='aliyun',resource_type='dns',instance_id='zone',status='Available')
    db.add_all([resource, CloudResource(account_id=account.id,cloud_type='aliyun',resource_type='DOMAIN',instance_id='gone',inventory_state='missing')])
    db.flush()
    response = list_scan_catalog(db, {resource.id}, only_with_resources=True, page=1, page_size=1)
    assert response['total'] == 1
    assert response['items'][0]['resource_type'] == 'DNS'
    assert response['items'][0]['inventory_count'] == 1
    assert response['items'][0]['resource_count'] is None
    assert list_scan_catalog(db, set(), only_with_resources=True, page=1)['total'] == 0


@pytest.mark.parametrize('raw,expected', [
    ({'DomainStatus':'3','ExpirationDateStatus':'1'},'Normal'),
    ({'DomainStatus':1},'RenewalDue'), ({'DomainStatus':'2'},'RedemptionDue'),
    ({'DomainStatus':'3','ExpirationDateStatus':'2'},'Expired'),
    ({'DomainStatus':'new-state'},'Unknown'), ({},'Unreported'),
])
def test_aliyun_domain_status_is_read_from_documented_fields(raw,expected):
    assert domain_inventory.domain_status(raw,'QueryDomainList') == expected
    assert domain_inventory.domain_status({'DomainLoggingSwitchStatus':'CLOSE'},'DescribeDomains') == 'Unreported'
