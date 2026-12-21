"""Unit tests for K8s service."""
import base64
import json
import time
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import pytest
from starlette.requests import Request

from app.api import k8s_management
from app.middleware.operation_log import OperationLogMiddleware
from app.models.k8s import K8sCluster, K8sDeployment, HelmRelease, ArgoCDApplication
from app.models.user import User
from app.schemas.k8s_resource import (
    K8sClusterCreate,
    K8sClusterUpdate,
    K8sDeploymentCreate,
    K8sDeploymentUpdate,
    K8sIngressCreate,
    K8sNamespaceCreate,
    K8sServiceCreate,
    ArgoCDApplicationCreate,
    HelmReleaseCreate,
)
from app.services.k8s_service import K8sService
from app.core.exceptions import AppException


@pytest.fixture(autouse=True)
def allow_test_kubernetes_api_targets(monkeypatch):
    """Keep test hostnames explicit while production remains fail-closed."""
    from app.core.config import settings

    monkeypatch.setattr(
        settings,
        "kubernetes_api_allowed_targets",
        ",".join([
            "test.k8s.local",
            "self-signed.k8s.local",
            "expired.k8s.local",
            "mtls.k8s.local",
            "other.k8s.local",
            "test1.k8s.local",
            "test2.k8s.local",
        ]),
    )


