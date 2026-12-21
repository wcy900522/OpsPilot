import json

from app.models.enums import CloudType
from app.services.providers import build_provider, supported_clouds
from app.services.providers.aliyun import AliyunProvider
from app.services.providers.ctyun import CtyunProvider
from app.services.providers.huawei import HuaweiProvider
from app.services.providers.tencent import TencentProvider
from app.services.providers.volcengine import VolcengineProvider
from app.services.providers.baidu import BaiduProvider
from app.services.providers.jdcloud import JDCloudProvider
from app.services.providers.ucloud import UCloudProvider
from app.services.providers.catalog import CatalogProvider
from app.services.providers.base import CloudProvider, CollectResult
from app.services.account_service import _provider_config
from app.models.enums import ResourceType
from types import SimpleNamespace
from app.utils.parsing import join_ips

import pytest


def test_join_ips_accepts_single_sdk_string_without_splitting_characters():
    assert join_ips("180.76.23.1") == "180.76.23.1"
    assert join_ips(["180.76.23.1", "180.76.23.1", "10.0.0.1"]) == (
        "180.76.23.1,10.0.0.1"
    )


def test_registry_keeps_existing_providers_and_adds_new_clouds():
    assert supported_clouds() == [
        "aliyun",
        "tencent",
        "volcengine",
        "huawei",
        "ctyun",
        "baidu",
        "jdcloud",
        "ucloud",
    ]
    assert isinstance(build_provider("aliyun", "ak", "sk"), AliyunProvider)
    assert isinstance(build_provider("tencent", "ak", "sk"), TencentProvider)
    assert isinstance(build_provider("volcengine", "ak", "sk"), VolcengineProvider)
    assert isinstance(build_provider("baidu", "ak", "sk"), BaiduProvider)
    assert isinstance(build_provider("jdcloud", "ak", "sk"), JDCloudProvider)
    assert isinstance(build_provider("ucloud", "ak", "sk"), UCloudProvider)
    assert isinstance(
        build_provider("huawei", "ak", "sk", provider_config={"project_id": "p1"}),
        HuaweiProvider,
    )
    assert isinstance(
        build_provider("ctyun", "ak", "sk", provider_config={"region_id": "r1"}),
        CtyunProvider,
    )


def test_cloud_labels_cover_every_registered_provider():
    assert {cloud.value: cloud.label for cloud in CloudType} == {
        "aliyun": "阿里云",
        "tencent": "腾讯云",
        "volcengine": "火山引擎",
        "huawei": "华为云",
        "ctyun": "天翼云",
        "baidu": "百度智能云",
        "jdcloud": "京东云",
        "ucloud": "UCloud",
    }


def test_new_provider_configuration_does_not_change_old_constructor_contract():
    aliyun = build_provider("aliyun", "ak", "sk")
    tencent = build_provider("tencent", "id", "key")
    assert aliyun.access_key == "ak" and aliyun.secret_key == "sk"
    assert tencent.access_key == "id" and tencent.secret_key == "key"
    assert aliyun.provider_config == {}
    assert tencent.provider_config == {}


def test_aliyun_redis_uses_the_official_sdk_endpoint_map():
    provider = build_provider("aliyun", "ak", "sk")

    client = provider._rkv("cn-hangzhou")

    assert client._region_id == "cn-hangzhou"
    assert client._endpoint == "r-kvstore.aliyuncs.com"


@pytest.mark.parametrize("deny_eip", [False, True])
def test_aliyun_network_products_use_their_own_region_catalogue(monkeypatch, deny_eip):
    provider = build_provider("aliyun", "ak", "sk", regions=["cn-fuzhou", "cn-nanjing", "cn-hangzhou", "cn-wuhan-lr"])
    calls = []

    def response(data):
        return SimpleNamespace(body=SimpleNamespace(to_map=lambda: data))

    def describe_regions(request):
        calls.append(request.product_type)
        return response({"Regions": {"Region": [{"RegionId": "cn-hangzhou"}, {"RegionId": "cn-shanghai"}]}})

    def describe_eips(request):
        calls.append(request.region_id)
        if deny_eip:
            raise RuntimeError("403 AccessDenied")
        return response({"EipAddresses": {"EipAddress": []}})

    def client(region):
        assert region == "cn-hangzhou"
        return SimpleNamespace(describe_regions=describe_regions, describe_eip_addresses=describe_eips,
                               describe_vpcs=lambda _: response({"Vpcs": {"Vpc": []}}))

    monkeypatch.setattr(provider, "_vpc", client)
    monkeypatch.setattr(provider, "collectors", lambda: {ResourceType.VPC: provider.get_vpc, ResourceType.EIP: provider.get_eip})
    result = provider.sync_resources()
    assert calls == ["VPC", "EIP", "cn-hangzhou"]
    assert result.incomplete_types == {"VPC", "EIP"}
    for product in ("VPC", "EIP"):
        assert "cn-wuhan-lr" in result.notices[product]
        assert "cn-fuzhou" not in result.notices[product] and "cn-nanjing" not in result.notices[product]
    if deny_eip:
        assert "403 AccessDenied" in result.errors["EIP"]
    else:
        assert not result.errors


def test_tencent_subnet_collector_pages_and_normalizes_ip_ranges(monkeypatch):
    provider = build_provider("tencent", "ak", "sk", regions=["ap-guangzhou"])
    offsets = []

    def describe(request):
        offsets.append(request.Offset)
        rows = [{"SubnetId": "subnet-first", "SubnetName": "first", "VpcId": "vpc-fixture",
                 "Zone": "ap-guangzhou-3", "CidrBlock": "10.0.0.0/24", "Ipv6CidrBlock": "2001:db8::/64"}]
        if request.Offset == "1":
            rows = [{"SubnetId": "subnet-second"}]
        return SimpleNamespace(to_json_string=lambda: json.dumps({"TotalCount": 2, "SubnetSet": rows}))

    monkeypatch.setattr(provider, "_client", lambda *_: SimpleNamespace(DescribeSubnets=describe))
    rows = provider.get_subnet()
    assert offsets == ["0", "1"]
    assert {row.instance_id for row in rows} == {"subnet-first", "subnet-second"}
    assert rows[0].resource_type == ResourceType.SUBNET and rows[0].zone == "ap-guangzhou-3"
    assert "10.0.0.0/24" in rows[0].private_ip and "2001:db8::/64" in rows[0].private_ip
    assert rows[0].raw_data["VpcId"] == "vpc-fixture"


