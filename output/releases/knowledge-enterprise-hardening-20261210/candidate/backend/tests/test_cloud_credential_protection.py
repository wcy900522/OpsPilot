import base64
from types import SimpleNamespace
from urllib.parse import quote_plus

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.cloud_credentials import CloudCredentialError, load_cloud_credential_key, read_cloud_credential
from app.core.config import settings
from app.core.crypto import decrypt, encrypt
from app.models.cloud_account import CloudAccount
from app.models.user import User
from app.schemas.cloud_account import CloudAccountCreate, CloudAccountUpdate
from app.services import account_service, sync_service
from app.services.providers import build_provider, provider_from_account
from app.services.providers.inventory_api import safe_error
from scripts.cloud_credential_encryption import process_credentials


AK = "synthetic-cloud-access-id"
SK = "synthetic-cloud/secret + value"


@pytest.fixture
def dedicated_key_file(tmp_path, monkeypatch):
    key_file = tmp_path / "cloud-account.key"
    key_file.write_bytes(AESGCM.generate_key(bit_length=256))
    key_file.chmod(0o600)
    monkeypatch.setattr(settings, "cloud_account_key_file", str(key_file))
    return key_file


def test_key_file_rejects_insecure_mode_and_symlink(dedicated_key_file):
    dedicated_key_file.chmod(0o644)
    with pytest.raises(CloudCredentialError, match="permissions"):
        load_cloud_credential_key(str(dedicated_key_file))
    dedicated_key_file.chmod(0o600)
    alias = dedicated_key_file.with_name("key-link")
    alias.symlink_to(dedicated_key_file)
    with pytest.raises(CloudCredentialError, match="securely"):
        load_cloud_credential_key(str(alias))


def test_bound_credentials_detect_tampering_and_field_or_account_swaps(db, dedicated_key_file, monkeypatch):
    monkeypatch.setattr(settings, "cloud_account_bound_writes", True)
    payload = CloudAccountCreate(name="protected", cloud_type="aliyun", access_key=AK, secret_key=SK)
    first = db.get(CloudAccount, account_service.create_account(db, payload).id)
    second = db.get(CloudAccount, account_service.create_account(db, payload).id)
    assert first.access_key.startswith("enc:v2:") and first.secret_key.startswith("enc:v2:")
    assert first.access_key != second.access_key
    assert provider_from_account(first).secret_key == SK

    packed = bytearray(base64.b64decode(first.secret_key.removeprefix("enc:v2:")))
    packed[-1] ^= 1
    tampered = "enc:v2:" + base64.b64encode(packed).decode("ascii")
    for value, account_id, cloud_type, field in (
        (tampered, first.id, "aliyun", "secret_key"),
        (first.secret_key, second.id, "aliyun", "secret_key"),
        (first.secret_key, first.id, "tencent", "secret_key"),
        (first.secret_key, first.id, "aliyun", "access_key"),
    ):
        with pytest.raises(CloudCredentialError, match="integrity verification"):
            read_cloud_credential(value, account_id, cloud_type, field)

    account_service.update_account(db, first.id, CloudAccountUpdate(secret_key=SK + "-updated"))
    assert provider_from_account(first).secret_key == SK + "-updated"


def test_existing_credentials_reseal_in_place_and_can_roll_back(db, dedicated_key_file):
    account = CloudAccount(name="legacy", cloud_type="aliyun", access_key=encrypt(AK), secret_key=encrypt(SK))
    db.add(account)
    db.commit()

    assert process_credentials(db)["legacy_encrypted"] == 2
    assert process_credentials(db, "bound")["converted"] == 2
    db.commit()
    assert process_credentials(db, "bound")["converted"] == 0
    provider = provider_from_account(account)
    assert provider.access_key == AK and provider.secret_key == SK

    assert process_credentials(db, "legacy_encrypted")["converted"] == 2
    db.commit()
    assert decrypt(account.access_key) == AK and decrypt(account.secret_key) == SK


