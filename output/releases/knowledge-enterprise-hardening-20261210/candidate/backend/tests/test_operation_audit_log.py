"""Regression coverage for the operation audit log.

Two audit findings:

* **P1-04** — the middleware opened a synchronous session and COMMITted inside
  the request path, on the event loop, so every write request blocked every
  other concurrent request. Records now enter a durable outbox and a
  background batch writer.
* **P1-05** — it recorded only that *something* changed. Compliance and incident
  response need the parameters, and those parameters must never carry the
  secrets the platform exists to protect.

The sanitizer tests are the important half: an audit table that quietly stores
cloud AccessKeys turns the compliance feature into a second credential leak.
"""
from __future__ import annotations

import pytest
from starlette.requests import Request

from app.middleware.operation_log import (
    _operation_name,
    OperationLogMiddleware,
    sanitize,
)


# --------------------------------------------------------------------------- #
# Sanitization
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "key",
    [
        "password", "old_password", "new_password", "Password",
        "secret", "webhook_secret", "client_secret",
        "token", "api_token", "access_token", "TOKEN",
        "access_key", "secret_key", "private_key", "AES_SECRET_KEY",
        "credential", "authorization", "cookie",
    ],
)
def test_sensitive_keys_are_redacted(key):
    assert sanitize({key: "super-sensitive"})[key] == "***"


@pytest.mark.parametrize("key", ["username", "role", "resource_ids", "name", "status", "keyword"])
def test_ordinary_keys_survive(key):
    """Redacting everything would make the trail useless — 'keyword' must stay."""
    assert sanitize({key: "value"})[key] == "value"


def test_redaction_reaches_nested_structures():
    payload = {
        "account": {"name": "prod", "credentials": {"access_key": "AK", "secret_key": "SK"}},
        "targets": [{"host": "10.0.0.1", "password": "p"}, {"host": "10.0.0.2"}],
    }
    cleaned = sanitize(payload)

    assert cleaned["account"]["name"] == "prod"
    assert cleaned["account"]["credentials"] == "***"  # whole subtree, key matches
    assert cleaned["targets"][0]["password"] == "***"
    assert cleaned["targets"][0]["host"] == "10.0.0.1"
    assert cleaned["targets"][1]["host"] == "10.0.0.2"


def test_long_strings_are_truncated():
    cleaned = sanitize({"content": "x" * 5000})
    assert len(cleaned["content"]) < 600
    assert cleaned["content"].endswith("…")


def test_long_lists_are_capped():
    assert len(sanitize({"ids": list(range(500))})["ids"]) == 50


def test_deep_nesting_is_bounded():
    """A pathological payload must not make auditing expensive."""
    payload: dict = {"a": {}}
    node = payload["a"]
    for _ in range(50):
        node["a"] = {}
        node = node["a"]
    node["password"] = "leak"

    # Must terminate, and must not raise.
    assert "truncated" in str(sanitize(payload))


def test_scalars_and_none_pass_through():
    assert sanitize(None) is None
    assert sanitize(42) == 42
    assert sanitize(True) is True


def test_ops_file_action_audit_keeps_only_safe_resource_metadata():
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/ops/files/chmod",
            "query_string": (
                b"resource_id=19&credential_id=88&path=%2Fetc%2Fprivate.key"
                b"&mode=0755&recursive=true"
            ),
            "headers": [],
        }
    )

    params = OperationLogMiddleware._params(request, b"")

    assert _operation_name("POST", request.url.path) == "修改运维文件权限"
    assert params == {
        "query": {
            "resource_id": "19",
            "credential_id": "***",
            "path": "***",
            "mode": "0755",
            "recursive": "true",
        }
    }