def test_tencent_subnet_collector_does_not_accept_a_truncated_list(monkeypatch):
    provider = build_provider("tencent", "ak", "sk", regions=["ap-guangzhou"])
    response = SimpleNamespace(to_json_string=lambda: '{"TotalCount":1,"SubnetSet":[]}')
    monkeypatch.setattr(provider, "_client", lambda *_: SimpleNamespace(DescribeSubnets=lambda _: response))
    monkeypatch.setattr(provider, "collectors", lambda: {ResourceType.SUBNET: provider.get_subnet})
    result = provider.sync_resources()
    assert not result.resources
    assert "子网分页结果与总数不一致" in result.errors["SUBNET"]


def test_new_providers_do_not_require_a_single_region_binding():
    for cloud_type in ("huawei", "ctyun"):
        provider = build_provider(cloud_type, "ak", "sk")
        assert "regions" not in provider.provider_config
        assert "region_id" not in provider.provider_config


def test_ctyun_ecs_response_is_normalized(monkeypatch):
    provider = build_provider("ctyun", "ak", "sk", regions=["pool-1"])
    monkeypatch.setattr(
        provider,
        "_post",
        lambda *_: {
            "statusCode": 800,
            "returnObj": {
                "results": [{
                    "instanceID": "ecs-1",
                    "displayName": "web-1",
                    "instanceStatus": "running",
                    "publicIpAddresses": ["203.0.113.8"],
                    "networkInterfaces": [{"privateIpAddresses": ["10.0.0.8"]}],
                }]
            },
        },
    )

    resources = provider.get_ecs()
    assert len(resources) == 1
    assert resources[0].resource_type == ResourceType.ECS
    assert resources[0].instance_id == "ecs-1"
    assert resources[0].public_ip == "203.0.113.8"
    assert resources[0].private_ip == "10.0.0.8"


def test_ctyun_regions_use_the_official_tenant_pool_catalogue(monkeypatch):
    provider = build_provider("ctyun", "ak", "sk")
    captured = {}

    def fake_get(endpoint, path, headers=None, query=None):
        captured.update(endpoint=endpoint, path=path, headers=headers, query=query)
        return {
            "statusCode": 800,
            "returnObj": {
                "regionList": [
                    {"regionID": "bb9fdb42056f11eda1610242ac110002"},
                    {"regionID": "81f7728662dd11ec810800155d307d5b"},
                ]
            },
        }

    monkeypatch.setattr(provider, "_get", fake_get)

    assert provider.regions == [
        "bb9fdb42056f11eda1610242ac110002",
        "81f7728662dd11ec810800155d307d5b",
    ]
    assert captured == {
        "endpoint": "https://ctecs-global.ctapi.ctyun.cn",
        "path": "/v4/region/list-regions",
        "headers": None,
        "query": {"regionName": ""},
    }


def test_ctyun_vpc_response_is_normalized(monkeypatch):
    provider = build_provider(
        "ctyun",
        "ak",
        "sk",
        regions=["pool-1"],
        provider_config={
            "product_endpoints": {"vpc": "https://vpc-global.ctapi.ctyun.cn"},
        },
    )
    monkeypatch.setattr(
        provider,
        "_get",
        lambda *_args, **_kwargs: {"statusCode": "800", "returnObj": {"total": 1, "list": [{
            "vpcOid": "vpc-1", "vpcName": "production", "cidr": "192.168.0.0/16", "status": "Active",
        }]}},
    )

    resources = provider.get_vpc()
    assert len(resources) == 1
    assert resources[0].resource_type == ResourceType.VPC
    assert resources[0].instance_id == "vpc-1"
    assert resources[0].private_ip == "192.168.0.0/16"


def test_ctyun_vpc_is_skipped_without_an_official_product_endpoint():
    provider = build_provider("ctyun", "ak", "sk", regions=["pool-1"])

    assert provider.get_vpc() == []


def test_volcengine_extended_collectors_normalize_sdk_responses(monkeypatch):
    provider = build_provider("volcengine", "ak", "sk", regions=["cn-beijing"])

    monkeypatch.setattr(
        provider,
        "_rds",
        lambda _: SimpleNamespace(list_db_instances=lambda _: {"datas": [{
            "instance_id": "rds-1", "instance_name": "orders", "instance_status": "Running",
            "region": "cn-beijing", "zone": "cn-beijing-a", "create_time": "2026-01-01T00:00:00Z",
        }]}),
    )
    monkeypatch.setattr(
        provider,
        "_redis",
        lambda _: SimpleNamespace(describe_db_instances=lambda _: {"instances": [{
            "instance_id": "redis-1", "instance_name": "cache", "status": "Running",
            "private_address": "10.0.0.8", "vip": "203.0.113.8", "zone_ids": ["cn-beijing-a"],
        }]}),
    )
    monkeypatch.setattr(
        provider,
        "_clb",
        lambda _: SimpleNamespace(describe_load_balancers=lambda _: {"load_balancers": [{
            "load_balancer_id": "clb-1", "load_balancer_name": "web", "status": "Active",
            "eip_address": "203.0.113.10", "master_zone_id": "cn-beijing-a",
        }]}),
    )
    monkeypatch.setattr(
        provider,
        "_vke",
        lambda _: SimpleNamespace(list_clusters=lambda _: {"items": [{
            "id": "vke-1", "name": "platform", "status": {"phase": "Running"},
            "create_time": "2026-01-01T00:00:00Z",
        }]}),
    )
    monkeypatch.setattr(
        provider,
        "_tos",
        lambda _: SimpleNamespace(list_buckets=lambda: SimpleNamespace(buckets=[SimpleNamespace(
            name="assets", location="cn-beijing", creation_date="2026-01-01T00:00:00Z"
        )])),
    )

    rds = provider.get_rds()[0]
    redis = provider.get_redis()[0]
    lb = provider.get_lb()[0]
    oss = provider.get_oss()[0]
    k8s = provider.get_k8s()[0]

    assert (rds.resource_type, rds.instance_id, rds.status) == (ResourceType.RDS, "rds-1", "Running")
    assert (redis.resource_type, redis.private_ip, redis.public_ip) == (ResourceType.REDIS, "10.0.0.8", "203.0.113.8")
    assert (lb.resource_type, lb.public_ip) == (ResourceType.LB, "203.0.113.10")
    assert (oss.resource_type, oss.instance_id, oss.region) == (ResourceType.OSS, "assets", "cn-beijing")
    assert (k8s.resource_type, k8s.instance_id, k8s.status) == (ResourceType.K8S, "vke-1", "Running")


