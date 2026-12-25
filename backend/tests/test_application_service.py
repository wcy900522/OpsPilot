"""Unit tests for Application service."""
import asyncio
import inspect
from types import SimpleNamespace

import pytest
from starlette.requests import Request

from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.application_monitoring import ApplicationMonitoringIntegration
from app.models.application_resource import ApplicationResource, ApplicationRuntimeBinding
from app.models.ci_platform import CIPlatform, Pipeline
from app.models.finops import ApplicationResourceBinding
from app.models.k8s import K8sCluster, K8sDeployment, K8sIngressResource, K8sServiceResource
from app.models.kubernetes_access import KubernetesAccessGrant
from app.models.operations import OpsResourceGrant
from app.models.user import User
from app.services.application_service import ApplicationService
from app.core.exceptions import AppException
from app.schemas.application import (
    ApplicationCreate,
    ApplicationPipelineAttach,
    ApplicationUpdate,
    EnvironmentCreate,
    EnvironmentUpdate,
    ApplicationReleaseCreate,
    ApplicationReleaseRollbackCreate,
    ApplicationReleaseUpdate,
    ApplicationMonitoringIntegrationCreate,
    ApplicationMonitoringIntegrationUpdate,
    ResourceBindingCreate,
)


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


def test_reverse_asset_application_scope(db, user, cloud_resource):
    from app.api.resources import resource_applications
    from app.models.application import Application

    user.role = 'viewer'
    other = User(username='other-owner', password_hash='unused', is_active=True)
    db.add(other)
    db.flush()
    for name, owner, confidence, end in [
        ('alpha', user, 'confirmed', None), ('beta', user, 'confirmed', None),
        ('candidate', user, 'pending', None), ('closed', user, 'confirmed', '2025-01-01'),
        ('private', other, 'confirmed', None),
    ]:
        app = Application(name=name, code=name, owner_id=owner.id)
        db.add(app)
        db.flush()
        for _ in range(2 if name == 'alpha' else 1):
            db.add(ApplicationResourceBinding(application_id=app.id, cloud_resource_id=cloud_resource.id,
                                              confidence=confidence, valid_to=end))
    db.flush()

    def read(page):
        return resource_applications(cloud_resource.id, page, 1, db, user).data

    with pytest.raises(AppException) as denied:
        read(1)
    assert denied.value.status_code == 403
    db.add(OpsResourceGrant(subject_type='user', subject_id=user.id, resource_id=cloud_resource.id,
                            permission='view', status='active'))
    db.flush()
    assert read(1).total == 2
    assert [read(page).items[0].name for page in (1, 2)] == ['alpha', 'beta']
    assert read(3).items == []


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

    def test_application_and_environment_lists_apply_application_scope(self, db, user):
        """Scope filtering must happen before totals and pagination are computed."""
        allowed = ApplicationService.create_application(
            db=db, name="allowed-app", code="ALLOWED", owner_id=user.id,
        )
        denied = ApplicationService.create_application(
            db=db, name="denied-app", code="DENIED", owner_id=user.id,
        )
        allowed_env = ApplicationService.create_environment(
            db=db, application_id=allowed.id, name="allowed-env",
        )
        ApplicationService.create_environment(
            db=db, application_id=denied.id, name="denied-env",
        )

        applications = ApplicationService.list_applications(db, application_ids={allowed.id})
        environments = ApplicationService.list_environments(db, application_ids={allowed.id})

        assert applications.total == 1
        assert [item.id for item in applications.items] == [allowed.id]
        assert environments.total == 1
        assert [item.id for item in environments.items] == [allowed_env.id]

    def test_resource_candidates_apply_cloud_and_kubernetes_scopes(self, db, user, cloud_resource, k8s_deployment):
        denied_cloud = CloudResource(
            account_id=cloud_resource.account_id,
            cloud_type="aliyun",
            resource_type="ECS",
            instance_id="i-candidate-denied",
            instance_name="candidate-denied",
            region="cn-hangzhou",
            status="Running",
        )
        denied_deployment = K8sDeployment(
            cluster_id=k8s_deployment.cluster_id,
            namespace="not-authorized",
            name="candidate-denied",
            status="Running",
        )
        db.add_all([
            denied_cloud,
            denied_deployment,
            KubernetesAccessGrant(
                cluster_id=k8s_deployment.cluster_id,
                namespace=k8s_deployment.namespace,
                user_id=user.id,
                created_by=user.id,
            ),
        ])
        db.commit()

        cloud_page = ApplicationService.list_resource_candidates(
            db,
            target_type="cloud_resource",
            cloud_resource_ids={cloud_resource.id},
        )
        deployment_page = ApplicationService.list_resource_candidates(
            db,
            target_type="k8s_deployment",
            kubernetes_user=user,
        )

        assert cloud_page.total == 1
        assert [item.numeric_id for item in cloud_page.items] == [cloud_resource.id]
        assert deployment_page.total == 1
        assert [item.numeric_id for item in deployment_page.items] == [k8s_deployment.id]

    def test_bound_resource_reads_and_unbind_require_target_scope(self, db, user, cloud_resource):
        app = ApplicationService.create_application(
            db=db, name="bound-scope-app", code="BOUNDSCOPE", owner_id=user.id,
        )
        env = ApplicationService.create_environment(
            db=db, application_id=app.id, name="bound-scope-env",
        )
        binding = ApplicationService.bind_resource(
            db,
            app_id=app.id,
            env_id=env.id,
            payload=ResourceBindingCreate(target_type="cloud_resource", resource_id=cloud_resource.id),
            operator_id=user.id,
        )

        from app.api import applications as application_api

        resolved = ApplicationService.get_resource_binding(
            db, app_id=app.id, env_id=env.id, binding_id=binding.id, binding_source="cloud",
        )
        with pytest.raises(AppException):
            application_api._ensure_existing_binding_target_scope(db, user, resolved)
        assert ApplicationService.list_resource_bindings(
            db, env_id=env.id, cloud_resource_ids=set(),
        ) == []
        assert ApplicationService.get_monitoring_summary(
            db, app_id=app.id, cloud_resource_ids=set(),
        ).resource_total == 0

        db.add(OpsResourceGrant(
            subject_type="user", subject_id=user.id, resource_id=cloud_resource.id,
            permission="view", status="active",
        ))
        db.commit()
        application_api._ensure_existing_binding_target_scope(db, user, resolved)
        items = ApplicationService.list_resource_bindings(
            db, env_id=env.id, cloud_resource_ids={cloud_resource.id},
        )
        assert [item.id for item in items] == [binding.id]
        ApplicationService.unbind_resource(
            db, app_id=app.id, env_id=env.id, binding_id=binding.id, binding_source="cloud",
            operator_id=user.id,
        )
        serialized_audit = str(ApplicationService.list_audit_logs(db, application_id=app.id).items)
        assert cloud_resource.private_ip not in serialized_audit
        assert cloud_resource.instance_name not in serialized_audit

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
        assert integration.base_url_configured is True
        assert integration.config_configured is True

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