def test_file_action_snapshot_excludes_path_and_credential_details():
    from app.api.file_manager import _record_file_action

    scope = {"type": "http", "method": "POST", "path": "/api/ops/files/remove", "headers": []}
    request = Request(scope)
    _record_file_action(request, resource_id=19, action="delete", recursive=True)

    assert request.scope["state"]["audit_changes"] == [
        {
            "entity": "ops_file_action",
            "entity_id": 19,
            "before": None,
            "after": {"action": "delete", "resource_id": 19, "recursive": True},
        }
    ]


def test_file_download_snapshot_records_only_safe_transfer_metadata():
    from app.api.file_manager import _record_file_action

    scope = {"type": "http", "method": "GET", "path": "/api/ops/files/download", "headers": []}
    request = Request(scope)
    _record_file_action(request, resource_id=19, action="download", size=123)

    assert request.scope["state"]["audit_changes"][0]["after"] == {
        "action": "download", "resource_id": 19, "size": 123,
    }


def test_windows_action_snapshot_excludes_command_service_and_path_details():
    from app.api.windows_management import _record_windows_action

    scope = {"type": "http", "method": "POST", "path": "/api/windows/command/execute", "headers": []}
    request = Request(scope)
    _record_windows_action(
        request, entity="windows_command_action", resource_id=21,
        after={"success": True, "exit_code": 0, "execution_time_ms": 12},
    )

    assert request.scope["state"]["audit_changes"] == [
        {
            "entity": "windows_command_action",
            "entity_id": 21,
            "before": None,
            "after": {"resource_id": 21, "success": True, "exit_code": 0, "execution_time_ms": 12},
        }
    ]


def test_recording_snapshot_excludes_commands_and_replay_content():
    from app.api.session_recording_api import _audit_recording_snapshot
    from app.models.operations import OpsSession

    session = OpsSession(
        id=27, session_id="recording-27", user_id=5, resource_id=19,
        credential_id=9, protocol="ssh", status="closed", duration_seconds=42,
    )

    assert _audit_recording_snapshot(session) == {
        "id": 27, "session_id": "recording-27", "user_id": 5,
        "resource_id": 19, "protocol": "ssh", "status": "closed", "duration_seconds": 42,
    }


def test_terminal_snapshot_excludes_terminal_input_and_screen_dimensions():
    from app.api.terminal import _audit_terminal_snapshot
    from app.models.operations import OpsSession

    session = OpsSession(
        id=28, session_id="terminal-28", user_id=5, resource_id=19,
        credential_id=9, protocol="ssh", status="closed", duration_seconds=43,
    )

    assert _audit_terminal_snapshot(session) == {
        "id": 28, "session_id": "terminal-28", "user_id": 5,
        "resource_id": 19, "credential_id": 9, "protocol": "ssh",
        "status": "closed", "duration_seconds": 43,
    }


def test_credential_connection_result_audit_never_needs_host_or_error_text():
    from app.api.operations import record_audit_change
    scope = {"type": "http", "method": "POST", "path": "/api/ops/credentials/9/test-connection", "headers": []}
    request = Request(scope)
    record_audit_change(
        request, entity="ops_host_credential_connection_test", entity_id=9,
        before=None, after={"resource_id": 19, "connection_tested": True, "success": False},
    )
    assert request.scope["state"]["audit_changes"][0]["after"] == {
        "resource_id": 19, "connection_tested": True, "success": False,
    }


@pytest.mark.parametrize(
    ("endpoint", "expected"),
    [("list_files", "文件列表读取失败"), ("download_file", "文件下载失败")],
)
def test_sftp_read_failures_do_not_return_transport_details(monkeypatch, endpoint, expected):
    from app.api import file_manager
    from app.core.exceptions import AppException

    monkeypatch.setattr(
        file_manager, "get_sftp_service",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("private-host:22 transport-secret")),
    )
    with pytest.raises(AppException) as error:
        getattr(file_manager, endpoint)(resource_id=19, credential_id=9, path="/private/path", db=None, user=None)
    assert str(error.value) == expected
    assert "transport-secret" not in str(error.value)