def test_huawei_extended_collectors_normalize_sdk_responses(monkeypatch):
    provider = build_provider(
        "huawei", "ak", "sk", regions=["cn-north-4"], provider_config={"project_id": "project-1"}
    )

    monkeypatch.setattr(
        provider,
        "_rds",
        lambda _: SimpleNamespace(list_instances=lambda _: {"instances": [{
            "id": "rds-1", "name": "orders", "status": "ACTIVE", "private_ips": ["10.0.0.5"],
            "public_ips": ["203.0.113.5"], "created": "2026-01-01T00:00:00Z",
        }]}),
    )
    monkeypatch.setattr(
        provider,
        "_dcs",
        lambda _: SimpleNamespace(list_instances=lambda _: {"instances": [{
            "instance_id": "dcs-1", "name": "cache", "status": "RUNNING", "ip": "10.0.0.8",
            "publicip_address": "203.0.113.8", "az_codes": ["cn-north-4a"],
        }]}),
    )
    monkeypatch.setattr(
        provider,
        "_elb",
        lambda _: SimpleNamespace(list_load_balancers=lambda _: {"loadbalancers": [{
            "id": "elb-1", "name": "web", "operating_status": "ONLINE", "vip_address": "10.0.0.10",
            "eips": [{"eip_address": "203.0.113.10"}],
        }], "page_info": {}}),
    )
    monkeypatch.setattr(
        provider,
        "_eip",
        lambda _: SimpleNamespace(list_publicips=lambda _: {"publicips": [{
            "id": "eip-1", "public_ip_address": "203.0.113.11", "status": "ACTIVE",
            "vnic": {"private_ip_address": "10.0.0.11"},
        }], "page_info": {}}),
    )
    monkeypatch.setattr(
        provider,
        "_cce",
        lambda _: SimpleNamespace(list_clusters=lambda _: {"items": [{
            "metadata": {"uid": "cce-1", "name": "platform", "creation_timestamp": "2026-01-01T00:00:00Z"},
            "spec": {"az": "cn-north-4a"}, "status": {"phase": "Available"},
        }]}),
    )
    monkeypatch.setattr(
        provider,
        "_obs",
        lambda _: SimpleNamespace(listBuckets=lambda **_kwargs: SimpleNamespace(status=200, body=SimpleNamespace(buckets=[
            SimpleNamespace(name="artifacts", location="cn-north-4", create_date="2026-01-01T00:00:00Z")
        ]))),
    )

    rds = provider.get_rds()[0]
    redis = provider.get_redis()[0]
    lb = provider.get_lb()[0]
    eip = provider.get_eip()[0]
    oss = provider.get_oss()[0]
    k8s = provider.get_k8s()[0]

    assert (rds.resource_type, rds.private_ip, rds.public_ip) == (ResourceType.RDS, "10.0.0.5", "203.0.113.5")
    assert (redis.resource_type, redis.instance_id, redis.private_ip) == (ResourceType.REDIS, "dcs-1", "10.0.0.8")
    assert (lb.resource_type, lb.public_ip, lb.private_ip) == (ResourceType.LB, "203.0.113.10", "10.0.0.10")
    assert (eip.resource_type, eip.public_ip, eip.private_ip) == (ResourceType.EIP, "203.0.113.11", "10.0.0.11")
    assert (oss.resource_type, oss.instance_id, oss.region) == (ResourceType.OSS, "artifacts", "cn-north-4")
    assert (k8s.resource_type, k8s.instance_id, k8s.status) == (ResourceType.K8S, "cce-1", "Running")


def test_huawei_network_cidr_and_security_group_without_status_are_normalized(monkeypatch):
    provider = build_provider(
        "huawei", "ak", "sk", regions=["cn-north-4"], provider_config={"project_id": "project-1"}
    )
    client = SimpleNamespace(
        list_vpcs=lambda _request: {"vpcs": [{"id": "vpc-1", "name": "production", "cidr": "192.168.0.0/16", "status": "OK"}]},
        list_security_groups=lambda _request: {"security_groups": [{"id": "sg-1", "name": "default"}]},
        list_subnets=lambda _request: {"subnets": [{"id": "subnet-1", "name": "app", "cidr": "192.168.1.0/24", "status": "ACTIVE"}]},
    )
    monkeypatch.setattr(provider, "_vpc", lambda _region: client)

    assert provider.get_vpc()[0].private_ip == "192.168.0.0/16"
    assert provider.get_security_group()[0].status == "Available"
    assert provider.get_subnet()[0].private_ip == "192.168.1.0/24"


def test_baidu_marker_pagination_consumes_every_page(monkeypatch):
    provider = build_provider("baidu", "ak", "sk")
    pages = [
        {"instances": [{"instanceId": "i-1"}], "nextMarker": "i-1"},
        {"instances": [{"instanceId": "i-2"}]},
    ]
    calls = []

    monkeypatch.setattr(provider, "_response_body", lambda response: response)

    def fetch(marker):
        calls.append(marker)
        return pages[len(calls) - 1]

    rows = provider._marker_pages(fetch, "instances")
    assert [row["instanceId"] for row in rows] == ["i-1", "i-2"]
    assert calls == [None, "i-1"]


def test_baidu_repeated_marker_is_an_incomplete_scan(monkeypatch):
    provider = build_provider("baidu", "ak", "sk")
    monkeypatch.setattr(provider, "_response_body", lambda response: response)
    with pytest.raises(RuntimeError, match="重复"):
        provider._marker_pages(lambda marker: {"instances": [], "nextMarker": "stuck"}, "instances")


def test_jdcloud_null_list_needs_explicit_zero_total(monkeypatch):
    from app.services.providers.jdcloud import DescribeInstancesParameters, DescribeInstancesRequest

    provider = build_provider("jdcloud", "ak", "sk")
    data = {"instances": None, "totalCount": 0}
    monkeypatch.setattr(provider, "_send", lambda *_: data)
    args = ("cn-north-1", None, DescribeInstancesParameters, DescribeInstancesRequest, "instances")
    assert provider._paginated(*args) == []
    data["totalCount"] = 1
    with pytest.raises(ValueError, match="列表"):
        provider._paginated(*args)


def test_inventory_limit_keeps_observed_hosts_and_marks_failure(monkeypatch):
    from app.services.providers import tencent
    provider = build_provider("tencent", "ak", "sk", regions=["ap-guangzhou"])
    monkeypatch.setattr(tencent, "_MAX_PAGES", 1)
    monkeypatch.setattr(tencent, "_LIMIT", 1)
    page = {"InstanceSet": [{"InstanceId": "ins-1"}], "TotalCount": 2}
    client = SimpleNamespace(DescribeInstances=lambda req: SimpleNamespace(to_json_string=lambda: json.dumps(page)))
    monkeypatch.setattr(provider, "_client", lambda *_: client)
    monkeypatch.setattr(provider, "collectors", lambda: {ResourceType.ECS: provider.get_ecs})
    snapshot = provider.sync_resources()
    assert [row.instance_id for row in snapshot.resources] == ["ins-1"]
    assert ResourceType.ECS.value in snapshot.errors
    page["TotalCount"] = 1
    assert not provider.sync_resources().errors


