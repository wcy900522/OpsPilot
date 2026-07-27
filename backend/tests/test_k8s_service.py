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
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.k8s import K8sCluster, K8sDeployment, HelmRelease, ArgoCDApplication
from app.services.k8s_service import K8sService
from app.core.exceptions import AppException
from app.database.base import Base


@pytest.fixture
def db():
    """Create a test database."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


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