def test_failed_migration_keeps_original_ciphertext(db, dedicated_key_file):
    account = CloudAccount(name="damaged", cloud_type="aliyun", access_key=encrypt(AK), secret_key="enc:v1:invalid")
    db.add(account)
    db.commit()
    original_access_key = account.access_key
    with pytest.raises(CloudCredentialError, match="field secret_key"), db.begin_nested():
        process_credentials(db, "bound")
    assert account.access_key == original_access_key


def test_credentials_remain_encrypted_and_blank_update_keeps_existing_pair(db):
    payload = CloudAccountCreate(name="cloud", cloud_type="aliyun", access_key=AK, secret_key=SK)
    assert AK not in repr(payload) and SK not in repr(payload)
    assert SK not in payload.model_dump_json()
    created = account_service.create_account(db, payload)
    account = db.get(CloudAccount, created.id)
    original = (account.access_key, account.secret_key)
    assert all(value.startswith("enc:v1:") for value in original)
    assert decrypt(original[0]) == AK and decrypt(original[1]) == SK
    assert AK not in created.model_dump_json() and SK not in created.model_dump_json()

    account_service.update_account(db, account.id, CloudAccountUpdate(name="renamed", secret_key="  "))
    assert (account.access_key, account.secret_key) == original
    provider = provider_from_account(account)
    assert provider.access_key == AK and provider.secret_key == SK


def test_cloud_account_api_does_not_echo_credential_inputs_or_provider_config(api_client, db, auth_header):
    admin = User(username="credential-admin", password_hash="unused", role="admin", is_active=True)
    account = CloudAccount(name="legacy", cloud_type="aliyun", access_key=encrypt(AK), secret_key=encrypt(SK),
                           provider_config={"project_id": "proj", "nested": {"SecretAccessKey": SK, "DBPassword": SK}})
    db.add_all([admin, account])
    db.commit()
    headers = auth_header(admin)

    response = api_client.get("/api/accounts", headers=headers)
    assert response.status_code == 200
    assert SK not in response.text and AK not in response.text
    assert response.json()["data"][0]["provider_config"]["project_id"] == "proj"

    response = api_client.put(f"/api/accounts/{account.id}", headers=headers, json={"secret_key": f"enc:v1:{SK}"})
    assert response.status_code == 422
    assert SK not in response.text
    db.refresh(account)
    assert decrypt(account.secret_key) == SK


def test_sync_failure_redacts_known_keys_and_signed_fields(db, monkeypatch, caplog):
    account = CloudAccount(name="sync", cloud_type="aliyun", access_key=encrypt(AK), secret_key=encrypt(SK))
    db.add(account)
    db.commit()

    def broken_inventory():
        raise RuntimeError(f"403 AccessDenied {AK} {quote_plus(SK)} Signature=synthetic-signature")

    provider = build_provider("aliyun", AK, SK, regions=["cn-hangzhou"])
    monkeypatch.setattr(provider, "sync_resources", broken_inventory)
    monkeypatch.setattr(sync_service, "provider_from_account", lambda account: provider)
    task = sync_service.run_sync(db, account)

    assert task.status == "failed"
    assert "403 AccessDenied" in task.error_message
    for secret in (AK, SK, quote_plus(SK), "synthetic-signature"):
        assert secret not in task.error_message and secret not in caplog.text


def test_diagnostics_redact_known_and_labelled_credentials():
    provider = SimpleNamespace(access_key=AK, secret_key=SK)
    error = RuntimeError(f"denied {AK} {quote_plus(SK)}\nAuthorization: Bearer opaque-token\npassword='long password'")
    message = safe_error(provider, error)
    assert "denied" in message
    for secret in (AK, quote_plus(SK), "opaque-token", "long password"):
        assert secret not in message