def test_invalid_billing_summary_cannot_replace_last_monthly_read(monkeypatch):
    provider = build_provider("aliyun", "ak", "sk")
    monkeypatch.setattr(provider, "_billing_client", lambda: SimpleNamespace(
        do_action_with_exception=lambda _: b'{"Data":{}}',
    ))
    assert not provider.get_monthly_cost().supported
    provider = build_provider("tencent", "ak", "sk")
    client = SimpleNamespace(DescribeBillSummaryByProduct=lambda _: SimpleNamespace(
        to_json_string=lambda: '{"Ready":0,"SummaryOverview":[]}',
    ))
    monkeypatch.setattr(provider, "_client", lambda *_: client)
    assert not provider.get_monthly_cost().supported


def test_baidu_uses_official_network_endpoints_and_all_compute_regions():
    provider = build_provider("baidu", "ak", "sk")

    assert provider.default_regions() == []
    assert provider._vpc("bj").config.endpoint == b"bcc.bj.baidubce.com"
    assert provider._subnet("bj").config.endpoint == b"bcc.bj.baidubce.com"
    assert provider._scs("bj").config.endpoint == b"redis.bj.baidubce.com"


@pytest.mark.parametrize("transpiled", [False, True])
def test_baidu_regions_are_discovered_from_the_official_provider_catalogue(monkeypatch, transpiled):
    import app.services.providers.baidu as baidu_module

    provider = build_provider("baidu", "ak", "sk")
    catalogue = (
        '<div class="post__body"><p>区域(Region)是指分布在全球范围内的各个物理节点，'
        '<strong>华北-北京</strong>、<strong>华北-保定</strong>、'
        '<strong>西南-成都</strong>、<strong>华南-广州</strong>、'
        '<strong>华东-苏州</strong>、<strong>华东-上海</strong>、'
        '<strong>金融华中-武汉</strong>、<strong>中国香港</strong>。</p></div>'
    )
    loader = (
        'var devLoadjsScript = "https://bce.bdstatic.com/console/fe-framework/loadjs.dev.js";'
        'var FW_PATH_PREFIX = G_CDN_ENDPOINT + `/console/fe-framework/20b441b`;'
    )
    bundle = (
        't.AllRegion=['
        '{text:i.getText("华北 - 北京"),value:"bj"},'
        '{text:i.getText("华北 - 北京"),value:"cn-n1"},'
        '{text:i.getText("华北 - 保定"),value:"bd"},'
        '{text:i.getText("西南 - 成都"),value:"cd"},'
        '{text:i.getText("华南 - 广州"),value:"gz"},'
        '{text:i.getText("华东 - 苏州"),value:"su"},'
        '{text:i.getText("华东 - 上海"),value:"fsh"},'
        '{text:i.getText("华中 - 武汉"),value:"fwh"},'
        '{text:i.getText("中国香港"),value:"hkg"},'
        '{text:i.getText("新加坡"),value:"sin"},'
        '{text:i.getText("华北 - 阳泉"),value:"yq"}'
        '],t.DEFAULT_REGION="bj"'
    )
    if transpiled:
        bundle = bundle.replace('text:i.getText', 'alias:"REGION",text:(0,i.getText)')

    requested_urls = []

    def fake_get(url, **_kwargs):
        requested_urls.append(url)
        text = (
            catalogue if "Reference" in url
            else loader if url.endswith("loadjs.js")
            else bundle
        )
        return SimpleNamespace(text=text, raise_for_status=lambda: None)

    monkeypatch.setattr(baidu_module.httpx, "get", fake_get)
    assert provider.regions == ["bj", "bd", "cd", "gz", "su", "fsh", "fwh", "hkg"]
    assert "https://bce.bdstatic.com/console/fe-framework/20b441b/bundle.js" in requested_urls

    excluded = build_provider(
        "baidu", "ak", "sk", provider_config={"excluded_regions": ["fsh", "sin"]}
    )
    assert excluded.regions == ["bj", "bd", "cd", "gz", "su", "fwh", "hkg"]


def test_provider_region_discovery_keeps_only_each_clouds_china_site(monkeypatch):
    aliyun = build_provider("aliyun", "ak", "sk")
    aliyun_rows = [
        {"RegionId": "cn-beijing", "LocalName": "华北2（北京）"},
        {"RegionId": "cn-hongkong", "LocalName": "中国香港"},
        {"RegionId": "ap-southeast-1", "LocalName": "新加坡"},
    ]
    aliyun_response = SimpleNamespace(
        body=SimpleNamespace(
            to_map=lambda: {"Regions": {"Region": aliyun_rows}}
        )
    )
    monkeypatch.setattr(
        aliyun,
        "_ecs",
        lambda _region: SimpleNamespace(describe_regions=lambda _request: aliyun_response),
    )
    assert aliyun.regions == ["cn-beijing", "cn-hongkong"]

    tencent = build_provider("tencent", "ak", "sk")
    tencent_response = SimpleNamespace(to_json_string=lambda: (
        '{"RegionSet":['
        '{"Region":"ap-guangzhou","RegionName":"华南地区(广州)"},'
        '{"Region":"ap-hongkong","RegionName":"港澳台地区(中国香港)"},'
        '{"Region":"ap-osaka","RegionName":"亚太东北(大阪)"},'
        '{"Region":"ap-singapore","RegionName":"亚太东南(新加坡)"}]}'
    ))
    monkeypatch.setattr(
        tencent,
        "_client",
        lambda *_args: SimpleNamespace(DescribeRegions=lambda _request: tencent_response),
    )
    assert tencent.regions == ["ap-guangzhou", "ap-hongkong"]

    volcengine = build_provider("volcengine", "ak", "sk")
    monkeypatch.setattr(
        volcengine,
        "_ecs",
        lambda _region: SimpleNamespace(describe_regions=lambda _request: {
            "Regions": [
                {"RegionId": "cn-beijing"},
                {"RegionId": "cn-hongkong"},
                {"RegionId": "ap-southeast-1"},
            ]
        }),
    )
    assert volcengine.regions == [
        "cn-beijing", "cn-hongkong", "ap-southeast-1"
    ]

    ucloud = build_provider("ucloud", "ak", "sk")
    monkeypatch.setattr(
        ucloud,
        "_client",
        lambda *_args: SimpleNamespace(get_region=lambda: {"Regions": [
            {"Region": "cn-bj2"}, {"Region": "hk"},
            {"Region": "sg"}, {"Region": "us-ca"},
        ]}),
    )
    assert ucloud.regions == ["cn-bj2", "hk"]


