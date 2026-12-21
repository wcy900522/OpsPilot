"""Security and audit tests for the controlled Helm Runner."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml
from sqlalchemy import select

from app.core.crypto import encrypt
from app.core.exceptions import AppException
from app.models.k8s import K8sCluster
from app.models.kubernetes_helm import KubernetesHelmOperation
from app.models.user import User
from app.services.helm_runner import HelmCommandError, HelmRunner
from app.services.kubernetes_helm_service import KubernetesHelmService
from app.schemas.kubernetes_center import (
    HelmReleaseInstallRequest,
    HelmReleaseRollbackRequest,
    HelmReleaseUninstallRequest,
    HelmReleaseUpgradeRequest,
)


@pytest.fixture
def seeded(db):
    user = User(username="helm-admin", password_hash="x", role="admin")
    cluster = K8sCluster(
        name="helm-cluster",
        api_server="https://k8s.example.test:6443",
        token=encrypt("service-account-token"),
        verify_tls=False,
        status="active",
    )
    db.add_all([user, cluster])
    db.commit()
    return user, cluster


def test_ephemeral_kubeconfig_uses_token_and_explicit_tls_policy(seeded):
    _, cluster = seeded
    content = HelmRunner._kubeconfig(cluster)
    assert "service-account-token" in content
    assert "insecure-skip-tls-verify: true" in content
    assert "https://k8s.example.test:6443" in content


def test_ephemeral_kubeconfig_supports_encrypted_client_certificate(seeded):
    _, cluster = seeded
    cluster.auth_type = "client_certificate"
    cluster.token = None
    cluster.client_cert = encrypt("-----BEGIN CERTIFICATE-----\nCERT\n-----END CERTIFICATE-----")
    cluster.client_key = encrypt("-----BEGIN PRIVATE KEY-----\nKEY\n-----END PRIVATE KEY-----")

    content = HelmRunner._kubeconfig(cluster)

    assert "client-certificate-data" in content
    assert "client-key-data" in content
    assert "BEGIN PRIVATE KEY" not in content


def test_chart_reference_rejects_flag_and_embedded_credentials():
    with pytest.raises(AppException):
        HelmRunner._validate_chart("--post-renderer")
    with pytest.raises(AppException):
        HelmRunner._validate_chart("https://user:password@example.test/chart.tgz")
    with pytest.raises(AppException):
        HelmRunner._validate_chart("/etc/passwd")
    with pytest.raises(AppException):
        HelmRunner._validate_chart("../../private-chart")
    assert HelmRunner._validate_chart("argo/argo-cd") == "argo/argo-cd"
    assert HelmRunner._validate_chart("argo-cd") == "argo-cd"
    assert HelmRunner._validate_chart("oci://registry.example.test/platform/api") == "oci://registry.example.test/platform/api"


def test_remote_helm_sources_are_denied_without_approved_origin(monkeypatch, seeded):
    _, cluster = seeded
    monkeypatch.setattr("app.services.helm_runner.settings.helm_allowed_repository_origins", "")
    install = HelmReleaseInstallRequest(
        release_name="api", namespace="default", chart="api",
        repository_url="https://charts.example.test/stable",
    )
    with pytest.raises(AppException) as error:
        asyncio.run(HelmRunner.install(cluster, install))
    assert error.value.status_code == 403
    with pytest.raises(AppException) as direct_error:
        asyncio.run(HelmRunner.upgrade(
            cluster, "default", "api", HelmReleaseUpgradeRequest(chart="oci://registry.example.test/api"),
        ))
    assert direct_error.value.status_code == 403

    monkeypatch.setattr(
        "app.services.helm_runner.settings.helm_allowed_repository_origins",
        "https://charts.example.test,oci://registry.example.test",
    )
    assert HelmRunner._validate_repository(install.repository_url) == install.repository_url
    with pytest.raises(AppException):
        HelmRunner._authorize_remote_source("https://127.0.0.1/chart.tgz")
    with pytest.raises(AppException):
        HelmRunner._authorize_remote_source("https://charts.example.test/chart.tgz?next=internal")
    with pytest.raises(AppException):
        HelmRunner._validate_repository("http://charts.example.test/stable")


def test_kubeconfig_insecure_mode_takes_precedence_over_stored_ca(monkeypatch):
    cluster = K8sCluster(
        name="tls-test",
        api_server="https://203.0.113.10:6443",
        auth_type="token",
        token="encrypted-token",
        ca_cert="-----BEGIN CERTIFICATE-----\nold-ca\n-----END CERTIFICATE-----",
        verify_tls=False,
    )
    monkeypatch.setattr("app.services.helm_runner.K8sService._k8s_headers", lambda _cluster: {"Authorization": "Bearer token"})

    payload = yaml.safe_load(HelmRunner._kubeconfig(cluster))
    config = payload["clusters"][0]["cluster"]
    assert config["insecure-skip-tls-verify"] is True
    assert "certificate-authority-data" not in config


def test_successful_operation_persists_hash_but_not_values(db, seeded):
    user, cluster = seeded
    called = False

    async def operation():
        nonlocal called
        called = True

    record = asyncio.run(KubernetesHelmService.execute(
        db,
        cluster_id=cluster.id,
        namespace="default",
        release_name="api",
        action="upgrade",
        chart="platform/api",
        values={"password": "not-persisted"},
        dry_run=True,
        user=user,
        client_ip="127.0.0.1",
        command=["helm", "upgrade", "api", "platform/api", "--values", "<redacted>"],
        operation=operation,
    ))

    assert called is True
    assert record.status == "validated"
    assert record.values_sha256 and len(record.values_sha256) == 64
    assert "not-persisted" not in str(record.command)
    assert not hasattr(record, "values")


def test_failed_operation_is_audited_and_returns_safe_application_error(db, seeded):
    user, cluster = seeded

    async def operation():
        raise HelmCommandError("chart validation failed")

    with pytest.raises(AppException) as error:
        asyncio.run(KubernetesHelmService.execute(
            db,
            cluster_id=cluster.id,
            namespace="default",
            release_name="api",
            action="install",
            user=user,
            client_ip=None,
            operation=operation,
        ))

    record = db.scalar(select(KubernetesHelmOperation))
    assert error.value.status_code == 422
    assert record.status == "failed"
    assert record.finished_at is not None
    assert record.error == "chart validation failed"


def test_running_release_operation_blocks_concurrent_change(db, seeded):
    user, cluster = seeded
    db.add(KubernetesHelmOperation(
        operation_id="already-running",
        cluster_id=cluster.id,
        namespace="default",
        release_name="api",
        action="upgrade",
        status="running",
        username=user.username,
        started_at=datetime.now(timezone.utc),
    ))
    db.commit()
    called = False

    async def operation():
        nonlocal called
        called = True

    with pytest.raises(AppException) as error:
        asyncio.run(KubernetesHelmService.execute(
            db,
            cluster_id=cluster.id,
            namespace="default",
            release_name="api",
            action="rollback",
            user=user,
            client_ip=None,
            operation=operation,
        ))
    assert error.value.status_code == 409
    assert called is False


def test_runner_builds_argument_arrays_for_every_lifecycle_action(monkeypatch, seeded):
    _, cluster = seeded
    captured = []
    monkeypatch.setattr(
        "app.services.helm_runner.settings.helm_allowed_repository_origins",
        "https://charts.example.test,oci://registry.example.test",
    )

    async def fake_execute(cls, target, args, **kwargs):
        assert target is cluster
        captured.append((args, kwargs))
        return ""

    monkeypatch.setattr(HelmRunner, "_execute", classmethod(fake_execute))
    install = HelmReleaseInstallRequest(
        release_name="api", namespace="default", chart="api", repository_url="https://charts.example.test/",
        version="1.2.3", values={"replicas": 2}, disable_openapi_validation=True, dry_run=True,
    )
    upgrade = HelmReleaseUpgradeRequest(
        chart="oci://registry.example.test/api", reuse_values=True,
        disable_openapi_validation=True, skip_hooks=True, dry_run=True,
    )
    rollback = HelmReleaseRollbackRequest(revision=2, dry_run=True)
    uninstall = HelmReleaseUninstallRequest(keep_history=True)

    asyncio.run(HelmRunner.install(cluster, install))
    asyncio.run(HelmRunner.upgrade(cluster, "default", "api", upgrade))
    asyncio.run(HelmRunner.rollback(cluster, "default", "api", rollback))
    asyncio.run(HelmRunner.uninstall(cluster, "default", "api", uninstall))

    assert captured[0][0][:3] == ["install", "api", "api"]
    assert "--repo" in captured[0][0] and "--dry-run=server" in captured[0][0]
    assert "--disable-openapi-validation" in captured[0][0]
    assert captured[0][1]["values"] == {"replicas": 2}
    assert captured[1][0][:3] == ["upgrade", "api", "oci://registry.example.test/api"]
    assert "--reuse-values" in captured[1][0]
    assert "--disable-openapi-validation" in captured[1][0]
    assert "--no-hooks" in captured[1][0]
    assert captured[2][0][:3] == ["rollback", "api", "2"] and "--dry-run" in captured[2][0]
    assert captured[3][0][:2] == ["uninstall", "api"] and "--keep-history" in captured[3][0]


def test_runner_preserves_atomic_rollback_grace_before_killing_process(monkeypatch, seeded):
    _, cluster = seeded
    observed: dict = {}
    monkeypatch.setenv("HTTPS_PROXY", "http://unexpected-proxy.test:8080")

    class FakeProcess:
        returncode = None

        async def communicate(self):
            return b"", b""

        def kill(self):
            observed["killed"] = True

        async def wait(self):
            observed["waited"] = True

    async def fake_subprocess(*_args, **kwargs):
        observed["proxy_inherited"] = "HTTPS_PROXY" in kwargs["env"]
        return FakeProcess()

    async def fake_wait_for(awaitable, timeout):
        observed["timeout"] = timeout
        awaitable.close()
        raise asyncio.TimeoutError

    monkeypatch.setattr(HelmRunner, "binary", staticmethod(lambda: Path("/bin/true")))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_subprocess)
    monkeypatch.setattr(asyncio, "wait_for", fake_wait_for)

    with pytest.raises(HelmCommandError, match="Helm操作超时"):
        asyncio.run(HelmRunner._execute(cluster, ["install", "api", "chart"], timeout_seconds=600))

    assert observed == {"timeout": 720, "killed": True, "waited": True, "proxy_inherited": False}