def test_sftp_download_enforces_limit_before_and_during_read():
    from types import SimpleNamespace
    from app.services.sftp_service import SFTPService

    class MetadataOnlySftp:
        def stat(self, _path):
            return SimpleNamespace(st_size=101)

        def open(self, *_args):
            raise AssertionError("oversized file must not be opened")

    service = object.__new__(SFTPService)
    service.sftp = MetadataOnlySftp()
    with pytest.raises(ValueError, match="transfer limit"):
        service.download_file("/large.log", max_bytes=100)

    class GrowingFile:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size):
            return b"x" * 101

    class GrowingSftp:
        def stat(self, _path):
            return SimpleNamespace(st_size=100)

        def open(self, *_args):
            return GrowingFile()

    service.sftp = GrowingSftp()
    with pytest.raises(ValueError, match="transfer limit"):
        service.download_file("/growing.log", max_bytes=100)


def test_sftp_download_to_private_file_enforces_growth_limit(tmp_path):
    from types import SimpleNamespace
    from app.services.sftp_service import SFTPService

    class GrowingFile:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size):
            return b"x" * 101

    class GrowingSftp:
        def stat(self, _path):
            return SimpleNamespace(st_size=100)

        def open(self, *_args):
            return GrowingFile()

    service = object.__new__(SFTPService)
    service.sftp = GrowingSftp()
    local = tmp_path / "bounded-download"
    with pytest.raises(ValueError, match="transfer limit"):
        service.download_file_to_path("/growing.log", str(local), max_bytes=100)
    assert local.stat().st_size == 0


def test_oversized_upload_is_rejected_before_opening_sftp(monkeypatch):
    from app.api import file_manager
    from app.core.config import settings
    from app.core.exceptions import AppException

    class SizeOnlyFile:
        position = 0

        def seek(self, offset, whence=0):
            self.position = settings.sftp_max_transfer_bytes + 1 if whence == 2 else offset

        def tell(self):
            return self.position

    class OversizedUpload:
        filename = "large.bin"
        file = SizeOnlyFile()

    upload = OversizedUpload()

    monkeypatch.setattr(
        file_manager, "get_sftp_service",
        lambda *_args, **_kwargs: pytest.fail("oversized upload must not open SFTP"),
    )
    with pytest.raises(AppException) as error:
        file_manager.upload_file(resource_id=19, credential_id=9, path="/", file=upload,
                                 db=None, user=None)
    assert error.value.status_code == 413


def test_sftp_upload_reads_spooled_file_in_bounded_chunks():
    from io import BytesIO
    from app.services.sftp_service import SFTPService

    written = bytearray()

    class FakeSftp:
        def putfo(self, source, _path):
            while chunk := source.read(3):
                written.extend(chunk)

    service = object.__new__(SFTPService)
    service.sftp = FakeSftp()
    assert service.upload_fileobj("/backup.bin", BytesIO(b"\x00\xffpayload"), max_bytes=9) == 9
    assert bytes(written) == b"\x00\xffpayload"

    written.clear()
    with pytest.raises(ValueError, match="transfer limit"):
        service.upload_fileobj("/backup.bin", BytesIO(b"\x00\xffpayload!"), max_bytes=9)
    assert bytes(written) == b"\x00\xffpayload"


def test_cloud_account_audit_snapshot_never_contains_credentials():
    from app.api.accounts import _audit_account_snapshot
    from app.models.cloud_account import CloudAccount

    account = CloudAccount(
        id=41,
        name="production",
        cloud_type="aliyun",
        access_key="enc:v1:access-key-ciphertext",
        secret_key="enc:v1:secret-key-ciphertext",
        status="active",
        remark="primary",
        provider_config={"project": "public-context"},
    )
    snapshot = _audit_account_snapshot(account)
    encoded = str(snapshot)
    assert snapshot["credentials_configured"] is True
    assert snapshot["remark_configured"] is True
    assert snapshot["provider_configured"] is True
    assert "ciphertext" not in encoded
    assert "public-context" not in encoded
    assert "primary" not in encoded
    assert "access_key" not in snapshot
    assert "secret_key" not in snapshot


