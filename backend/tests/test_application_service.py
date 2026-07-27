"""Unit tests for Application service."""
import asyncio

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.application_monitoring import ApplicationMonitoringIntegration
from app.models.application_resource import ApplicationResource, ApplicationRuntimeBinding
from app.models.finops import ApplicationResourceBinding
from app.models.k8s import K8sCluster, K8sDeployment, K8sIngressResource, K8sServiceResource
from app.models.user import User
from app.services.application_service import ApplicationService
from app.core.exceptions import AppException
from app.database.base import Base
from app.schemas.application import (
    ApplicationReleaseCreate,
    ApplicationReleaseRollbackCreate,
    ApplicationReleaseUpdate,
    ApplicationMonitoringIntegrationCreate,
    ApplicationMonitoringIntegrationUpdate,
    ResourceBindingCreate,
)


@pytest.fixture
def db():
    """Create a test database."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


@pytest.fixture
def user(db):
    """Create a test user."""
    user = User(username="testuser", password_hash="hashed", is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def cloud_resource(db):
    account = CloudAccount(
        name="aliyun-prod",
        cloud_type="aliyun",
        access_key="ak",
        secret_key="sk",
        status="active",
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    resource = CloudResource(
        account_id=account.id,
        cloud_type="aliyun",
        resource_type="ECS",
        instance_id="i-test-001",
        instance_name="app-server-01",
        region="cn-hangzhou",
        status="Running",
        private_ip="10.0.0.10",
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


@pytest.fixture
def k8s_deployment(db):
    cluster = K8sCluster(
        name="prod-cluster",
        cluster_type="self",
        api_server="https://k8s.example.com",
        token="token",
        status="active",
    )
    db.add(cluster)
    db.commit()
    db.refresh(cluster)
    deployment = K8sDeployment(
        cluster_id=cluster.id,
        namespace="default",
        name="app-api",
        replicas=2,
        ready_replicas=2,
        status="Running",
    )
    db.add(deployment)
    db.commit()
    db.refresh(deployment)
    return deployment


@pytest.fixture
def k8s_service_and_ingress(db):
    cluster = K8sCluster(
        name="edge-cluster",
        cluster_type="self",
        api_server="https://edge-k8s.example.com",
        token="token",
        status="active",
    )
    db.add(cluster)
    db.commit()
    db.refresh(cluster)
    service = K8sServiceResource(
        cluster_id=cluster.id,
        namespace="default",
        name="app-api-svc",
        service_type="ClusterIP",
        cluster_ip="10.0.0.1",
        status="Active",
    )
    ingress = K8sIngressResource(
        cluster_id=cluster.id,
        namespace="default",
        name="app-api-ing",
        hosts=["app.example.com"],
        status="Active",
    )
    db.add_all([service, ingress])
    db.commit()
    db.refresh(service)
    db.refresh(ingress)
    return service, ingress


class TestApplicationService:
    """Test cases for Application service."""

    def test_create_application(self, db, user):
        """Test creating an application."""
        app = ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST",
            owner_id=user.id,
            department="Engineering",
            git_repo="https://github.com/test/repo",
        )
        assert app.id is not None
        assert app.name == "test-app"
        assert app.code == "TEST"
        assert app.status == "active"

    def test_create_duplicate_app_name(self, db, user):
        """Test creating duplicate app raises exception."""
        ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST1",
            owner_id=user.id,
        )
        with pytest.raises(AppException):
            ApplicationService.create_application(
                db=db,
                name="test-app",
                code="TEST2",
                owner_id=user.id,
            )

    def test_create_duplicate_app_code(self, db, user):
        """Test creating duplicate app code raises exception."""
        ApplicationService.create_application(
            db=db,
            name="app1",
            code="TEST",
            owner_id=user.id,
        )
        with pytest.raises(AppException):
            ApplicationService.create_application(
                db=db,
                name="app2",
                code="TEST",
                owner_id=user.id,
            )

    def test_get_application(self, db, user):
        """Test getting application by ID."""
        app = ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST",
            owner_id=user.id,
        )
        retrieved = ApplicationService.get_application(db, app.id)
        assert retrieved is not None
        assert retrieved.id == app.id
        assert retrieved.name == "test-app"

    def test_list_applications(self, db, user):
        """Test listing applications with pagination."""
        ApplicationService.create_application(
            db=db,
            name="app1",
            code="TEST1",
            owner_id=user.id,
        )
        ApplicationService.create_application(
            db=db,
            name="app2",
            code="TEST2",
            owner_id=user.id,
        )

        page = ApplicationService.list_applications(db)
        assert len(page.items) == 2
        assert page.total == 2

    def test_update_application(self, db, user):
        """Test updating application."""
        app = ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST",
            owner_id=user.id,
        )
        updated = ApplicationService.update_application(
            db=db,
            app_id=app.id,
            description="Updated description",
        )
        assert updated.description == "Updated description"

    def test_delete_application(self, db, user):
        """Test deleting application."""
        app = ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST",
            owner_id=user.id,
        )
        ApplicationService.delete_application(db, app.id)
        retrieved = ApplicationService.get_application(db, app.id)
        assert retrieved is None

    def test_create_environment(self, db, user):
        """Test creating environment."""
        app = ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST",
            owner_id=user.id,
        )
        env = ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="dev",
            env_type="dev",
        )
        assert env.application_id == app.id
        assert env.name == "dev"
        assert env.env_type == "dev"

    def test_list_environments(self, db, user):
        """Test listing environments for application."""
        app = ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST",
            owner_id=user.id,
        )
        ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="dev",
        )
        ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="prod",
        )

        envs = ApplicationService.list_environments(db, app.id)
        assert len(envs.items) == 2

    def test_update_environment(self, db, user):
        """Test updating environment."""
        app = ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST",
            owner_id=user.id,
        )
        env = ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="dev",
        )
        updated = ApplicationService.update_environment(
            db=db,
            env_id=env.id,
            env_type="test",
        )
        assert updated.env_type == "test"

    def test_delete_environment(self, db, user):
        """Test deleting environment."""
        app = ApplicationService.create_application(
            db=db,
            name="test-app",
            code="TEST",
            owner_id=user.id,
        )
        env = ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="dev",
        )
        ApplicationService.delete_environment(db, env.id)
        retrieved = ApplicationService.get_environment(db, env.id)
        assert retrieved is None

    def test_bind_cloud_resource_and_build_topology(self, db, user, cloud_resource):
        app = ApplicationService.create_application(
            db=db,
            name="topology-app",
            code="TOPO",
            owner_id=user.id,
            operator_id=user.id,
        )
        env = ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="prod",
            env_type="prod",
            operator_id=user.id,
        )
        binding = ApplicationService.bind_resource(
            db,
            app_id=app.id,
            env_id=env.id,
            payload=ResourceBindingCreate(
                target_type="cloud_resource",
                resource_id=cloud_resource.id,
                relation_type="compute",
            ),
            operator_id=user.id,
        )
        assert binding.id is not None
        assert isinstance(binding, ApplicationResourceBinding)
        assert db.query(ApplicationResource).count() == 0

        resources = ApplicationService.list_resource_bindings(db, env_id=env.id)
        assert len(resources) == 1
        assert resources[0].name == "app-server-01"
        assert resources[0].binding_source == "cloud"

        topology = ApplicationService.build_topology(db, app.id)
        assert topology.stats["environments"] == 1
        assert topology.stats["cloud_resources"] == 1
        assert any(node.node_type == "cloud_resource" for node in topology.nodes)

        ApplicationService.unbind_resource(
            db,
            app_id=app.id,
            env_id=env.id,
            binding_id=binding.id,
            binding_source="cloud",
            operator_id=user.id,
        )
        db.refresh(binding)
        assert binding.valid_to is not None
        assert ApplicationService.list_resource_bindings(db, env_id=env.id) == []

    def test_bind_k8s_deployment(self, db, user, k8s_deployment):
        app = ApplicationService.create_application(
            db=db,
            name="k8s-app",
            code="K8SAPP",
            owner_id=user.id,
            operator_id=user.id,
        )
        env = ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="prod",
            env_type="prod",
            operator_id=user.id,
        )
        binding = ApplicationService.bind_resource(
            db,
            app_id=app.id,
            env_id=env.id,
            payload=ResourceBindingCreate(
                target_type="k8s_deployment",
                k8s_deployment_id=k8s_deployment.id,
                relation_type="workload",
            ),
            operator_id=user.id,
        )
        assert binding.k8s_cluster_id == k8s_deployment.cluster_id
        assert binding.namespace == "default"
        assert isinstance(binding, ApplicationRuntimeBinding)
        assert ApplicationService.list_resource_bindings(db, env_id=env.id)[0].binding_source == "runtime"

    def test_bind_k8s_service_and_ingress(self, db, user, k8s_service_and_ingress):
        service, ingress = k8s_service_and_ingress
        app = ApplicationService.create_application(
            db=db,
            name="edge-app",
            code="EDGEAPP",
            owner_id=user.id,
            operator_id=user.id,
        )
        env = ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="prod",
            env_type="prod",
            operator_id=user.id,
        )
        service_binding = ApplicationService.bind_resource(
            db,
            app_id=app.id,
            env_id=env.id,
            payload=ResourceBindingCreate(
                target_type="k8s_service",
                k8s_service_id=service.id,
                relation_type="service",
            ),
            operator_id=user.id,
        )
        ingress_binding = ApplicationService.bind_resource(
            db,
            app_id=app.id,
            env_id=env.id,
            payload=ResourceBindingCreate(
                target_type="k8s_ingress",
                k8s_ingress_id=ingress.id,
                relation_type="ingress",
            ),
            operator_id=user.id,
        )
        assert service_binding.k8s_service_id == service.id
        assert ingress_binding.k8s_ingress_id == ingress.id
        candidates = ApplicationService.list_resource_candidates(
            db,
            target_type="k8s_service",
            page=1,
            page_size=10,
        )
        assert candidates.total == 1

    def test_audit_logs_are_written(self, db, user):
        app = ApplicationService.create_application(
            db=db,
            name="audit-app",
            code="AUDIT",
            owner_id=user.id,
            operator_id=user.id,
        )
        logs = ApplicationService.list_audit_logs(db, application_id=app.id)
        assert logs.total == 1
        assert logs.items[0]["action"] == "application.create"

    def test_application_release_lifecycle(self, db, user):
        app = ApplicationService.create_application(
            db=db,
            name="release-app",
            code="RELAPP",
            owner_id=user.id,
            operator_id=user.id,
        )
        env = ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="prod",
            env_type="prod",
            operator_id=user.id,
        )

        release = ApplicationService.create_release_record(
            db,
            app_id=app.id,
            payload=ApplicationReleaseCreate(
                environment_id=env.id,
                version="v1.0.0",
                branch="main",
                build_number="100",
                release_notes="initial release",
            ),
            operator_id=user.id,
        )
        assert release.version == "v1.0.0"
        assert release.rollback_status == "none"

        updated = ApplicationService.update_release_record(
            db,
            app_id=app.id,
            release_id=release.id,
            payload=ApplicationReleaseUpdate(status="success"),
            operator_id=user.id,
        )
        assert updated.status == "success"

        rollback = ApplicationService.request_release_rollback(
            db,
            app_id=app.id,
            release_id=release.id,
            payload=ApplicationReleaseRollbackCreate(
                to_version="v0.9.0",
                reason="regression",
            ),
            operator_id=user.id,
        )
        assert rollback.release_type == "rollback"
        assert rollback.version == "v0.9.0"

        source = ApplicationService.get_application_release_item(
            db,
            app_id=app.id,
            release_id=release.id,
        )
        assert source.rollback_status == "requested"

        releases = ApplicationService.list_application_releases(db, app_id=app.id)
        assert releases.total == 2

        logs = ApplicationService.list_audit_logs(db, application_id=app.id)
        actions = {item["action"] for item in logs.items}
        assert "release.create" in actions
        assert "release.update" in actions
        assert "release.rollback.request" in actions

    def test_monitoring_integration_lifecycle(self, db, user):
        app = ApplicationService.create_application(
            db=db,
            name="monitoring-app",
            code="MONAPP",
            owner_id=user.id,
            operator_id=user.id,
        )
        integration = ApplicationService.create_monitoring_integration(
            db,
            app_id=app.id,
            payload=ApplicationMonitoringIntegrationCreate(
                provider_type="prometheus",
                name="prod-prometheus",
                base_url="https://prometheus.example.com",
                status="unknown",
                config={"job": "app"},
            ),
            operator_id=user.id,
        )
        assert integration.provider_type == "prometheus"
        assert integration.base_url == "https://prometheus.example.com/"

        updated = ApplicationService.update_monitoring_integration(
            db,
            app_id=app.id,
            integration_id=integration.id,
            payload=ApplicationMonitoringIntegrationUpdate(status="inactive"),
            operator_id=user.id,
        )
        assert updated.status == "inactive"

        monitoring = ApplicationService.get_monitoring_summary(db, app_id=app.id)
        assert len(monitoring.integrations) == 1

        ApplicationService.delete_monitoring_integration(
            db,
            app_id=app.id,
            integration_id=integration.id,
            operator_id=user.id,
        )
        assert ApplicationService.list_monitoring_integrations(db, app_id=app.id) == []

        logs = ApplicationService.list_audit_logs(db, application_id=app.id)
        actions = {item["action"] for item in logs.items}
        assert "monitoring.integration.create" in actions
        assert "monitoring.integration.update" in actions
        assert "monitoring.integration.delete" in actions

    def test_monitoring_metrics_unconfigured(self, db, user):
        app = ApplicationService.create_application(
            db=db,
            name="metrics-app",
            code="METRICS",
            owner_id=user.id,
            operator_id=user.id,
        )
        metrics = asyncio.run(ApplicationService.get_monitoring_metrics(db, app_id=app.id))
        assert metrics.status == "unconfigured"
        assert metrics.metrics == []

    def test_prometheus_query_template_rendering(self, db, user):
        app = ApplicationService.create_application(
            db=db,
            name="metrics-template-app",
            code="METTPL",
            owner_id=user.id,
            operator_id=user.id,
        )
        ApplicationService.create_environment(
            db=db,
            application_id=app.id,
            name="prod",
            env_type="prod",
            operator_id=user.id,
        )
        integration = ApplicationService.create_monitoring_integration(
            db,
            app_id=app.id,
            payload=ApplicationMonitoringIntegrationCreate(
                provider_type="prometheus",
                name="prometheus",
                base_url="https://prometheus.example.com",
                config={
                    "label_selector": 'namespace=~"{namespace_regex}",app="{application_code}"',
                    "queries": {
                        "cpu": 'sum(rate(container_cpu_usage_seconds_total{{{label_selector}}}[5m]))',
                    },
                    "units": {"cpu": "cores"},
                },
            ),
            operator_id=user.id,
        )
        orm_integration = db.get(ApplicationMonitoringIntegration, integration.id)
        scope, queries = ApplicationService._build_prometheus_queries(
            app=ApplicationService.get_application(db, app.id),
            resources=[],
            integration=orm_integration,
        )
        assert scope == "custom"
        assert queries[0]["unit"] == "cores"
        assert 'app="METTPL"' in queries[0]["query"]
        assert 'namespace=~".*"' in queries[0]["query"]