def test_huawei_region_discovery_uses_live_public_sdk_catalogue(monkeypatch):
    import app.services.providers.huawei as huawei_module

    provider = build_provider("huawei", "ak", "sk")
    response = {
        "regions": [
            {"id": "cn-north-4", "locales": {"zh_cn": "华北-北京四"}},
            {"id": "ap-southeast-1", "locales": {"zh_cn": "中国-香港"}},
            {"id": "ap-southeast-3", "locales": {"zh_cn": "亚太-新加坡"}},
            {"id": "cn-east-201", "locales": {"zh_cn": "华东专属-金融一"}},
            {"id": "cn-north-219", "locales": {"zh_cn": "华北-北京金融二"}},
        ]
    }

    class FakeBuilder:
        def with_credentials(self, _credentials): return self
        def with_endpoint(self, _endpoint): return self
        def build(self): return self
        def keystone_list_regions(self, _request): return response
        def keystone_list_projects(self, _request): return {'projects': [
            {'name': row['id'], 'id': 'project-' + row['id']} for row in response['regions']
        ]}

    monkeypatch.setattr(
        huawei_module.IamClient,
        "new_builder",
        staticmethod(lambda: FakeBuilder()),
    )
    assert provider.regions == [
        "cn-north-4", "ap-southeast-1", "ap-southeast-3"
    ]


def test_huawei_ignores_legacy_single_project_binding():
    provider = build_provider(
        "huawei", "ak", "sk", provider_config={"project_id": "cn-north-1-project"}
    )

    assert provider._credentials().project_id is None


def test_huawei_account_config_drops_single_region_project_binding():
    assert _provider_config(
        "huawei", {
            "project_id": "project-beijing-1",
            "regions": ["cn-north-1"],
            "region_id": "cn-north-1",
            "iam_endpoint": "custom",
        }
    ) == {"iam_endpoint": "custom"}
    assert _provider_config(
        "ucloud", {"project_id": "ucloud-project"}
    ) == {"project_id": "ucloud-project"}


def test_huawei_uses_live_region_project_mapping_in_credentials():
    provider = build_provider(
        "huawei", "ak", "sk", provider_config={"project_id": "legacy-project"}
    )
    provider._region_project_ids_cache = {"cn-north-4": "project-beijing-4"}

    assert provider._credentials("cn-north-4").project_id == "project-beijing-4"


def test_huawei_reports_unopened_region_projects_once(monkeypatch):
    provider = build_provider("huawei", "ak", "sk")
    provider._regions_cache = ["cn-north-4", "ap-southeast-5"]
    provider._region_names = {"ap-southeast-5": "亚太-马尼拉"}
    provider._region_project_ids_cache = {"cn-north-4": "project-beijing-4"}
    provider._unopened_regions = ["ap-southeast-5"]
    monkeypatch.setattr(
        CloudProvider,
        "sync_resources",
        lambda _self: CollectResult(),
    )

    result = provider.sync_resources()

    assert result.errors == {}
    assert "ap-southeast-5(亚太-马尼拉)" in result.notices["未开通区域"]
    assert "project_id" not in result.notices["未开通区域"]


def test_huawei_scans_only_regions_supported_by_each_service(monkeypatch):
    provider = build_provider(
        "huawei", "ak", "sk", regions=["cn-north-4", "cn-east-201"]
    )
    scanned = []

    def fake_ecs(region):
        scanned.append(region)
        return SimpleNamespace(
            list_servers_details=lambda _request: {"servers": []}
        )

    monkeypatch.setattr(provider, "_ecs", fake_ecs)

    assert provider.get_ecs() == []
    assert scanned == ["cn-north-4"]


def test_jdcloud_regions_and_instance_fields_use_official_catalogue(monkeypatch):
    import app.services.providers.jdcloud as jdcloud_module

    provider = build_provider("jdcloud", "ak", "sk")
    response = SimpleNamespace(
        text=(
            "华东-宿迁 cn-east-1 | 可用区A cn-east-1a | "
            "华北-北京 cn-north-1 | 可用区A cn-north-1a"
        ),
        raise_for_status=lambda: None,
    )
    monkeypatch.setattr(jdcloud_module.httpx, "get", lambda *args, **kwargs: response)
    assert provider.regions == ["cn-east-1", "cn-north-1"]

    def fake_paginated(_region, _client, parameters_cls, *_args):
        if ".lavm." not in parameters_cls.__module__:
            return [{
                "instanceId": "i-jd-1", "instanceName": "production-jd",
                "elasticIpAddress": "203.0.113.9", "privateIpAddress": "10.0.0.9",
                "launchTime": "2026-07-01T00:00:00Z", "status": "running",
            }]
        return [{
            "instanceId": "lavm-jd-1", "instanceName": "lightweight-jd",
            "publicIpAddress": "203.0.113.10", "innerIpAddress": "10.0.0.10",
            "createdTime": "2026-07-02T00:00:00Z", "status": "running",
        }]

    monkeypatch.setattr(provider, "_paginated", fake_paginated)
    resources = provider.get_ecs()
    assert {item.region for item in resources} == {"cn-east-1", "cn-north-1"}
    assert resources[0].instance_name == "production-jd"
    assert resources[0].public_ip == "203.0.113.9"
    assert resources[0].private_ip == "10.0.0.9"
    lavm = next(item for item in resources if item.instance_id == "lavm-jd-1")
    assert lavm.instance_name == "lightweight-jd"
    assert lavm.public_ip == "203.0.113.10"
    assert lavm.private_ip == "10.0.0.10"
    assert lavm.raw_data["resourceProduct"] == "lavm"


def test_official_region_catalogue_parse_failures_do_not_use_static_fallback(monkeypatch):
    import app.services.providers.baidu as baidu_module
    import app.services.providers.jdcloud as jdcloud_module

    response = SimpleNamespace(
        json=lambda: {"content": "b2ZmaWNpYWwgcGFnZSBjaGFuZ2Vk"},
        text="official page changed",
        raise_for_status=lambda: None,
    )
    monkeypatch.setattr(baidu_module.httpx, "get", lambda *args, **kwargs: response)
    monkeypatch.setattr(jdcloud_module.httpx, "get", lambda *args, **kwargs: response)

    for cloud_type in ("baidu", "jdcloud"):
        with pytest.raises(RuntimeError, match="官方.*区域目录"):
            build_provider(cloud_type, "ak", "sk").regions


def test_baidu_marker_pagination_never_silently_drops_a_page(monkeypatch):
    provider = build_provider("baidu", "ak", "sk")
    monkeypatch.setattr(provider, "_response_body", lambda response: response)

    import pytest

    with pytest.raises(RuntimeError, match="nextMarker"):
        provider._marker_pages(
            lambda _marker: {"instances": [{"instanceId": "i-1"}], "isTruncated": True},
            "instances",
        )