class TestK8sService:
    """Test cases for K8s service."""

    def test_create_cluster(self, db):
        """Test creating a K8s cluster."""
        cluster = K8sService.create_cluster(
            db=db,
            name="test-cluster",
            api_server="https://test.k8s.local",
            token="test-token",
            cluster_type="generic",
        )
        assert cluster.id is not None
        assert cluster.name == "test-cluster"
        assert cluster.api_server == "https://test.k8s.local"
        assert cluster.status == "unknown"
        assert cluster.verify_tls is True

    def test_legacy_cluster_routes_audit_safe_committed_lifecycle(self, db):
        admin = User(username="k8s-audit-admin", password_hash="hash", role="admin", is_active=True)
        db.add(admin)
        db.commit()
        request = Request({
            "type": "http", "method": "POST", "path": "/api/k8s-clusters/", "query_string": b"", "headers": [],
        })
        created = k8s_management.create_cluster(
            request,
            K8sClusterCreate(
                name="audit-cluster",
                api_server="https://test.k8s.local",
                token="cluster-token-must-not-be-audited",
                namespace_filter={"include": ["private-namespace"]},
            ),
            db=db,
            current_user=admin,
        )
        cluster_id = created["data"]["id"]
        k8s_management.update_cluster(
            cluster_id,
            request,
            K8sClusterUpdate(discovery_enabled=False),
            db=db,
            current_user=admin,
        )
        k8s_management.delete_cluster(cluster_id, request=request, db=db, current_user=admin)

        changes = request.scope["state"]["audit_changes"]
        assert [change["entity"] for change in changes] == ["k8s_cluster", "k8s_cluster", "k8s_cluster"]
        assert changes[0]["after"] == {
            "id": cluster_id,
            "name": "audit-cluster",
            "cluster_type": "generic",
            "auth_type": "token",
            "verify_tls": True,
            "status": "unknown",
            "environment_id": None,
            "cloud_account_id": None,
            "credentials_configured": True,
            "ca_configured": False,
            "namespace_filter_configured": True,
            "discovery_enabled": True,
            "discovery_interval_minutes": 360,
            "discovery_timeout_seconds": 300,
            "maintenance_window_configured": False,
            "has_last_sync": False,
        }
        assert changes[1]["after"]["discovery_enabled"] is False
        assert changes[2]["after"] == {"deleted": True}
        assert "cluster-token-must-not-be-audited" not in str(changes)
        assert "private-namespace" not in str(changes)

    def test_legacy_kubernetes_request_payloads_are_never_copied_to_generic_audit(self):
        request = Request({
            "type": "http", "method": "POST", "path": "/api/k8s-clusters/", "query_string": b"", "headers": [],
        })
        params = OperationLogMiddleware._params(
            request,
            b'{"api_server":"https://private.example.test","token":"secret","namespace_filter":{"x":"private"}}',
        )

        assert params == {"body": "***"}

    def test_legacy_kubernetes_resource_routes_audit_safe_lifecycle(self, db):
        admin = User(username="k8s-resource-audit-admin", password_hash="hash", role="admin", is_active=True)
        db.add(admin)
        db.commit()
        cluster = K8sService.create_cluster(
            db, name="resource-audit-cluster", api_server="https://test.k8s.local", token="test-token",
        )
        request = Request({
            "type": "http", "method": "POST", "path": f"/api/k8s-clusters/{cluster.id}/resources", "query_string": b"", "headers": [],
        })
        namespace = k8s_management.create_namespace(
            cluster.id,
            K8sNamespaceCreate(name="audit", labels={"private": "label"}, raw_data={"secret": "raw"}),
            request=request,
            db=db,
            current_user=admin,
        )
        service = k8s_management.create_service(
            cluster.id,
            K8sServiceCreate(
                namespace="audit", name="api", service_type="ClusterIP", cluster_ip="10.0.0.1",
                ports=[{"port": 443}], selector={"private": "selector"}, raw_data={"secret": "raw"},
            ),
            request=request,
            db=db,
            current_user=admin,
        )
        ingress = k8s_management.create_ingress(
            cluster.id,
            K8sIngressCreate(
                namespace="audit", name="api", hosts=["private.example.test"],
                paths=[{"path": "/private"}], address="10.0.0.2", tls={"secret": "private"}, raw_data={"secret": "raw"},
            ),
            request=request,
            db=db,
            current_user=admin,
        )
        deployment = k8s_management.create_deployment(
            cluster.id,
            K8sDeploymentCreate(
                namespace="audit", name="api", image="private.registry/api:1", replicas=2, raw_data={"secret": "raw"},
            ),
            request=request,
            db=db,
            current_user=admin,
        )
        deployment_id = deployment["data"]["id"]
        k8s_management.update_deployment(
            cluster.id,
            deployment_id,
            K8sDeploymentUpdate(image="private.registry/api:2", replicas=3),
            request=request,
            db=db,
            current_user=admin,
        )
        k8s_management.delete_deployment(cluster.id, deployment_id, request=request, db=db, current_user=admin)
        k8s_management.delete_service(cluster.id, "api", request=request, db=db, current_user=admin, namespace="audit")
        k8s_management.delete_ingress(cluster.id, "api", request=request, db=db, current_user=admin, namespace="audit")
        k8s_management.delete_namespace(cluster.id, "audit", request=request, db=db, current_user=admin)

        changes = request.scope["state"]["audit_changes"]
        assert [change["entity"] for change in changes] == [
            "k8s_namespace", "k8s_service", "k8s_ingress", "k8s_deployment", "k8s_deployment",
            "k8s_deployment", "k8s_service", "k8s_ingress", "k8s_namespace",
        ]
        assert changes[0]["after"] == {
            "id": namespace["data"]["id"], "cluster_id": cluster.id, "name": "audit", "status": "Active",
            "labels_configured": True, "raw_data_configured": True,
        }
        assert changes[1]["after"]["port_count"] == 1
        assert changes[1]["after"]["selector_configured"] is True
        assert changes[2]["after"]["host_count"] == 1
        assert changes[2]["after"]["path_count"] == 1
        assert changes[3]["after"]["image_configured"] is True
        assert changes[4]["after"]["replicas"] == 3
        assert all(change["after"] == {"deleted": True} for change in changes[5:])
        for secret in ("private.example.test", "private.registry/api:1", "private.registry/api:2", "private"):
            assert secret not in str(changes)

    def test_legacy_helm_and_argocd_routes_audit_safe_lifecycle(self, db):
        admin = User(username="k8s-delivery-audit-admin", password_hash="hash", role="admin", is_active=True)
        db.add(admin)
        db.commit()
        cluster = K8sService.create_cluster(
            db, name="delivery-audit-cluster", api_server="https://test.k8s.local", token="test-token",
        )
        request = Request({
            "type": "http", "method": "POST", "path": "/api/helm-releases/", "query_string": b"", "headers": [],
        })
        helm = k8s_management.create_helm_release(
            HelmReleaseCreate(
                cluster_id=cluster.id, namespace="audit", release_name="api",
                chart_name="private/chart", chart_version="private-version",
                values={"secret": "private-values"}, raw_data={"secret": "private-raw"},
            ),
            request=request,
            db=db,
            current_user=admin,
        )
        helm_id = helm["data"]["id"]
        k8s_management.rollback_helm_release(helm_id, request=request, db=db, current_user=admin)
        k8s_management.delete_helm_release(helm_id, request=request, db=db, current_user=admin)
        argocd = k8s_management.create_argocd_app(
            ArgoCDApplicationCreate(
                name="audit-app", cluster_id=cluster.id, repo_url="https://private.example.test/repo",
                target_revision="private-revision", sync_policy={"private": "policy"}, raw_data={"secret": "raw"},
            ),
            request=request,
            db=db,
            current_user=admin,
        )
        app_id = argocd["data"]["id"]
        k8s_management.sync_argocd_app_by_name("audit-app", request=request, db=db, current_user=admin)
        k8s_management.rollback_argocd_app_by_name("audit-app", request=request, db=db, current_user=admin)
        k8s_management.delete_argocd_app(app_id, request=request, db=db, current_user=admin)

        changes = request.scope["state"]["audit_changes"]
        assert [change["entity"] for change in changes] == [
            "k8s_helm_release", "k8s_helm_release_rollback", "k8s_helm_release",
            "k8s_argocd_application", "k8s_argocd_application_sync", "k8s_argocd_application_rollback",
            "k8s_argocd_application",
        ]
        assert changes[0]["after"] == {
            "id": helm_id, "cluster_id": cluster.id, "namespace": "audit", "release_name": "api",
            "status": "deployed", "chart_configured": True, "chart_version_configured": True,
            "values_configured": True, "raw_data_configured": True,
        }
        assert changes[2]["after"] == {"deleted": True}
        assert changes[3]["after"]["repo_configured"] is True
        assert changes[3]["after"]["revision_configured"] is True
        assert changes[4]["after"]["sync_status"] == "Synced"
        assert changes[5]["after"]["sync_status"] == "OutOfSync"
        assert changes[6]["after"] == {"deleted": True}
        for secret in (
            "private/chart", "private-version", "private-values", "private-raw",
            "private.example.test", "private-revision",
        ):
            assert secret not in str(changes)

    def test_cluster_can_disable_tls_verification(self, db):
        """TLS verification can be disabled explicitly for a private test cluster."""
        cluster = K8sService.create_cluster(
            db=db,
            name="self-signed-cluster",
            api_server="https://self-signed.k8s.local",
            token="test-token",
            verify_tls=False,
        )

        assert cluster.verify_tls is False
        assert K8sService._k8s_verify(cluster) is False

        updated = K8sService.update_cluster(
            db=db,
            cluster_id=cluster.id,
            verify_tls=True,
        )
        assert updated.verify_tls is True
        assert K8sService._k8s_verify(updated) is True

    def test_expired_jwt_is_reported_before_request(self, db):
        """An expired Token should produce an actionable authentication error."""
        encode = lambda value: base64.urlsafe_b64encode(  # noqa: E731
            json.dumps(value).encode()
        ).decode().rstrip("=")
        expired_token = ".".join(
            [
                encode({"alg": "none", "typ": "JWT"}),
                encode({"exp": int(time.time()) - 60}),
                "signature",
            ]
        )
        cluster = K8sService.create_cluster(
            db=db,
            name="expired-token-cluster",
            api_server="https://expired.k8s.local",
            token=expired_token,
        )

        with pytest.raises(AppException) as exc_info:
            K8sService._k8s_headers(cluster)

        assert exc_info.value.status_code == 401
        assert exc_info.value.code == "k8s_token_expired"
        assert "Token已过期" in exc_info.value.message

    def test_kubeconfig_import_normalizes_embedded_token_and_ca(self):
        ca = "-----BEGIN CERTIFICATE-----\nTEST\n-----END CERTIFICATE-----\n"
        config = {
            "apiVersion": "v1",
            "kind": "Config",
            "current-context": "production",
            "clusters": [{"name": "target", "cluster": {
                "server": "https://k8s.example.test:6443",
                "certificate-authority-data": base64.b64encode(ca.encode()).decode(),
            }}],
            "users": [{"name": "operator", "user": {"token": "service-account-token"}}],
            "contexts": [{"name": "production", "context": {
                "cluster": "target", "user": "operator", "namespace": "platform",
            }}],
        }

        result = K8sService.parse_kubeconfig(json.dumps(config))

        assert result["api_server"] == "https://k8s.example.test:6443"
        assert result["auth_type"] == "token"
        assert result["token"] == "service-account-token"
        assert result["ca_cert"] == ca
        assert result["default_namespace"] == "platform"

    def test_kubeconfig_import_rejects_exec_and_server_file_references(self):
        base_config = {
            "apiVersion": "v1",
            "kind": "Config",
            "current-context": "target",
            "clusters": [{"name": "target", "cluster": {"server": "https://k8s.example.test"}}],
            "contexts": [{"name": "target", "context": {"cluster": "target", "user": "operator"}}],
        }
        exec_config = {**base_config, "users": [{"name": "operator", "user": {
            "exec": {"command": "malicious-plugin"},
        }}]}
        with pytest.raises(AppException) as error:
            K8sService.parse_kubeconfig(json.dumps(exec_config))
        assert error.value.code == "k8s_kubeconfig_dynamic_auth_unsupported"

        file_config = {**base_config, "users": [{"name": "operator", "user": {
            "tokenFile": "/etc/shadow",
        }}]}
        with pytest.raises(AppException) as error:
            K8sService.parse_kubeconfig(json.dumps(file_config))
        assert "禁止引用" in error.value.message

    def test_client_certificate_is_encrypted_and_expiry_is_diagnosed(self, db):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "opspilot-test")])
        expires_at = datetime.now(timezone.utc) + timedelta(days=3)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.now(timezone.utc) - timedelta(minutes=1))
            .not_valid_after(expires_at)
            .sign(key, hashes.SHA256())
        )
        cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode()
        key_pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode()

        cluster = K8sService.create_cluster(
            db=db,
            name="mtls-cluster",
            api_server="https://mtls.k8s.local",
            token=None,
            auth_type="client_certificate",
            client_cert=cert_pem,
            client_key=key_pem,
            verify_tls=False,
        )
        status = K8sService.credential_status(cluster)

        assert cluster.token is None
        assert cluster.client_cert != cert_pem
        assert cluster.client_key != key_pem
        assert status["auth_type"] == "client_certificate"
        assert status["rotation_status"] == "expiring"
        assert status["fingerprint"] and len(status["fingerprint"]) == 64
        context = K8sService._k8s_verify(cluster)
        assert isinstance(context, __import__("ssl").SSLContext)

    def test_create_duplicate_cluster(self, db):
        """Test creating duplicate cluster raises exception."""
        K8sService.create_cluster(
            db=db,
            name="test-cluster",
            api_server="https://test.k8s.local",
            token="test-token",
        )
        with pytest.raises(AppException):
            K8sService.create_cluster(
                db=db,
                name="test-cluster",
                api_server="https://other.k8s.local",
                token="other-token",
            )

    def test_cluster_api_server_requires_https_without_embedded_credentials(self, db):
        for api_server in (
            "http://k8s.example.test:6443",
            "https://user:password@k8s.example.test:6443",
            "https://k8s.example.test:6443?token=secret",
        ):
            with pytest.raises(AppException) as error:
                K8sService.create_cluster(
                    db=db,
                    name=f"invalid-{len(api_server)}-{api_server.index(':')}",
                    api_server=api_server,
                    token="test-token",
                )
            assert error.value.status_code == 422

    def test_cluster_api_server_requires_allowlist_in_protected_environment(self, monkeypatch):
        from app.core.config import settings

        monkeypatch.setattr(settings, "app_env", "staging")
        monkeypatch.setattr(settings, "kubernetes_api_allowed_targets", "k8s.ops.example,10.20.0.0/16")
        assert K8sService._validate_api_server("https://k8s.ops.example:6443") == "https://k8s.ops.example:6443"
        assert K8sService._validate_api_server("https://10.20.1.4:6443") == "https://10.20.1.4:6443"
        with pytest.raises(AppException, match="白名单"):
            K8sService._validate_api_server("https://10.21.1.4:6443")

    def test_get_cluster(self, db):
        """Test getting cluster by ID."""
        cluster = K8sService.create_cluster(
            db=db,
            name="test-cluster",
            api_server="https://test.k8s.local",
            token="test-token",
        )
        retrieved = K8sService.get_cluster(db, cluster.id)
        assert retrieved is not None
        assert retrieved.id == cluster.id
        assert retrieved.name == "test-cluster"

    def test_get_nonexistent_cluster(self, db):
        """Test getting non-existent cluster returns None."""
        cluster = K8sService.get_cluster(db, 999)
        assert cluster is None

    def test_list_clusters(self, db):
        """Test listing clusters with pagination."""
        K8sService.create_cluster(
            db=db,
            name="cluster-1",
            api_server="https://test1.k8s.local",
            token="token-1",
        )
        K8sService.create_cluster(
            db=db,
            name="cluster-2",
            api_server="https://test2.k8s.local",
            token="token-2",
        )

        clusters, total = K8sService.list_clusters(db, skip=0, limit=10)
        assert len(clusters) == 2
        assert total == 2

    def test_update_cluster(self, db):
        """Test updating cluster."""
        cluster = K8sService.create_cluster(
            db=db,
            name="test-cluster",
            api_server="https://test.k8s.local",
            token="test-token",
        )
        updated = K8sService.update_cluster(
            db=db,
            cluster_id=cluster.id,
            status="healthy",
        )
        assert updated.status == "healthy"

    def test_delete_cluster(self, db):
        """Test deleting cluster."""
        cluster = K8sService.create_cluster(
            db=db,
            name="test-cluster",
            api_server="https://test.k8s.local",
            token="test-token",
        )
        K8sService.delete_cluster(db, cluster.id)
        retrieved = K8sService.get_cluster(db, cluster.id)
        assert retrieved is None

    def test_create_deployment(self, db):
        """Test creating deployment."""
        cluster = K8sService.create_cluster(
            db=db,
            name="test-cluster",
            api_server="https://test.k8s.local",
            token="test-token",
        )
        deployment = K8sService.create_deployment(
            db=db,
            cluster_id=cluster.id,
            namespace="default",
            name="test-deployment",
            image="nginx:latest",
            replicas=3,
        )
        assert deployment.cluster_id == cluster.id
        assert deployment.namespace == "default"
        assert deployment.name == "test-deployment"
        assert deployment.replicas == 3

    def test_list_deployments(self, db):
        """Test listing deployments."""
        cluster = K8sService.create_cluster(
            db=db,
            name="test-cluster",
            api_server="https://test.k8s.local",
            token="test-token",
        )
        K8sService.create_deployment(
            db=db,
            cluster_id=cluster.id,
            namespace="default",
            name="deployment-1",
        )
        K8sService.create_deployment(
            db=db,
            cluster_id=cluster.id,
            namespace="default",
            name="deployment-2",
        )

        deployments, total = K8sService.list_deployments(db, cluster.id)
        assert len(deployments) == 2
        assert total == 2

    def test_create_helm_release(self, db):
        """Test creating Helm release."""
        cluster = K8sService.create_cluster(
            db=db,
            name="test-cluster",
            api_server="https://test.k8s.local",
            token="test-token",
        )
        release = K8sService.create_helm_release(
            db=db,
            cluster_id=cluster.id,
            namespace="default",
            release_name="nginx",
            chart_name="nginx/nginx",
            chart_version="1.0.0",
        )
        assert release.cluster_id == cluster.id
        assert release.release_name == "nginx"
        assert release.chart_name == "nginx/nginx"

    def test_create_argocd_app(self, db):
        """Test creating ArgoCD application."""
        app = K8sService.create_argocd_app(
            db=db,
            name="test-app",
            repo_url="https://github.com/test/repo",
            target_revision="main",
        )
        assert app.name == "test-app"
        assert app.repo_url == "https://github.com/test/repo"

    def test_list_argocd_apps(self, db):
        """Test listing ArgoCD applications."""
        K8sService.create_argocd_app(db=db, name="app-1")
        K8sService.create_argocd_app(db=db, name="app-2")

        apps, total = K8sService.list_argocd_apps(db)
        assert len(apps) == 2
        assert total == 2