def test_monitoring_api_routes_run_mixed_db_and_network_work_in_threadpool(monkeypatch):
    """Routes that own a sync DB session must not execute on the ASGI loop."""
    from app.api import applications as application_api

    calls = []

    async def metrics(db, *, app_id, provider_id, environment_id, cloud_resource_ids, kubernetes_user):
        calls.append(("metrics", db, app_id, provider_id, environment_id, cloud_resource_ids, kubernetes_user.id))
        return {"kind": "metrics"}

    async def test_integration(db, *, app_id, integration_id):
        calls.append(("test", db, app_id, integration_id))
        return {"kind": "integration"}

    monkeypatch.setattr(ApplicationService, "get_monitoring_metrics", metrics)
    monkeypatch.setattr(ApplicationService, "test_monitoring_integration", test_integration)

    db = object()
    assert not inspect.iscoroutinefunction(application_api.get_application_monitoring_metrics)
    assert not inspect.iscoroutinefunction(application_api.test_monitoring_integration)
    assert application_api.get_application_monitoring_metrics(
        3, db, SimpleNamespace(id=1, role="admin", is_active=True), 5, 7
    ).data == {"kind": "metrics"}
    assert application_api.test_monitoring_integration(
        3, 9, db, SimpleNamespace(id=1, role="admin", is_active=True)
    ).data == {"kind": "integration"}
    assert calls == [("metrics", db, 3, 5, 7, None, 1), ("test", db, 3, 9)]


