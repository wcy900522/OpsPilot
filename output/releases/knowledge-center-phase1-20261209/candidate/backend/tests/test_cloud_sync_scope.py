"""Vendor scopes must not turn unqueried resources into confirmed absence."""
from collections import defaultdict
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudRegion
from app.models.enums import ResourceType
from app.schemas.sync_task import SyncTaskOut
from app.services import sync_service
from app.services.providers import build_provider
from app.services.region_directory_service import record_provider_regions
from app.utils.sync_messages import join_sync_messages, split_sync_messages


def test_notices_round_trip_without_becoming_errors_and_legacy_errors_survive():
    for error in [None, 'RDS: 403 AccessDenied']:
        message = join_sync_messages(error, {'范围': '实际启用项目', 'OSS': '未开通，保留旧库存'})
        task = SimpleNamespace(id=1, account_id=1, trigger_type='manual', status='success',
            start_time=datetime.now(timezone.utc), end_time=None, resource_count=0,
            success_count=0, failed_count=0, error_message=message)
        output = SyncTaskOut.model_validate(task)
        assert output.error_message == error
        assert '实际启用项目' in output.warning_message
        assert SyncTaskOut.model_validate(output.model_dump()).model_dump() == output.model_dump()
    assert split_sync_messages('旧任务原始错误') == ('旧任务原始错误', None)


def test_huawei_discovers_enabled_projects_and_keeps_native_region_names(monkeypatch):
    provider = build_provider('huawei', 'ak', 'sk')
    iam = SimpleNamespace(
        keystone_list_regions=lambda _: {'regions': [
            {'id': 'ap-southeast-1', 'locales': {'zh_cn': '中国-香港'}},
            {'id': 'ap-southeast-5', 'locales': {'zh_cn': '亚太-马尼拉'}},
        ]},
        keystone_list_projects=lambda _: {'projects': [{'name': 'ap-southeast-1', 'id': 'project-hk'}]},
    )
    monkeypatch.setattr(provider, '_iam', lambda: iam)
    assert provider.regions == ['ap-southeast-1']
    assert provider.region_names['ap-southeast-1'] == '中国-香港'
    monkeypatch.setattr(provider, 'collectors', lambda: {})
    result = provider.sync_resources()
    assert result.errors == {}
    assert 'ap-southeast-5' in result.notices['未开通区域']


def test_huawei_permission_denial_is_not_mistaken_for_unopened_scope(monkeypatch):
    provider = build_provider('huawei', 'ak', 'sk')
    def denied():
        raise PermissionError('403 IAM projects denied')
    monkeypatch.setattr(provider, 'discover_regions', denied)
    with pytest.raises(RuntimeError, match='403 IAM projects denied'):
        _ = provider.regions


def test_huawei_redis_queries_cairo_when_pinned_sdk_has_no_region(monkeypatch):
    from app.services.providers import huawei

    provider = build_provider('huawei', 'ak', 'sk', regions=['af-north-1'])
    monkeypatch.setattr(provider, '_region_project_ids', lambda: {'af-north-1': 'fixture-project'})
    monkeypatch.delitem(huawei.DcsRegion.static_fields, 'af-north-1', raising=False)
    client = provider._dcs('af-north-1')
    assert client._endpoints == ['https://dcs.af-north-1.myhuaweicloud.com']
    monkeypatch.setattr(provider, '_dcs', lambda region: SimpleNamespace(list_instances=lambda _: {'instances': [
        {'instance_id': 'redis-cairo', 'name': 'fixture'},
    ]}))
    assert [row.region for row in provider.get_redis()] == ['af-north-1']
    assert provider._region_scan_skips == []