def test_provider_payload_redaction_preserves_inventory_fields():
    from app.core.secret_redaction import redact_secret_fields

    data = {"InstanceId": "i-42", "UserData": SK, "Settings": {"DBPassword": SK, "VolumeKeyId": "kms-9"},
            "Tags": [{"Key": "api_token", "Value": SK}, {"Key": "environment", "Value": "prod"}]}
    redact = redact_secret_fields(data)
    assert SK not in str(redact)
    assert redact["InstanceId"] == "i-42" and redact["Settings"]["VolumeKeyId"] == "kms-9"
    assert redact["Tags"][1]["Value"] == "prod"


def test_baidu_signed_sdk_clients_require_tls(monkeypatch):
    provider = build_provider("baidu", AK, SK, regions=["bj"])
    for config in (provider._bcc("bj").config, provider._vpc("bj").config, provider._bos().config,
                   provider._dns().config, provider._billing_config()):
        assert config.protocol.name == "https"

    for endpoint in ("http://bcc.bj.baidubce.com", "https://unapproved.example", "https://name:password@bcc.bj.baidubce.com"):
        monkeypatch.setitem(provider.provider_config, "endpoint", endpoint)
        with pytest.raises(ValueError, match="官方 HTTPS"):
            provider._bcc("bj")


def test_aliyun_billing_requests_use_https(monkeypatch):
    from aliyunsdkcore.http import protocol_type

    provider = build_provider("aliyun", AK, SK)
    assert provider._billing_client().get_verify() is True
    protocols = []

    def bill(request):
        protocols.append(request.get_protocol_type())
        return b'{"Data":{"Items":{"Item":[]},"TotalCount":0}}'

    monkeypatch.setattr(provider, "_billing_client", lambda: SimpleNamespace(do_action_with_exception=bill))
    assert provider.get_monthly_cost().supported
    assert provider.get_cost_line_items("2026-11").supported
    assert len(protocols) == 2 and all(protocol is protocol_type.HTTPS for protocol in protocols)


def test_short_credential_names_and_password_hashes_are_removed_from_resource_payloads():
    from app.core.secret_redaction import redact_secret_fields
    raw = {'nested': {'AK': AK, 'SK': SK, 'token':'synthetic-token',
                      'password_hash':'synthetic-hash', 'password_encrypted':'synthetic-cipher'},
           'NextToken':'public-pagination', 'resource_name':'example'}
    assert redact_secret_fields(raw) == {'nested':{}, 'NextToken':'public-pagination', 'resource_name':'example'}


def test_account_and_host_credentials_are_not_returned_to_scrapers(api_client, db, auth_header):
    from app.models.cloud_resource import CloudResource
    from app.models.operations import OpsHostCredential
    admin = User(username='scrape-admin', role='admin', password_hash='synthetic-hash', is_active=True)
    viewer = User(username='scrape-viewer', role='viewer', password_hash='synthetic-hash', is_active=True)
    account = CloudAccount(name='scrape-cloud',cloud_type='aliyun',access_key=encrypt(AK),secret_key=encrypt(SK))
    db.add_all([admin,viewer,account]);db.flush()
    resource = CloudResource(account_id=account.id,cloud_type='aliyun',resource_type='ECS',instance_id='scrape-resource',status='Running',
        raw_data={'nested':{'AK':AK,'SK':SK,'password_hash':'synthetic-hash','token':'synthetic-token'}})
    db.add(resource);db.flush()
    credential = OpsHostCredential(resource_id=resource.id,username='synthetic-login',password_encrypted=encrypt(SK))
    db.add(credential);db.commit()
    for headers,code in [({},401),(auth_header(viewer),403),(auth_header(admin),200)]:
        response = api_client.get('/api/accounts',headers=headers)
        assert response.status_code == code
        assert AK not in response.text and SK not in response.text
    for path in [f'/api/cloud-resource-center/resources/{resource.id}','/api/ops/credentials']:
        response = api_client.get(path,headers=auth_header(admin))
        assert response.status_code == 200, response.text
        for secret in [AK,SK,'synthetic-hash','synthetic-token',credential.password_encrypted]:
            assert secret not in response.text