def test_monitoring_integration_test_fails_closed_without_transport_details(db, user, monkeypatch):
    app = ApplicationService.create_application(
        db=db, name="guarded-monitoring", code="GUARDEDMON", owner_id=user.id, operator_id=user.id,
    )
    integration = ApplicationService.create_monitoring_integration(
        db,
        app_id=app.id,
        payload=ApplicationMonitoringIntegrationCreate(
            provider_type="prometheus", name="guarded", base_url="https://prometheus.example.com",
        ),
        operator_id=user.id,
    )

    def reject(_url):
        raise AppException("private target transport-detail", status_code=400)

    monkeypatch.setattr("app.services.application_service.guard_external_url", reject)
    with pytest.raises(AppException) as error:
        asyncio.run(ApplicationService.test_monitoring_integration(
            db, app_id=app.id, integration_id=integration.id,
        ))

    assert str(error.value) == "监控集成连接失败"
    stored = db.get(ApplicationMonitoringIntegration, integration.id)
    assert stored.status == "error"
    assert stored.last_error == "connection_failed"


def test_monitoring_integration_probe_audits_committed_failure_without_transport_details(db, user, monkeypatch):
    from app.api import applications as application_api

    app = ApplicationService.create_application(
        db=db, name="audited-monitoring", code="AUDITEDMON", owner_id=user.id, operator_id=user.id,
    )
    integration = ApplicationService.create_monitoring_integration(
        db,
        app_id=app.id,
        payload=ApplicationMonitoringIntegrationCreate(
            provider_type="prometheus", name="audited", base_url="https://metrics.example.test/private",
            api_token="monitoring-token",
        ),
        operator_id=user.id,
    )

    def reject(_url):
        raise AppException("private transport detail", status_code=400)

    monkeypatch.setattr("app.services.application_service.guard_external_url", reject)
    request = _audit_request(f"/api/applications/{app.id}/monitoring/integrations/{integration.id}/test")
    with pytest.raises(AppException) as error:
        application_api.test_monitoring_integration(
            app_id=app.id,
            integration_id=integration.id,
            db=db,
            current_user=user,
            request=request,
        )

    assert str(error.value) == "监控集成连接失败"
    change = request.scope["state"]["audit_changes"][0]
    assert change["entity"] == "application_monitoring_integration_probe"
    assert change["after"]["connection_failed"] is True
    serialized = str(change)
    assert "metrics.example.test" not in serialized
    assert "monitoring-token" not in serialized
    assert "transport detail" not in serialized


def test_application_audit_log_excludes_monitoring_secrets_and_urls(db, user):
    app = ApplicationService.create_application(
        db=db, name="sanitized-audit", code="SANITIZED", owner_id=user.id, operator_id=user.id,
    )
    integration = ApplicationService.create_monitoring_integration(
        db,
        app_id=app.id,
        payload=ApplicationMonitoringIntegrationCreate(
            provider_type="prometheus", name="safe-audit", base_url="https://monitoring.example.com/private",
            api_token="token-secret", config={"password": "config-secret"},
        ),
        operator_id=user.id,
    )
    safe_item = integration
    assert safe_item.base_url_configured is True
    assert safe_item.api_token_configured is True
    assert safe_item.config_configured is True
    assert "monitoring.example.com" not in str(safe_item.model_dump())
    assert "token-secret" not in str(safe_item.model_dump())
    assert "config-secret" not in str(safe_item.model_dump())
    ApplicationService.update_monitoring_integration(
        db,
        app_id=app.id,
        integration_id=integration.id,
        payload=ApplicationMonitoringIntegrationUpdate(
            api_token="replacement-secret", base_url="https://other.example.com/internal",
            config={"token": "replacement-config-secret"},
        ),
        operator_id=user.id,
    )
    ApplicationService.delete_monitoring_integration(
        db, app_id=app.id, integration_id=integration.id, operator_id=user.id,
    )

    serialized = str(ApplicationService.list_audit_logs(db, application_id=app.id).items)
    for secret in ("token-secret", "replacement-secret", "config-secret", "monitoring.example.com", "other.example.com"):
        assert secret not in serialized