def test_baidu_hides_platform_predefined_subnets_and_normalizes_real_subnets(monkeypatch):
    provider = build_provider("baidu", "ak", "sk", regions=["bj"])
    rows = [
        {
            "subnetId": "sbn-system",
            "name": "系统预定义子网",
            "subnetType": "BCC",
            "cidr": "192.168.0.0/20",
        },
        {
            "subnetId": "sbn-app",
            "name": "application",
            "subnetType": "BCC",
            "cidr": "192.168.16.0/20",
        },
    ]
    monkeypatch.setattr(provider, "_subnet", lambda _region: object())
    monkeypatch.setattr(provider, "_marker_pages", lambda _fetch, *_keys: rows)

    resources = provider.get_subnet()

    assert [resource.instance_id for resource in resources] == ["sbn-app"]
    assert resources[0].status == "Available"
    assert resources[0].private_ip == "192.168.16.0/20"


def test_jdcloud_and_ucloud_extended_catalogue_entries_are_implemented():
    for provider_cls, method_names in (
        (JDCloudProvider, ("get_eip", "get_snapshot", "get_image", "get_dns")),
        (UCloudProvider, ("get_k8s", "get_snapshot", "get_image", "get_dns")),
    ):
        for method_name in method_names:
            assert getattr(provider_cls, method_name) is not getattr(CatalogProvider, method_name)


def test_jdcloud_sdk_clients_disable_the_sdk_default_stdout_logger(monkeypatch):
    provider = build_provider("jdcloud", "ak", "sk")
    credential = object()
    captured = {}

    class FakeClient:
        def __init__(self, supplied_credential, *, logger):
            captured["credential"] = supplied_credential
            captured["logger"] = logger

    monkeypatch.setattr(provider, "_credential", lambda: credential)
    client = provider._client(FakeClient)

    assert isinstance(client, FakeClient)
    assert captured["credential"] is credential
    assert captured["logger"] is not None
    assert captured["logger"].log("debug", "Authorization: should-not-be-printed") is None


def test_known_optional_service_errors_are_skipped_but_other_errors_are_not():
    jdcloud = build_provider("jdcloud", "ak", "sk")
    assert jdcloud._is_skippable_region_error(
        "cn-east-2", RuntimeError("400: Invalid RegionId 'cn-east-2'")
    )
    assert jdcloud._is_skippable_region_error(
        "cn-north-1",
        RuntimeError(
            "403: User does not open OSS storage service on OSS console or "
            "the service has been opened for less than 10 minutes."
        ),
    )
    assert not jdcloud._is_skippable_region_error(
        "cn-north-1", RuntimeError("403: AccessDenied")
    )

    class BceGatewayError(RuntimeError):
        status_code = 500

    baidu = build_provider("baidu", "ak", "sk")
    assert not baidu._is_skippable_region_error(
        "sin", BceGatewayError("Internal Server Error")
    )
    wrapped_error = RuntimeError("Unable to execute HTTP request. All trace backs: ...")
    wrapped_error.last_error = BceGatewayError("Internal Server Error")
    assert baidu._format_error(wrapped_error) == "500: Internal Server Error"
    assert not baidu._is_skippable_region_error("sin", wrapped_error)
    assert not baidu._is_skippable_region_error(
        "bj", BceGatewayError("Internal Server Error")
    )
    explicit_baidu = build_provider("baidu", "ak", "sk", regions=["sin"])
    assert not explicit_baidu._is_skippable_region_error(
        "sin", BceGatewayError("Internal Server Error")
    )


def test_volcengine_rds_permission_error_distinguishes_personal_account_regions():
    provider = build_provider("volcengine", "ak", "sk")

    class ApiError(RuntimeError):
        body = (
            '{"ResponseMetadata":{"Service":"rds_mysql","Error":'
            '{"Code":"AccountPrivilegeInsufficient","Message":"账号权限不足。"}}}'
        )

    error = ApiError("verbose headers and response body")
    assert provider._format_error(error) == (
        "AccountPrivilegeInsufficient: 火山引擎拒绝 RDS ListDBInstances 查询（账号权限不足）；"
        "请在云控制台核对该账号的 RDS 服务开通状态、账号资质及只读权限，不能据此认定资源为零"
    )
    assert not provider._is_skippable_region_error("cn-beijing", error)
    assert not provider._is_skippable_region_error("cn-hongkong", error)
    assert not provider._is_skippable_region_error("ap-southeast-1", error)

    class EcsApiError(ApiError):
        body = ApiError.body.replace("rds_mysql", "ecs")

    assert not provider._is_skippable_region_error("cn-beijing", EcsApiError())


def test_huawei_monthly_cost_is_grouped_by_cloud_service(monkeypatch):
    provider = build_provider(
        "huawei", "ak", "sk", provider_config={"project_id": "project-1"}
    )
    response = SimpleNamespace(
        currency="CNY",
        cost_data=[
            SimpleNamespace(
                dimensions=[SimpleNamespace(key="CLOUD_SERVICE_TYPE", value="云服务器 ECS")],
                amount_by_costs="12.50",
            ),
            SimpleNamespace(
                dimensions=[SimpleNamespace(key="CLOUD_SERVICE_TYPE", value="对象存储 OBS")],
                amount_by_costs="0.25",
            ),
        ],
    )
    monkeypatch.setattr(
        provider, "_billing", lambda: SimpleNamespace(list_costs=lambda _request: response)
    )

    cost = provider.get_monthly_cost()

    assert cost.supported is True
    assert cost.currency == "CNY"
    assert cost.total == 12.75
    assert [(item.name, item.amount) for item in cost.items] == [
        ("云服务器 ECS", 12.5),
        ("对象存储 OBS", 0.25),
    ]


def test_baidu_monthly_cost_reads_every_payment_type_and_uses_payable_amount(monkeypatch):
    provider = build_provider("baidu", "ak", "sk")
    calls = []

    def page(_cycle, product_type, page_no):
        calls.append((product_type, page_no))
        if product_type == "prepay":
            return {"totalCount": 1, "bills": [{"serviceTypeName": "云服务器", "financePrice": "10.00"}]}
        return {"totalCount": 1, "bills": [{"serviceTypeName": "对象存储", "financePrice": "2.50"}]}

    monkeypatch.setattr(provider, "_billing_month_page", page)
    cost = provider.get_monthly_cost()

    assert cost.supported is True
    assert cost.total == 12.5
    assert [(item.name, item.amount) for item in cost.items] == [
        ("云服务器", 10.0),
        ("对象存储", 2.5),
    ]
    assert calls == [("prepay", 1), ("postpay", 1)]