@pytest.mark.parametrize('failure', ['403 snapshot permission denied', 'evs HTTP 404 APIGW.0101: API not found'])
def test_huawei_storage_collects_pages_and_preserves_incomplete_snapshot_scope(monkeypatch, failure):
    pytest.importorskip('huaweicloudsdkevs')
    pytest.importorskip('huaweicloudsdkims')
    from huaweicloudsdkims.v2 import ListImagesResponse
    from app.services.providers import huawei

    region = 'cn-north-4'
    provider = build_provider('huawei', 'ak', 'sk', regions=[region])
    monkeypatch.setattr(huawei, '_PAGE_SIZE', 2)
    monkeypatch.setattr(provider, '_region_project_ids', lambda: {region: 'fixture-project'})
    def volumes(request):
        return {'volumes': [{'id': 'disk-3'}] if request.marker == 'disk-2' else [{'id': 'disk-1'}, {'id': 'disk-2'}], 'count': 3}

    def images(request):
        assert request.owner == 'fixture-project'
        if request.marker == 'page-2':
            return {'images': [{'id': 'image-2'}]}
        response = ListImagesResponse(images=[])
        response.raw_content = b'{"images":[{"id":"image-1"}],"page_info":{"next_marker":"page-2"}}'
        return response

    def standard_snapshot(_provider, service, path, params, *, region):
        assert service == 'evs' and path == '/v5/fixture-project/snapshots/detail'
        if params.get('marker'):
            raise RuntimeError(failure)
        return {'snapshots': [{'id': 'standard-1'}], 'page_info': {'next_marker': 'page-2'}}

    monkeypatch.setattr(provider, '_evs', lambda _: SimpleNamespace(
        list_volumes=volumes, list_snapshots=lambda _: {'snapshots': [{'id': 'legacy-1'}]},
    ))
    monkeypatch.setattr(provider, '_ims', lambda _: SimpleNamespace(list_images=images))
    monkeypatch.setattr(huawei, 'huawei_get', standard_snapshot)
    monkeypatch.setattr(provider, 'collectors', lambda: {
        ResourceType.DISK: provider.get_disk, ResourceType.IMAGE: provider.get_image,
        ResourceType.SNAPSHOT: provider.get_snapshot,
    })
    result = provider.sync_resources()
    assert {item.instance_id for item in result.resources} == {'disk-1', 'disk-2', 'disk-3', 'image-1', 'image-2', 'legacy-1'}
    if failure.startswith('403'):
        assert list(result.errors) == ['SNAPSHOT']
        assert failure in result.errors['SNAPSHOT']
    else:
        assert result.errors == {}
        assert result.incomplete_types == {'SNAPSHOT'}
        assert '标准快照接口未在该区域开放' in result.notices['SNAPSHOT']


def test_jdcloud_unopened_oss_remains_visible_and_protects_historical_inventory(monkeypatch):
    provider = build_provider('jdcloud', 'ak', 'sk', regions=['cn-north-1'])
    def denied(_):
        raise RuntimeError('403: User does not open OSS storage service on OSS console or the service has been opened for less than 10 minutes.')
    monkeypatch.setattr(provider, 'collectors', lambda: {
        ResourceType.OSS: lambda: provider._scan_regions(provider.regions, denied),
    })
    result = provider.sync_resources()
    assert result.resources == [] and result.errors == {}
    assert result.incomplete_types == {'OSS'}
    assert 'OSS 未开通或开通尚不足 10 分钟' in result.notices['OSS']
    assert not provider._is_skippable_region_error('cn-north-1', RuntimeError('403: AccessDenied'))
    assert not provider._is_skippable_region_error('cn-north-1', RuntimeError('503 ServiceUnavailable'))


def test_volcengine_resource_center_not_enabled_is_an_incomplete_scope(monkeypatch):
    import volcenginesdkresourcecenter

    provider = build_provider('volcengine', 'ak', 'sk', regions=['cn-beijing'])

    def denied(_request):
        raise RuntimeError('ServiceNotEnabled: ResourceCenter Service is not enabled.')

    monkeypatch.setattr(volcenginesdkresourcecenter, 'RESOURCECENTERApi', lambda _: SimpleNamespace(list_resource_types=denied))
    monkeypatch.setattr(provider, 'collectors', lambda: {ResourceType.CLOUD_NATIVE: provider.get_native_inventory})
    result = provider.sync_resources()
    assert result.errors == {}
    assert result.incomplete_types == {'CLOUD_NATIVE'}
    assert '火山引擎资源中心服务未开通' in result.notices['CLOUD_NATIVE']


def test_ucloud_signature_failure_is_not_reported_as_a_region_permission_problem(monkeypatch):
    provider = build_provider('ucloud', 'public', 'private')
    class BadSignature(RuntimeError):
        code = 171
    def denied():
        raise BadSignature('Signature VerifyAC Error')
    monkeypatch.setattr(provider, 'discover_regions', denied)
    with pytest.raises(RuntimeError, match='UCloud 171.*签名校验失败') as error:
        _ = provider.regions
    assert '区域读取前' in str(error.value)
    assert '区域查询权限' not in str(error.value)


