import pytest
from aliyunsdkcore.acs_exception.exceptions import ClientException

from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.permission import Permission
from app.models.role import Role
from app.services import domain_dns_service
from app.services.providers.domain_inventory import registered_domain_summary
from tests.test_ops_resource_access import _grant, _user


_CREATE = {"host": "www", "type": "A", "value": "192.0.2.10", "ttl": 600}


def _domain_and_zone(db, *, cloud="aliyun"):
    account = CloudAccount(name="test cloud", cloud_type=cloud, access_key="ak", secret_key="sk", status="active")
    db.add(account)
    db.flush()
    domain = CloudResource(account_id=account.id, cloud_type=cloud, resource_type="DOMAIN",
                           instance_id="registration", instance_name="example.test", region="global", status="Unknown",
                           raw_data={"RegistrationDateLong": 1704067200000, "ExpirationDate": "2028-01-01",
                                     "AutoRenewEnabled": False,
                                     "DnsList": {"DnsList": ["NS1.EXAMPLE.TEST.", "ns2.example.test"]}})
    zone = CloudResource(account_id=account.id, cloud_type=cloud, resource_type="DNS",
                         instance_id="zone", instance_name="Example.Test.", region="global", status="Unknown",
                         raw_data={"RecordCount": 0})
    db.add_all([domain, zone])
    db.flush()
    return domain, zone


def test_registration_metadata_does_not_use_asset_creation_or_first_seen(db, api_client, auth_header):
    admin = _user(db, role="admin")
    domain, _ = _domain_and_zone(db)
    response = api_client.get("/api/cloud-resource-center/resources?resource_type=DOMAIN", headers=auth_header(admin))
    assert response.status_code == 200, response.text
    row = response.json()["data"]["items"][0]
    assert row["id"] == domain.id
    summary = row["resource_summary"]
    assert summary["registered_at"] == "2024-01-01T00:00:00+00:00"
    assert summary["expires_at"] == "2028-01-01"
    assert summary["name_servers"] == ["ns1.example.test", "ns2.example.test"]
    assert summary["auto_renew"] is False
    assert summary["dns_record_count"] == 0 and summary["dns_synced_at"]
    assert registered_domain_summary({"created_at": 1704067200})["registered_at"] is None
    assert registered_domain_summary({"register_time": 1704067200})["registered_at"] == "2024-01-01T00:00:00+00:00"
    assert registered_domain_summary({"CreationDate": "2024-01-01", "ExpirationDate": "2028-01-01"})["expires_at"] == "2028-01-01"
    assert registered_domain_summary({"AutoRenew": 2})["auto_renew"] is False
    assert registered_domain_summary({"auto_renew": "1"})["auto_renew"] is True
    assert registered_domain_summary({})["auto_renew"] is None


def test_dns_inventory_omits_ambiguous_zones(db, api_client, auth_header):
    admin = _user(db, role="admin")
    domain, zone = _domain_and_zone(db)
    db.add(CloudResource(account_id=zone.account_id, cloud_type="aliyun", resource_type="DNS",
                         instance_id="ambiguous-zone", instance_name=domain.instance_name, region="global",
                         status="Unknown", raw_data={"RecordCount": 3}))
    db.flush()
    response = api_client.get("/api/cloud-resource-center/resources?resource_type=DOMAIN", headers=auth_header(admin))
    row = response.json()["data"]["items"][0]
    assert "dns_record_count" not in row["resource_summary"]