def _audit_request(path: str = "/api/applications") -> Request:
    return Request({"type": "http", "method": "POST", "path": path, "headers": []})


def test_application_mutations_add_allowlisted_unified_audit_changes(db, user):
    """Application configuration changes need durable operation-audit facts too."""
    from app.api import applications as application_api

    request = _audit_request()
    created = application_api.create_application(
        body=ApplicationCreate(
            name="audited-application", code="AUDITEDAPP", owner_id=user.id,
            git_repo="https://private.example.test/repo", access_url="https://app.example.test/private",
            tags={"token": "tag-secret"}, description="deployment-secret",
        ),
        db=db,
        current_user=user,
        request=request,
    ).data
    app_id = created.id
    application_api.update_application(
        app_id=app_id,
        body=ApplicationUpdate(description="replacement-secret", tags={"password": "nope"}),
        db=db,
        current_user=user,
        request=request,
    )
    environment = application_api.create_environment(
        app_id=app_id,
        body=EnvironmentCreate(name="production", env_type="prod", description="cluster-secret"),
        db=db,
        current_user=user,
        request=request,
    ).data
    application_api.update_environment(
        app_id=app_id,
        env_id=environment.id,
        body=EnvironmentUpdate(description="other-secret", status="inactive"),
        db=db,
        current_user=user,
        request=request,
    )
    integration = application_api.create_monitoring_integration(
        app_id=app_id,
        body=ApplicationMonitoringIntegrationCreate(
            provider_type="prometheus", name="metrics", base_url="https://metrics.example.test/private",
            api_token="monitor-token", config={"password": "monitor-config-secret"},
        ),
        db=db,
        current_user=user,
        request=request,
    ).data
    application_api.delete_monitoring_integration(
        app_id=app_id,
        integration_id=integration.id,
        db=db,
        current_user=user,
        request=request,
    )
    application_api.delete_environment(
        app_id=app_id,
        env_id=environment.id,
        db=db,
        current_user=user,
        request=request,
    )

    changes = request.scope["state"]["audit_changes"]
    assert [change["entity"] for change in changes] == [
        "application", "application", "application_environment", "application_environment",
        "application_monitoring_integration", "application_monitoring_integration",
        "application_environment",
    ]
    serialized = str(changes)
    for secret in (
        "private.example.test", "tag-secret", "deployment-secret", "replacement-secret",
        "cluster-secret", "other-secret", "metrics.example.test", "monitor-token", "monitor-config-secret",
    ):
        assert secret not in serialized
    integration_snapshot = changes[4]["after"]
    assert integration_snapshot["base_url_configured"] is True
    assert integration_snapshot["api_token_configured"] is True
    assert integration_snapshot["config_configured"] is True