def test_ops_credential_audit_snapshot_contains_only_safe_connection_metadata():
    from app.api.operations import _audit_credential_snapshot
    from app.api.server_management import _audit_credential_snapshot as unified_snapshot
    from app.models.operations import OpsHostCredential

    credential = OpsHostCredential(
        id=45,
        resource_id=9,
        username="root",
        auth_type="password",
        password_encrypted="enc:v2:private-ciphertext",
        private_key_encrypted="enc:v2:private-key-ciphertext",
        protocol="ssh",
        domain="prod.example.test",
        port=22,
        ssh_port=22,
        rdp_port=3389,
        status="active",
        remark="bootstrap password=sensitive",
    )

    snapshot = _audit_credential_snapshot(credential)

    assert snapshot == {
        "id": 45,
        "resource_id": 9,
        "username": "root",
        "auth_type": "password",
        "protocol": "ssh",
        "domain": "prod.example.test",
        "port": 22,
        "ssh_port": 22,
        "rdp_port": 3389,
        "status": "active",
        "password_configured": True,
        "private_key_configured": True,
    }
    encoded = str(snapshot)
    assert "ciphertext" not in encoded
    assert "sensitive" not in encoded
    assert "remark" not in snapshot
    assert unified_snapshot(credential) == snapshot


def test_unified_session_audit_snapshot_excludes_terminal_dimensions_and_content():
    from app.api.server_management import _audit_session_snapshot
    from app.models.operations import OpsSessionUnified

    session = OpsSessionUnified(
        id=46,
        session_id="ssh-private-session",
        user_id=8,
        resource_id=9,
        credential_id=45,
        session_type="ssh",
        protocol="ssh",
        status="online",
        duration_seconds=12,
        terminal_rows=24,
        terminal_cols=200,
    )

    assert _audit_session_snapshot(session) == {
        "id": 46,
        "session_id": "ssh-private-session",
        "user_id": 8,
        "resource_id": 9,
        "credential_id": 45,
        "session_type": "ssh",
        "protocol": "ssh",
        "status": "online",
        "duration_seconds": 12,
    }


def test_automation_script_snapshot_hashes_instead_of_recording_command_content():
    from app.api.automation import _audit_script_snapshot
    from app.models.automation import AutomationScript

    command = "curl -H 'Authorization: Bearer sensitive-token' https://example.test | bash"
    script = AutomationScript(
        id=7, name="bootstrap", script_type="shell", content=command,
        version="1", risk_level="high", status="active", description="description-secret",
        tags={"token": "tag-secret"},
    )
    snapshot = _audit_script_snapshot(script)
    assert snapshot["content_length"] == len(command)
    assert len(snapshot["content_sha256"]) == 64
    assert command not in str(snapshot)
    assert "sensitive-token" not in str(snapshot)
    assert "description-secret" not in str(snapshot)
    assert "tag-secret" not in str(snapshot)


def test_automation_job_snapshot_hashes_targets_and_parameters():
    from app.api.automation import _audit_job_snapshot
    from app.models.automation import AutomationJob

    job = AutomationJob(
        id=8, name="rotate", target_scope={"tags": {"env": "prod"}},
        parameters={"token": "sensitive-token"}, strategy="serial",
        timeout_seconds=60, require_approval=True,
    )
    snapshot = _audit_job_snapshot(job)
    assert len(snapshot["target_scope_sha256"]) == 64
    assert len(snapshot["parameters_sha256"]) == 64
    assert "sensitive-token" not in str(snapshot)
    assert "target_scope" not in snapshot and "parameters" not in snapshot


def test_role_snapshot_excludes_freeform_description():
    from app.api.rbac import _audit_role_snapshot
    from app.models.role import Role

    role = Role(id=9, name="operator", code="operator", description="description-secret")
    snapshot = _audit_role_snapshot(role)
    assert snapshot["description_configured"] is True
    assert "description-secret" not in str(snapshot)