def test_ucloud_monthly_cost_combines_paid_and_pending_product_bills(monkeypatch):
    provider = build_provider("ucloud", "ak", "sk")

    class BillingClient:
        def list_u_bill_overview(self, request):
            if request["HideUnpaid"] == 1:
                return {"Items": [{"ProductCategory": "云主机", "AmountReal": "8.00"}]}
            return {"Items": [{"ProductCategory": "云主机", "Amount": "1.50"}, {"ResourceType": "对象存储", "Amount": "2.00"}]}

    monkeypatch.setattr(provider, "_billing", lambda: BillingClient())
    cost = provider.get_monthly_cost()

    assert cost.supported is True
    assert cost.total == 11.5
    assert [(item.name, item.amount) for item in cost.items] == [
        ("云主机", 9.5),
        ("对象存储", 2.0),
    ]


def test_aliyun_monthly_cost_uses_bss_product_payable_amount(monkeypatch):
    provider = build_provider("aliyun", "ak", "sk")

    class BillingClient:
        def do_action_with_exception(self, _request):
            return '{"Data":{"Items":{"Item":[{"ProductName":"云服务器 ECS","PretaxAmount":"15.20"},{"ProductName":"对象存储 OSS","PretaxAmount":"0.80"}]}}}'.encode()

    monkeypatch.setattr(provider, "_billing_client", lambda: BillingClient())
    cost = provider.get_monthly_cost()

    assert cost.supported is True
    assert cost.currency == "CNY"
    assert cost.total == 16.0
    assert [(item.name, item.amount) for item in cost.items] == [
        ("云服务器 ECS", 15.2),
        ("对象存储 OSS", 0.8),
    ]


def test_volcengine_monthly_cost_uses_category_real_value(monkeypatch):
    provider = build_provider("volcengine", "ak", "sk")
    response = {"list": [
        {"bill_category_parent": "云服务器", "pretax_real_value": "7.25", "currency": "CNY"},
        {"bill_category_parent": "对象存储", "pretax_real_value": "0.75", "currency": "CNY"},
    ]}
    monkeypatch.setattr(
        provider,
        "_billing",
        lambda: SimpleNamespace(list_bill_overview_by_category=lambda _request: response),
    )

    cost = provider.get_monthly_cost()

    assert cost.supported is True
    assert cost.total == 8.0
    assert [(item.name, item.amount) for item in cost.items] == [
        ("云服务器", 7.25),
        ("对象存储", 0.75),
    ]


def test_jdcloud_monthly_cost_paginates_and_groups_real_total_fee(monkeypatch):
    provider = build_provider("jdcloud", "ak", "sk")
    calls = []

    def send(_client, request):
        page = request.parameters.pageIndex
        calls.append(page)
        if page == 1:
            return {
                "pagination": {"numberRecords": 1001},
                "result": [{"serviceCodeName": "云主机", "realTotalFee": "4.50"}] * 1000,
            }
        return {
            "pagination": {"numberRecords": 1001},
            "result": [{"serviceCodeName": "对象存储", "realTotalFee": "1.50"}],
        }

    monkeypatch.setattr(provider, "_billing", lambda: object())
    monkeypatch.setattr(provider, "_send", send)
    cost = provider.get_monthly_cost()

    assert cost.supported is True
    assert calls == [1, 2]
    assert cost.total == 4501.5
    assert [(item.name, item.amount) for item in cost.items] == [
        ("云主机", 4500.0),
        ("对象存储", 1.5),
    ]


def test_jdcloud_vpc_and_subnet_network_ranges_are_normalized(monkeypatch):
    provider = build_provider("jdcloud", "ak", "sk", regions=["cn-north-1"])
    responses = {
        "vpcs": [{
            "vpcId": "vpc-1",
            "addressPrefix": "",
            "subnets": [{"addressPrefix": "172.30.0.0/20"}],
        }],
        "subnets": [{
            "subnetId": "subnet-1",
            "subnetName": "app",
            "addressPrefix": "172.30.0.0/20",
        }],
    }
    monkeypatch.setattr(
        provider,
        "_paginated",
        lambda _region, _client, _parameters, _request, row_key: responses[row_key],
    )

    assert provider.get_vpc()[0].private_ip == "172.30.0.0/20"
    assert provider.get_subnet()[0].private_ip == "172.30.0.0/20"


def test_baidu_image_inventory_keeps_only_account_custom_images(monkeypatch):
    provider = build_provider("baidu", "ak", "sk", regions=["bj"])
    monkeypatch.setattr(provider, "_bcc", lambda _: SimpleNamespace())
    monkeypatch.setattr(
        provider,
        "_marker_pages",
        lambda *_args: [
            {"imageId": "custom-1", "name": "my-image"},
            {"imageId": "public-1", "isPublic": True, "name": "public-image"},
        ],
    )
    assert [image.instance_id for image in provider.get_image()] == ["custom-1"]


def test_ucloud_auto_selects_default_project(monkeypatch):
    provider = build_provider("ucloud", "public", "private")
    client = SimpleNamespace(get_project_list=lambda: {
        "ProjectSet": [
            {"ProjectId": "project-other", "IsDefault": False},
            {"ProjectId": "project-default", "IsDefault": True},
        ]
    })
    monkeypatch.setattr("app.services.providers.ucloud.UAccountClient", lambda _, **__: client)

    assert provider._project_id() == "project-default"
    assert provider._client_config("cn-bj2")["project_id"] == "project-default"


def test_ucloud_network_ranges_are_normalized(monkeypatch):
    provider = build_provider(
        "ucloud", "public", "private", regions=["cn-bj2"], provider_config={"project_id": "project-1"}
    )
    client = SimpleNamespace(
        describe_vpc=lambda _page: {"DataSet": [{"VPCId": "vpc-1", "Network": ["10.9.0.0/16"]}]},
        describe_subnet=lambda _page: {"DataSet": [{"SubnetId": "subnet-1", "Subnet": "10.9.1.0", "Netmask": 24}]},
    )
    monkeypatch.setattr("app.services.providers.ucloud.VPCClient", lambda _config, **_: client)

    assert provider.get_vpc()[0].private_ip == "10.9.0.0/16"
    assert provider.get_subnet()[0].private_ip == "10.9.1.0/24"