def test_provider_region_names_are_not_shared_or_erased_by_nameless_refresh(db_connection):
    session = sessionmaker(bind=db_connection, join_transaction_mode='create_savepoint')()
    try:
        record_provider_regions(session, 'huawei', ['ap-southeast-1'], region_names={'ap-southeast-1': '中国-香港'})
        record_provider_regions(session, 'aliyun', ['ap-southeast-1'], region_names={'ap-southeast-1': '新加坡'})
        record_provider_regions(session, 'huawei', ['ap-southeast-1'])
        rows = session.scalars(select(CloudRegion)).all()
        assert {(r.provider_type, r.region_name) for r in rows} == {
            ('huawei', '中国-香港'), ('aliyun', '新加坡'),
        }
    finally:
        session.close()


def test_scoped_reconciliation_does_not_mark_unqueried_regions_missing(db_connection):
    session = sessionmaker(bind=db_connection, join_transaction_mode='create_savepoint')()
    try:
        account = CloudAccount(name='scope-test', cloud_type='huawei', access_key='ak', secret_key='sk')
        session.add(account)
        session.flush()
        opened = CloudResource(account_id=account.id, cloud_type='huawei', resource_type='ECS', instance_id='opened', region='cn-north-4', status='Running', inventory_state='active')
        unqueried = CloudResource(account_id=account.id, cloud_type='huawei', resource_type='ECS', instance_id='unqueried', region='ap-southeast-5', status='Running', inventory_state='active')
        session.add_all([opened, unqueried])
        session.flush()
        assert sync_service._prune_stale(session, account, defaultdict(set), set(), scanned_regions={'cn-north-4'}) == 1
        assert opened.inventory_state == 'missing'
        assert unqueried.inventory_state == 'active'
    finally:
        session.close()


def test_dashboard_region_labels_use_vendor_catalogue_without_code_collisions(db_connection):
    from app.services.dashboard_service import get_region_stats
    session = sessionmaker(bind=db_connection, join_transaction_mode='create_savepoint')()
    try:
        for cloud, name in [('huawei', '中国-香港'), ('aliyun', '新加坡')]:
            account = CloudAccount(name=cloud, cloud_type=cloud, access_key='ak', secret_key='sk')
            session.add(account)
            session.flush()
            record_provider_regions(session, cloud, ['ap-southeast-1'], region_names={'ap-southeast-1': name})
            session.add(CloudResource(account_id=account.id, cloud_type=cloud, resource_type='ECS', instance_id=cloud, region='ap-southeast-1', status='Running', inventory_state='active'))
        session.flush()
        stats = {row.region: row.name for row in get_region_stats(session)}
        assert stats['huawei:ap-southeast-1'] == '华为云 · 中国-香港'
        assert stats['aliyun:ap-southeast-1'] == '阿里云 · 新加坡'
    finally:
        session.close()


def test_account_inventory_and_latest_vendor_observation_are_distinct(db_connection):
    from app.models.sync_task import SyncTask
    from app.services.account_service import list_accounts
    session = sessionmaker(bind=db_connection, join_transaction_mode='create_savepoint')()
    try:
        account = CloudAccount(name='test', cloud_type='aliyun', access_key='ak', secret_key='sk')
        session.add(account)
        session.flush()
        for identity, state in [('active', 'active'), ('missing', 'missing')]:
            session.add(CloudResource(account_id=account.id, cloud_type='aliyun', resource_type='ECS', instance_id=identity, region='cn-test', status='Running', inventory_state=state))
        sync = SyncTask(account_id=account.id, trigger_type='manual', status='failed', start_time=datetime.now(timezone.utc), resource_count=0, success_count=0, failed_count=1)
        session.add(sync)
        session.flush()
        output = list_accounts(session)[0]
        assert output.resource_count == 1
        assert output.last_sync_status == 'failed'
        assert output.last_sync_resource_count is None
        sync.status = 'success'
        output = list_accounts(session)[0]
        assert output.last_sync_resource_count == 0
    finally:
        session.close()