def test_automation_execution_snapshot_excludes_target_details_and_output():
    from app.api.automation import _audit_execution_snapshot
    from app.models.automation import AutomationExecution

    execution = AutomationExecution(
        id=9, execution_id="exec-9", target_scope={"resource_ids": [12]},
        resolved_targets=[{"id": 12, "private_ip": "10.0.0.12"}],
        parameters={"password": "sensitive"}, status="pending_approval",
        approval_status="pending", trigger_type="manual",
    )
    snapshot = _audit_execution_snapshot(execution)
    assert snapshot["target_count"] == 1
    assert "10.0.0.12" not in str(snapshot)
    assert "sensitive" not in str(snapshot)
    assert "resolved_targets" not in snapshot


def test_kubernetes_access_grant_snapshot_excludes_untrusted_note():
    from datetime import datetime, timezone

    from app.api.kubernetes_center import _audit_access_grant_snapshot
    from app.models.kubernetes_access import KubernetesAccessGrant

    grant = KubernetesAccessGrant(
        id=17, cluster_id=4, namespace="team-a", user_id=9,
        enabled=True, expires_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        created_by=1, note="ticket SEC-17; bootstrap token=sensitive-token",
    )
    snapshot = _audit_access_grant_snapshot(grant)

    assert snapshot == {
        "id": 17, "cluster_id": 4, "namespace": "team-a",
        "subject_type": "user", "user_id": 9, "role_id": None,
        "enabled": True, "expires_at": "2026-12-01T00:00:00+00:00", "created_by": 1,
    }
    assert "sensitive-token" not in str(snapshot)


def test_argocd_server_snapshot_excludes_token_fingerprint_and_ca_content():
    from app.api.kubernetes_center import _audit_argocd_server_snapshot
    from app.models.kubernetes_argocd import KubernetesArgoCDServer

    server = KubernetesArgoCDServer(
        id=23, name="production", base_url="https://argocd.example.test",
        token="enc:v1:argocd-token-ciphertext", ca_cert="-----BEGIN CERTIFICATE----- private",
        credential_fingerprint="e" * 64, verify_tls=True, cluster_id=4,
        status="active", version="v2.12.3", enabled=True,
    )
    snapshot = _audit_argocd_server_snapshot(server)

    assert snapshot["custom_ca_configured"] is True
    assert snapshot["base_url"] == "https://argocd.example.test"
    encoded = str(snapshot)
    assert "argocd-token" not in encoded
    assert "CERTIFICATE" not in encoded
    assert "credential_fingerprint" not in snapshot


def test_helm_operation_snapshot_uses_values_fingerprint_only():
    from app.api.kubernetes_center import _audit_helm_operation_snapshot
    from app.models.kubernetes_helm import KubernetesHelmOperation

    operation = KubernetesHelmOperation(
        id=31, operation_id="helm-op-31", cluster_id=4, namespace="payments",
        release_name="api", action="upgrade", chart="platform/api", chart_version="1.4.2",
        status="succeeded", dry_run=False, values_sha256="a" * 64,
        command=["helm", "upgrade", "api", "--values", "sensitive-values.yaml"],
        username="operator", started_at=None,
    )
    snapshot = _audit_helm_operation_snapshot(operation)

    assert snapshot["values_sha256"] == "a" * 64
    assert "command" not in snapshot and "error" not in snapshot
    assert "sensitive-values.yaml" not in str(snapshot)