def test_tencent_cost_line_items_keep_resource_and_component_amounts(monkeypatch):
    provider = build_provider("tencent", "ak", "sk")
    response = SimpleNamespace(to_json_string=lambda: '''{"DetailSet":[{"Id":"line-1","ResourceId":"ins-1","BusinessCodeName":"云服务器 CVM","RegionId":"ap-guangzhou","BillDay":"2026-07-01","ComponentSet":[{"ComponentCode":"CPU","ItemCodeName":"计算","Cost":"12.50","RealCost":"10.00","CashPayAmount":"8.00","VoucherPayAmount":"2.00"}]}]}''')
    monkeypatch.setattr(provider, "_client", lambda *_args: SimpleNamespace(DescribeBillDetail=lambda _request: response))

    result = provider.get_cost_line_items("2026-07")

    assert result.supported is True
    assert len(result.items) == 1
    item = result.items[0]
    assert (item.resource_identifier, item.product_name, item.amount, item.payable_amount, item.paid_amount) == ("ins-1", "计算", 10.0, 12.5, 10.0)
    assert item.provider_bill_id.startswith("line-1-2026-07-01-CPU-0")


def test_tencent_bill_detail_reads_beyond_inventory_page_limit(monkeypatch):
    provider = build_provider("tencent", "ak", "sk")
    requests = []
    def page(req):
        requests.append((req.Offset, req.NeedRecordNum))
        records = [{"Id": str(i), "ComponentSet": [{"RealCost": "0.1"}]}
                   for i in range(req.Offset, min(req.Offset + req.Limit, 6001))]
        data = {"DetailSet": records, "Total": 6001 if req.NeedRecordNum else 0}
        return SimpleNamespace(to_json_string=lambda: json.dumps(data))

    monkeypatch.setattr(provider, "_client", lambda *_: SimpleNamespace(DescribeBillDetail=page))
    result = provider.get_cost_line_items("2026-11")
    assert result.complete and len(result.items) == 6001
    assert requests == [(offset, int(offset == 0)) for offset in range(0, 6001, 300)]


def test_huawei_cost_line_items_group_by_resource_without_fabricating_transactions(monkeypatch):
    provider = build_provider("huawei", "ak", "sk", provider_config={"project_id": "project-1"})
    response = SimpleNamespace(
        currency="CNY",
        total_count=1,
        cost_data=[SimpleNamespace(
            dimensions=[
                SimpleNamespace(key="RESOURCE_ID", value="ecs-1"),
                SimpleNamespace(key="CLOUD_SERVICE_TYPE", value="云服务器 ECS"),
                SimpleNamespace(key="REGION_CODE", value="cn-north-4"),
            ],
            amount_by_costs="9.50",
            official_amount_by_costs="12.00",
            costs=[SimpleNamespace(time_dimension_value="2026-07", amount="9.50")],
        )],
    )
    monkeypatch.setattr(provider, "_billing", lambda: SimpleNamespace(list_costs=lambda _request: response))

    result = provider.get_cost_line_items("2026-07")

    assert result.supported is True
    assert len(result.items) == 1
    item = result.items[0]
    assert (item.resource_identifier, item.product_name, item.region, item.amount, item.payable_amount) == ("ecs-1", "云服务器 ECS", "cn-north-4", 9.5, 12.0)
    assert item.raw_data["aggregation"] == "resource_monthly"


def test_volcengine_cost_line_items_paginate_and_keep_native_instance_id(monkeypatch):
    provider = build_provider("volcengine", "ak", "sk")
    calls = []

    def list_bill_detail(request):
        calls.append(request.offset)
        return {"list": [{"bill_no": "bill-1", "instance_no": "i-1", "expense_date": "2026-07-01", "product_name": "云服务器", "pretax_real_value": "3.20"}]} if request.offset == 0 else {"list": []}

    monkeypatch.setattr(provider, "_billing", lambda: SimpleNamespace(list_bill_detail=list_bill_detail))
    result = provider.get_cost_line_items("2026-07")

    assert result.supported is True
    assert calls == [0]
    assert [(item.resource_identifier, item.amount) for item in result.items] == [("i-1", 3.2)]


def test_tencent_resource_metrics_normalize_cloud_monitor_cpu_samples(monkeypatch):
    from datetime import datetime, timezone

    provider = build_provider("tencent", "ak", "sk")
    response = SimpleNamespace(to_json_string=lambda: '''{"DataPoints":[{"Timestamps":[1751328000],"Values":[6.25]}]}''')
    monkeypatch.setattr(provider, "_client", lambda *_args: SimpleNamespace(GetMonitorData=lambda _request: response))

    result = provider.get_resource_metrics(
        resources=[{"instance_id": "ins-1", "resource_type": "ECS", "region": "ap-guangzhou"}],
        start_time=datetime(2025, 7, 1, tzinfo=timezone.utc),
        end_time=datetime(2025, 7, 2, tzinfo=timezone.utc),
    )

    assert result.supported is True
    assert [(item.resource_identifier, item.metric_name, item.value, item.unit) for item in result.items] == [
        ("ins-1", "cpu_utilization", 6.25, "percent")
    ]


def test_huawei_resource_metrics_normalize_ces_cpu_samples(monkeypatch):
    from datetime import datetime, timezone

    provider = build_provider(
        "huawei", "ak", "sk", regions=["cn-north-4"], provider_config={"project_id": "project-1"}
    )
    response = SimpleNamespace(datapoints=[SimpleNamespace(average=7.5, timestamp=1751328000000, unit="%")])
    monkeypatch.setattr(provider, "_ces", lambda _region: SimpleNamespace(show_metric_data=lambda _request: response))

    result = provider.get_resource_metrics(
        resources=[{"instance_id": "ecs-1", "resource_type": "ECS", "region": "cn-north-4"}],
        start_time=datetime(2025, 7, 1, tzinfo=timezone.utc),
        end_time=datetime(2025, 7, 2, tzinfo=timezone.utc),
    )

    assert result.supported is True
    assert [(item.resource_identifier, item.metric_name, item.value) for item in result.items] == [
        ("ecs-1", "cpu_utilization", 7.5)
    ]


def test_monthly_bills_do_not_use_service_start_as_a_bill_day(monkeypatch):
    jd = build_provider('jdcloud', 'ak', 'sk')
    monkeypatch.setattr(jd, '_bill_rows', lambda *_: [[{'resourceId':'r', 'startTime':'2026-07-16', 'realTotalFee':'68'}]])
    baidu = build_provider('baidu', 'ak', 'sk')
    monkeypatch.setattr(baidu, '_billing_month_page', lambda cycle, kind, page: {
        'bills': [{'instanceId':'r', 'startTime':'2026-07-17', 'financePrice':'59.04'}] if kind == 'prepay' else [],
        'totalCount': int(kind == 'prepay')})
    for provider, expected in [(jd,68), (baidu,59.04)]:
        result = provider.get_cost_line_items('2026-07')
        assert result.complete and len(result.items) == 1
        assert result.items[0].billing_date is None and result.items[0].amount == expected