def test_dns_list_and_create_use_matched_zone_and_confirm_delegation(db, api_client, auth_header, monkeypatch):
    admin = _user(db, role="admin")
    domain, _ = _domain_and_zone(db)
    calls = []
    monkeypatch.setattr(domain_dns_service, "provider_from_account", lambda account: account.id)

    def cloud(account_id, product, version, action, parameters, **options):
        assert account_id == domain.account_id
        assert product == "alidns" and version == "2015-01-09"
        calls.append((action, parameters, options))
        if action == "DescribeDomainRecords":
            return {"TotalCount": 3, "DomainRecords": {"Record": [
                {"RecordId": "1", "RR": "www", "Type": "A", "Value": "192.0.2.20", "TTL": 600, "Status": "Enable"},
            ]}}
        if action == "DescribeDomainNs":
            return {"DnsServers": {"DnsServer": ["ns1.example.test", "ns2.example.test"]},
                    "ExpectDnsServers": {"ExpectDnsServer": ["NS2.EXAMPLE.TEST.,ns1.example.test"]}}
        return {"RecordId": "2", "RequestId": "test-request-id"}

    monkeypatch.setattr(domain_dns_service, "aliyun_rpc", cloud)
    path = f"/api/cloud-resource-center/resources/{domain.id}/dns-records"
    response = api_client.get(path + "?page=2&page_size=2", headers=auth_header(admin))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["records"]["total"] == 3
    assert response.json()["data"]["records"]["items"][0]["enabled"] is True
    assert response.json()["data"]["can_create"] is True
    assert calls[0][1] == {"DomainName": "Example.Test", "PageNumber": 2, "PageSize": 2}

    response = api_client.post(path, json=_CREATE, headers=auth_header(admin))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["record_id"] == "2"
    assert [action for action, *_ in calls] == ["DescribeDomainRecords", "DescribeDomainNs", "AddDomainRecord"]
    assert calls[-1][1]["DomainName"] == "Example.Test" and calls[-1][1]["Value"] == _CREATE["value"]
    assert calls[-1][2]["method"] == "POST" and calls[-1][2]["auto_retry"] is False


def test_dns_requires_scope_for_both_resources_and_zone_admin_for_write(db, api_client, auth_header, monkeypatch):
    domain, zone = _domain_and_zone(db)
    operator = _user(db)
    db.add(Role(name="test operator", code=operator.role, permissions=[
        Permission(name=action, code=f"cloud_resource:{action}", resource="cloud_resource", action=action)
        for action in ("view", "update")
    ]))
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=domain.id, permission="view")
    path = f"/api/cloud-resource-center/resources/{domain.id}/dns-records"
    inventory_path = "/api/cloud-resource-center/resources?resource_type=DOMAIN"
    assert api_client.get(path, headers=auth_header(operator)).status_code == 403
    inventory = api_client.get(inventory_path, headers=auth_header(operator)).json()["data"]["items"]
    assert len(inventory) == 1 and "dns_record_count" not in inventory[0]["resource_summary"]

    _grant(db, subject_type="user", subject_id=operator.id, resource_id=zone.id, permission="view")
    monkeypatch.setattr(domain_dns_service, "provider_from_account", lambda account: account.id)
    calls = []

    def cloud(*args, **options):
        calls.append(args[3])
        return {"TotalCount": 0}

    monkeypatch.setattr(domain_dns_service, "aliyun_rpc", cloud)
    response = api_client.get(path, headers=auth_header(operator))
    assert response.status_code == 200 and response.json()["data"]["can_create"] is False
    inventory = api_client.get(inventory_path, headers=auth_header(operator)).json()["data"]["items"]
    assert inventory[0]["resource_summary"]["dns_record_count"] == 0
    assert api_client.post(path, json=_CREATE, headers=auth_header(operator)).status_code == 403
    assert calls == ["DescribeDomainRecords"]


@pytest.mark.parametrize("case", ["unsupported", "delegation_mismatch", "invalid_record", "uncertain_write"])
def test_dns_create_reports_blocked_or_uncertain_result(db, api_client, auth_header, monkeypatch, case):
    admin = _user(db, role="admin")
    domain, _ = _domain_and_zone(db, cloud="tencent" if case == "unsupported" else "aliyun")
    monkeypatch.setattr(domain_dns_service, "provider_from_account", lambda account: account.id)
    calls = []

    def cloud(account_id, product, version, action, params, **options):
        calls.append(action)
        if action == "DescribeDomainNs":
            return {"DnsServers": {"DnsServer": ["ns1.example.test"]}, "ExpectDnsServers": {
                "ExpectDnsServer": ["ns2.example.test" if case == "delegation_mismatch" else "ns1.example.test"],
            }}
        raise ClientException("ReadTimeout", "credentials-or-record-value-must-not-leak")

    monkeypatch.setattr(domain_dns_service, "aliyun_rpc", cloud)
    path = f"/api/cloud-resource-center/resources/{domain.id}/dns-records"
    payload = {**_CREATE, "value": "2001:db8::1"} if case == "invalid_record" else _CREATE
    response = api_client.post(path, json=payload, headers=auth_header(admin))
    expected = {"unsupported": (409, []), "delegation_mismatch": (409, ["DescribeDomainNs"]),
                "invalid_record": (422, []), "uncertain_write": (502, ["DescribeDomainNs", "AddDomainRecord"])}
    assert (response.status_code, calls) == expected[case], response.text
    assert "credentials-or-record-value-must-not-leak" not in response.text