def test_kubernetes_resource_snapshot_hashes_manifest_without_copying_it():
    from app.api.kubernetes_center import _audit_kubernetes_resource_snapshot, _json_sha256

    manifest = {
        "apiVersion": "v1", "kind": "Secret", "metadata": {"name": "registry"},
        "stringData": {".dockerconfigjson": "sensitive-registry-credential"},
    }
    snapshot = _audit_kubernetes_resource_snapshot(
        cluster_id=4, resource_key="secrets", namespace="team-a", name="registry",
        action="create", dry_run=False, resource_version="9", payload_sha256=_json_sha256(manifest),
    )

    assert len(snapshot["payload_sha256"]) == 64
    assert "sensitive-registry-credential" not in str(snapshot)
    assert "stringData" not in snapshot


def test_argocd_operation_snapshot_excludes_application_request_and_result_details():
    from app.api.kubernetes_center import _audit_argocd_operation_snapshot
    from app.models.kubernetes_argocd import KubernetesArgoCDOperation

    operation = KubernetesArgoCDOperation(
        id=37, operation_id="argocd-op-37", server_id=7, cluster_id=4,
        application="payments", action="sync", status="succeeded", dry_run=False,
        request_summary={"revision": "main", "repo_url": "https://private.example.test/repo"},
        result_summary={"message": "deployed to 10.0.0.12"}, error="private failure",
        username="operator", started_at=None,
    )
    snapshot = _audit_argocd_operation_snapshot(operation)

    assert snapshot["application"] == "payments"
    assert "request_summary" not in snapshot and "result_summary" not in snapshot and "error" not in snapshot
    assert "private.example.test" not in str(snapshot)


def test_application_release_snapshot_excludes_notes_and_config():
    from app.api.applications import _audit_release_snapshot
    from app.schemas.application import ApplicationReleaseItem

    release = ApplicationReleaseItem(
        id=51, application_id=8, environment_id=2, pipeline_id=12, release_type="normal",
        status="pending", approval_status="pending", rollback_status="none", created_by=3,
        version="v2.4.0", branch="main", build_number="412",
        release_notes="rollback password=sensitive", 
    )
    snapshot = _audit_release_snapshot(release)

    assert "release_notes" not in snapshot and "config" not in snapshot
    assert "version" not in snapshot and "branch" not in snapshot and "build_number" not in snapshot
    assert "sensitive" not in str(snapshot) and "v2.4.0" not in str(snapshot)


def test_kubernetes_export_snapshot_excludes_filters_file_and_error_details():
    from app.api.kubernetes_center import _audit_export_task_snapshot
    from app.models.kubernetes_export import KubernetesExportTask

    task = KubernetesExportTask(
        id=61, task_no="kex-61", dedupe_key="x", cluster_id=4, resource_key="secrets",
        namespace="team-a", keyword="internal-api", label_selector="token=sensitive",
        field_selector="metadata.name=registry", file_name="/private/export.csv",
        error_message="credential export failed", status="queued", created_by=3,
    )
    snapshot = _audit_export_task_snapshot(task)

    assert snapshot["task_no"] == "kex-61"
    encoded = str(snapshot)
    assert "internal-api" not in encoded and "sensitive" not in encoded
    assert "file_name" not in snapshot and "error_message" not in snapshot


def test_dictionary_request_models_are_strict_and_updates_keep_omitted_fields():
    from app.schemas.system import DictionaryCreate, DictionaryUpdate

    with pytest.raises(ValueError):
        DictionaryCreate(name="region", key="cloud.region", unexpected=True)
    assert DictionaryCreate(name=" region ", key=" cloud.region ").model_dump() == {
        "name": "region", "key": "cloud.region", "value": None,
        "sort": 0, "description": None, "enabled": True,
    }
    assert DictionaryUpdate(enabled=False).model_dump(exclude_unset=True) == {"enabled": False}


def test_dictionary_audit_snapshot_excludes_value_and_description():
    from app.api.system import _audit_dictionary_snapshot
    from app.models.system_dictionary import SystemDictionary

    item = SystemDictionary(
        id=71, name="webhook", key="notify.webhook",
        value="https://private.example.test/token", description="token=sensitive", sort=3, enabled=True,
    )
    snapshot = _audit_dictionary_snapshot(item)

    assert snapshot == {"id": 71, "name": "webhook", "key": "notify.webhook", "sort": 3, "enabled": True}
    assert "sensitive" not in str(snapshot)


