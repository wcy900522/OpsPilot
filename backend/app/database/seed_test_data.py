"""Seed deterministic data for frontend/API smoke testing."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.core.crypto import encrypt
from app.database.session import SessionLocal
from app.models.application import Application
from app.models.ci_platform import CIPlatform, Pipeline
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.environment import Environment
from app.models.helm_management import HelmRelease
from app.models.k8s import ArgoCDApplication, K8sCluster, K8sDeployment
from app.models.release_history import ReleaseHistory
from app.models.release_process import ReleaseProcess
from app.models.user import User


def get_or_create(db, model, defaults=None, **filters):
    obj = db.scalar(select(model).filter_by(**filters))
    if obj:
        return obj
    obj = model(**filters, **(defaults or {}))
    db.add(obj)
    db.flush()
    return obj


def main() -> None:
    db = SessionLocal()
    try:
        admin = db.scalar(select(User).where(User.username == "admin"))
        if not admin:
            raise RuntimeError("admin user not found; run database init first")

        account = get_or_create(
            db,
            CloudAccount,
            name="测试账号-阿里云",
            defaults={
                "cloud_type": "aliyun",
                "access_key": encrypt("test-access-key"),
                "secret_key": encrypt("test-secret-key"),
                "status": "active",
                "remark": "自动化测试数据",
            },
        )

        resource = get_or_create(
            db,
            CloudResource,
            account_id=account.id,
            resource_type="ECS",
            instance_id="i-test-cmdb-001",
            defaults={
                "cloud_type": "aliyun",
                "instance_name": "test-ecs-cmdb-001",
                "region": "cn-hangzhou",
                "zone": "cn-hangzhou-h",
                "status": "Running",
                "public_ip": "203.0.113.10",
                "private_ip": "10.0.1.10",
                "tags": {"env": "test", "owner": "ops"},
                "raw_data": {"source": "seed_test_data"},
                "created_time": datetime.now(timezone.utc),
            },
        )
        resource.cloud_type = "aliyun"

        app = get_or_create(
            db,
            Application,
            name="测试应用-CMDB",
            defaults={
                "code": "test-cmdb",
                "owner_id": admin.id,
                "department": "运维平台",
                "git_repo": "https://git.example.com/platform/test-cmdb.git",
                "description": "自动化测试应用",
                "status": "active",
            },
        )

        env = get_or_create(
            db,
            Environment,
            application_id=app.id,
            name="TEST",
            defaults={"env_type": "test", "description": "测试环境"},
        )

        platform = get_or_create(
            db,
            CIPlatform,
            name="测试Jenkins",
            defaults={
                "platform_type": "jenkins",
                "base_url": "https://jenkins.example.com",
                "api_token": "test-token",
                "status": "active",
                "remark": "自动化测试平台",
            },
        )

        pipeline = get_or_create(
            db,
            Pipeline,
            ci_platform_id=platform.id,
            pipeline_key="test-cmdb-main",
            defaults={
                "application_id": app.id,
                "environment_id": env.id,
                "name": "测试应用主干流水线",
                "default_branch": "main",
                "status": "active",
                "last_build_number": "1",
                "last_build_status": "success",
            },
        )

        release = get_or_create(
            db,
            ReleaseProcess,
            application_id=app.id,
            environment_id=env.id,
            version="v1.0.0-test",
            defaults={
                "pipeline_id": pipeline.id,
                "release_type": "normal",
                "status": "pending",
                "approval_status": "pending",
                "created_by": admin.id,
                "release_notes": "测试发布单",
                "branch": "main",
            },
        )
        if not db.scalar(
            select(ReleaseHistory).where(
                ReleaseHistory.release_process_id == release.id,
                ReleaseHistory.action == "create",
            )
        ):
            db.add(
                ReleaseHistory(
                    release_process_id=release.id,
                    action="create",
                    actor_id=admin.id,
                    status="pending",
                    message="测试发布单已创建",
                )
            )

        if not db.scalar(
            select(ReleaseHistory).where(
                ReleaseHistory.release_process_id == release.id,
                ReleaseHistory.action == "rollback",
            )
        ):
            db.add(
                ReleaseHistory(
                    release_process_id=release.id,
                    action="rollback",
                    actor_id=admin.id,
                    status="success",
                    message="测试回滚记录",
                    details={"from_version": "v1.0.1-test", "to_version": "v1.0.0-test"},
                )
            )

        cluster = get_or_create(
            db,
            K8sCluster,
            name="测试集群-dev",
            defaults={
                "cluster_type": "self",
                "api_server": "https://kubernetes.example.com",
                "token": "test-token",
                "status": "active",
                "environment_id": env.id,
                "cloud_account_id": account.id,
            },
        )

        get_or_create(
            db,
            K8sDeployment,
            cluster_id=cluster.id,
            namespace="default",
            name="test-cmdb-api",
            defaults={
                "replicas": 2,
                "ready_replicas": 2,
                "image": "registry.example.com/test-cmdb-api:v1.0.0",
                "status": "Running",
                "raw_data": {"source": "seed_test_data"},
            },
        )

        get_or_create(
            db,
            HelmRelease,
            cluster_id=cluster.id,
            release_name="test-cmdb",
            namespace="default",
            defaults={
                "chart_name": "test-cmdb",
                "chart_version": "1.0.0",
                "status": "deployed",
                "values": {"replicaCount": 2},
                "raw_data": {"source": "seed_test_data"},
            },
        )

        get_or_create(
            db,
            ArgoCDApplication,
            name="test-cmdb",
            defaults={
                "cluster_id": cluster.id,
                "repo_url": "https://git.example.com/platform/test-cmdb.git",
                "target_revision": "main",
                "sync_policy": {"automated": True},
                "health_status": "Healthy",
                "sync_status": "Synced",
                "raw_data": {"source": "seed_test_data"},
            },
        )

        db.commit()
        print("seed_test_data: ok")
    finally:
        db.close()


if __name__ == "__main__":
    main()
