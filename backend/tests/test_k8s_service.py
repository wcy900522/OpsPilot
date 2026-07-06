"""Unit tests for K8s service."""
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