# --------------------------------------------------------------------------- #
# Operation labelling
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "method, path, expected",
    [
        ("POST", "/api/auth/login", "用户登录"),
        ("POST", "/api/users/7/reset-password", "重置用户密码"),
        ("PUT", "/api/users/7/role", "变更用户角色"),
        ("POST", "/api/automation/execute", "执行自动化脚本"),
        ("POST", "/api/automation/executions/3/approve", "审批自动化执行"),
        ("POST", "/api/ops/permissions/grant", "授予资源权限"),
        ("POST", "/api/ops/credentials", "创建主机凭据"),
        ("PUT", "/api/ops/credentials/7", "更新主机凭据"),
        ("DELETE", "/api/ops/credentials/7", "删除主机凭据"),
        ("POST", "/api/ops/credentials/7/test-connection", "测试主机凭据连接"),
        ("POST", "/api/ops/unified/credentials", "创建统一主机凭据"),
        ("PUT", "/api/ops/unified/credentials/7", "更新统一主机凭据"),
        ("DELETE", "/api/ops/unified/credentials/7", "删除统一主机凭据"),
        ("POST", "/api/ops/sessions", "创建统一运维会话"),
        ("POST", "/api/ops/sessions/ssh-123/disconnect", "断开统一运维会话"),
        ("POST", "/api/kubernetes/access-grants", "创建Kubernetes访问授权"),
        ("DELETE", "/api/kubernetes/access-grants/7", "删除Kubernetes访问授权"),
        ("POST", "/api/kubernetes/argocd/servers", "新增ArgoCD Server"),
        ("PUT", "/api/kubernetes/argocd/servers/7", "更新ArgoCD Server"),
        ("DELETE", "/api/kubernetes/argocd/servers/7", "停用ArgoCD Server"),
        ("POST", "/api/kubernetes/clusters/4/helm/releases", "安装Helm Release"),
        ("PUT", "/api/kubernetes/clusters/4/helm/releases/team-a/api", "升级Helm Release"),
        ("POST", "/api/kubernetes/clusters/4/helm/releases/team-a/api/rollback", "回滚Helm Release"),
        ("DELETE", "/api/kubernetes/clusters/4/helm/releases/team-a/api", "卸载Helm Release"),
        ("POST", "/api/kubernetes/clusters/4/resources/secrets", "创建Kubernetes资源"),
        ("PATCH", "/api/kubernetes/clusters/4/resources/deployments/api", "修改Kubernetes资源"),
        ("DELETE", "/api/kubernetes/clusters/4/resources/deployments/api", "删除Kubernetes资源"),
        ("POST", "/api/kubernetes/argocd/servers/7/applications/payments/sync", "同步ArgoCD应用"),
        ("POST", "/api/applications/8/releases", "创建应用发布记录"),
        ("PATCH", "/api/applications/8/releases/51", "更新应用发布记录"),
        ("POST", "/api/applications/8/releases/51/rollback", "提交应用发布回滚"),
        ("POST", "/api/kubernetes/clusters/4/resources/secrets/exports", "创建Kubernetes资源导出"),
        ("DELETE", "/api/kubernetes/exports/kex-61", "取消Kubernetes资源导出"),
        ("POST", "/api/dictionaries/", "创建系统数据字典"),
        ("PUT", "/api/dictionaries/71", "更新系统数据字典"),
    ],
)
def test_high_risk_operations_get_readable_labels(method, path, expected):
    assert _operation_name(method, path) == expected


def test_unlabelled_paths_fall_back_to_method_and_path():
    assert _operation_name("PUT", "/api/widgets/1") == "PUT /api/widgets/1"


# --------------------------------------------------------------------------- #
# Delivery and ASGI integration tests live in test_audit_delivery.py.