def test_pipeline_reassignment_requires_scope_for_its_current_application(db):
    """An editor of application A must not steal a pipeline already used by B."""
    from app.api import applications as application_api

    target_owner = User(username="target-owner", password_hash="hashed", role="developer", is_active=True)
    source_owner = User(username="source-owner", password_hash="hashed", role="developer", is_active=True)
    db.add_all([target_owner, source_owner])
    db.commit()
    target_app = ApplicationService.create_application(
        db, name="target-app", code="TARGETAPP", owner_id=target_owner.id,
    )
    source_app = ApplicationService.create_application(
        db, name="source-app", code="SOURCEAPP", owner_id=source_owner.id,
    )
    platform = CIPlatform(
        name="pipeline-scope-platform", platform_type="jenkins", base_url="https://ci.example.test",
        api_token="encrypted-token", status="active",
    )
    db.add(platform)
    db.flush()
    pipeline = Pipeline(
        application_id=source_app.id, ci_platform_id=platform.id, name="source-pipeline",
        project_key="private-project", pipeline_key="deploy", default_branch="main", status="active",
    )
    db.add(pipeline)
    db.commit()

    with pytest.raises(AppException):
        application_api.attach_application_pipeline(
            app_id=target_app.id,
            pipeline_id=pipeline.id,
            body=ApplicationPipelineAttach(),
            db=db,
            current_user=target_owner,
            request=_audit_request(),
        )

    assert db.get(Pipeline, pipeline.id).application_id == source_app.id


def test_application_read_routes_require_app_read_permission():
    """A future compatibility route must not regress to login-only access."""
    from app.api import applications as application_api

    expected_paths = {
        "/applications": "app",
        "/applications/": "app",
        "/applications/environments": "app",
        "/applications/audit-logs": "app",
        "/applications/{app_id}": "app",
        "/applications/{app_id}/pipelines": "app",
        "/applications/{app_id}/releases": "app",
        "/applications/{app_id}/monitoring": "app",
        "/applications/{app_id}/monitoring/metrics": "app",
        "/applications/{app_id}/monitoring/integrations": "app",
        "/applications/{app_id}/environments": "app",
        "/applications/{app_id}/environments/{env_id}/resources": "app",
        "/applications/{app_id}/topology": "app",
    }
    for route in application_api.router.routes:
        if "GET" not in (route.methods or set()) or route.path not in expected_paths:
            continue
        guards = [
            getattr(dependency.call, "rbac", None)
            for dependency in route.dependant.dependencies
            if getattr(dependency.call, "rbac", None) is not None
        ]
        assert {guard["resource"] for guard in guards} >= {expected_paths[route.path]}
        assert any(guard["action"] == "read" for guard in guards)


def test_resource_candidate_and_binding_routes_require_target_scope(db, user, cloud_resource):
    from app.api import applications as application_api

    candidate_route = next(
        route for route in application_api.router.routes
        if route.path == "/applications/resource-candidates" and "GET" in (route.methods or set())
    )
    candidate_guards = [
        getattr(dependency.call, "rbac", None)
        for dependency in candidate_route.dependant.dependencies
        if getattr(dependency.call, "rbac", None) is not None
    ]
    assert {guard["resource"] for guard in candidate_guards} == {"app"}
    assert {guard["action"] for guard in candidate_guards} == {"update"}

    payload = ResourceBindingCreate(target_type="cloud_resource", resource_id=cloud_resource.id)
    with pytest.raises(AppException):
        application_api._ensure_binding_target_scope(db, user, payload)

    db.add(OpsResourceGrant(
        subject_type="user", subject_id=user.id, resource_id=cloud_resource.id,
        permission="view", status="active",
    ))
    db.commit()
    application_api._ensure_binding_target_scope(db, user, payload)


def test_business_system_filter_respects_scope_and_pagination(db, user):
    from app.models.application import Application
    from app.models.finops import BusinessSystem

    system = BusinessSystem(code="checkout", name="Checkout")
    db.add(system)
    db.flush()
    apps = [
        Application(name=f"API {i}", code=f"api-{i}", owner_id=user.id,
                    business_system_id=system.id if i else None)
        for i in range(4)
    ]
    db.add_all(apps)
    db.flush()
    scope = {app.id for app in apps[:3]}
    pages = [
        ApplicationService.list_applications(
            db, application_ids=scope, business_system_id=system.id,
            keyword="API", page=page, page_size=1,
        )
        for page in (1, 2)
    ]
    assert [page.total for page in pages] == [2, 2]
    assert {page.items[0].id for page in pages} == {apps[1].id, apps[2].id}