def test_sync_reconciles_only_observed_scope_and_reports_unconnected_products(db, monkeypatch):
    from app.models.enums import SyncTrigger
    from app.services.account_service import get_account, list_accounts
    from app.services.providers.base import NormalizedResource

    account = CloudAccount(name='scoped-sync', cloud_type='huawei', access_key='ak', secret_key='sk')
    db.add(account)
    db.commit()
    resources = {}
    for identity, kind, region in [
        ('current', 'ECS', 'cn-north-4'),
        ('stale', 'ECS', 'cn-north-4'),
        ('unqueried', 'ECS', 'ap-southeast-5'),
        ('unconnected', 'DISK', 'cn-north-4'),
    ]:
        resource = CloudResource(account_id=account.id, cloud_type='huawei',
            resource_type=kind, instance_id=identity, region=region, status='Running', inventory_state='active')
        db.add(resource)
        resources[identity] = resource
    db.commit()
    provider = build_provider('huawei', 'ak', 'sk', regions=['cn-north-4'])
    monkeypatch.setattr(provider, 'collectors', lambda: {
        ResourceType.ECS: lambda: [NormalizedResource(resource_type=ResourceType.ECS,
            instance_id='current', region='cn-north-4', status='Running')],
        ResourceType.DISK: lambda: provider._unconnected_optional('云盘'),
    })
    monkeypatch.setattr(sync_service, 'provider_from_account', lambda _: provider)

    task = sync_service.run_sync(db, account, SyncTrigger.MANUAL)

    assert task.status == 'success' and task.resource_count == 1
    output = SyncTaskOut.model_validate(task)
    assert output.error_message is None
    assert '扫描区域: 1 个区域: cn-north-4' in output.warning_message
    assert '云盘接口暂未接入' in output.warning_message
    assert 'DISK: 已获取 0 项（读取失败或范围不完整）' in output.warning_message
    assert resources['stale'].inventory_state == 'missing'
    assert all(resources[key].inventory_state == 'active'
               for key in ['current', 'unqueried', 'unconnected'])
    assert get_account(db, account.id).model_dump() == list_accounts(db)[0].model_dump()
    assert get_account(db, account.id).last_sync_resource_count == 1
    assert get_account(db, account.id).resource_count == 3


def test_discovery_failure_keeps_inventory_and_reports_unknown_cloud_count(db, monkeypatch):
    from app.services.account_service import get_account

    account = CloudAccount(name='unavailable-sync', cloud_type='ucloud', access_key='ak', secret_key='sk')
    db.add(account)
    db.commit()
    old = CloudResource(account_id=account.id, cloud_type='ucloud', resource_type='ECS',
        instance_id='retained', region='cn-bj2', status='Running', inventory_state='active')
    db.add(old)
    db.commit()
    provider = build_provider('ucloud', 'ak', 'sk')
    class BadSignature(RuntimeError):
        code = 171
    def denied():
        raise BadSignature('Signature VerifyAC Error')
    monkeypatch.setattr(provider, 'discover_regions', denied)
    monkeypatch.setattr(sync_service, 'provider_from_account', lambda _: provider)

    task = sync_service.run_sync(db, account)

    assert task.status == 'failed' and task.failed_count == 1
    assert '签名校验失败' in task.error_message
    assert old.inventory_state == 'active'
    output = get_account(db, account.id)
    assert output.resource_count == 1 and output.last_sync_resource_count is None


def test_activity_feed_keeps_scope_notices_out_of_failure_summary(db):
    from app.models.sync_task import SyncTask
    from app.models.user import User
    from app.services.dashboard_service import get_activity_feed

    account = CloudAccount(name='activity-sync', cloud_type='aliyun', access_key='ak', secret_key='sk')
    admin = User(username='activity-admin', role='admin', password_hash='unused')
    db.add_all([account, admin])
    db.flush()
    db.add(SyncTask(account_id=account.id, status='success', resource_count=5, success_count=5,
        start_time=datetime.now(timezone.utc),
        error_message=join_sync_messages(None, {'扫描区域': 'cn-beijing'})))
    db.flush()
    feed = get_activity_feed(db, user=admin)
    item = next(item for item in feed['items'] if item['source_type'] == 'cloud_sync')
    assert item['summary'] == '发现 5 项，成功 5 项'
    assert item['status'] == 'success'
