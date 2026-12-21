"""Kubernetes cluster management API endpoints."""
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import client_ip as trusted_client_ip, get_db, get_current_user
from app.models.user import User
from app.schemas.k8s_resource import (
    ArgoCDApplicationCreate,
    ClusterHelmInstall,
    HelmReleaseCreate,
    K8sClusterCreate,
    K8sKubeconfigImport,
    K8sClusterSync,
    K8sClusterUpdate,
    K8sDeploymentCreate,
    K8sDeploymentUpdate,
    K8sIngressCreate,
    K8sNamespaceCreate,
    K8sServiceCreate,
)
from app.services.k8s_service import K8sService
from app.core.exceptions import AppException
from app.core.exceptions import PermissionDeniedError
from app.services.kubernetes_access_service import KubernetesAccessService
from app.services.rbac_service import RBACService
from app.models.k8s import (
    ArgoCDApplication,
    KubernetesCredentialAudit,
    K8sDeployment,
    K8sIngressResource,
    K8sNamespace,
    K8sServiceResource,
)
from app.models.helm_management import HelmRelease
from app.services.kubernetes_discovery_service import KubernetesDiscoveryService
from app.core.audit_change import record_audit_change


def _client_ip(request: Request) -> str | None:
    """Use the shared trusted-proxy policy for credential audit attribution."""
    return trusted_client_ip(request)


def _credential_audit(
    db: Session,
    cluster,
    user: User,
    request: Request,
    *,
    action: str,
    success: bool = True,
    details: dict | None = None,
) -> None:
    db.add(KubernetesCredentialAudit(
        cluster_id=cluster.id,
        action=action,
        auth_type=cluster.auth_type or "token",
        credential_fingerprint=cluster.credential_fingerprint,
        expires_at=cluster.credential_expires_at,
        user_id=user.id,
        username=user.username,
        client_ip=_client_ip(request),
        success=success,
        details=details or {},
    ))
    db.commit()


def _audit_cluster_snapshot(cluster) -> dict:
    """Keep cluster governance/lifecycle facts without connection material."""
    return {
        "id": cluster.id,
        "name": cluster.name,
        "cluster_type": cluster.cluster_type,
        "auth_type": cluster.auth_type or "token",
        "verify_tls": bool(cluster.verify_tls),
        "status": cluster.status,
        "environment_id": cluster.environment_id,
        "cloud_account_id": cluster.cloud_account_id,
        "credentials_configured": bool(cluster.token or (cluster.client_cert and cluster.client_key)),
        "ca_configured": bool(cluster.ca_cert),
        "namespace_filter_configured": bool(cluster.namespace_filter),
        "discovery_enabled": bool(cluster.discovery_enabled),
        "discovery_interval_minutes": cluster.discovery_interval_minutes,
        "discovery_timeout_seconds": cluster.discovery_timeout_seconds,
        "maintenance_window_configured": bool(
            cluster.discovery_maintenance_start and cluster.discovery_maintenance_end
        ),
        "has_last_sync": cluster.last_sync_at is not None,
    }


def _audit_namespace_snapshot(namespace: K8sNamespace) -> dict:
    return {
        "id": namespace.id,
        "cluster_id": namespace.cluster_id,
        "name": namespace.name,
        "status": namespace.status,
        "labels_configured": bool(namespace.labels),
        "raw_data_configured": bool(namespace.raw_data),
    }


def _audit_service_snapshot(service: K8sServiceResource) -> dict:
    return {
        "id": service.id,
        "cluster_id": service.cluster_id,
        "namespace": service.namespace,
        "name": service.name,
        "service_type": service.service_type,
        "status": service.status,
        "cluster_ip_configured": bool(service.cluster_ip),
        "external_ip_configured": bool(service.external_ip),
        "port_count": len(service.ports or []),
        "selector_configured": bool(service.selector),
        "raw_data_configured": bool(service.raw_data),
    }


def _audit_ingress_snapshot(ingress: K8sIngressResource) -> dict:
    return {
        "id": ingress.id,
        "cluster_id": ingress.cluster_id,
        "namespace": ingress.namespace,
        "name": ingress.name,
        "ingress_class": ingress.ingress_class,
        "status": ingress.status,
        "host_count": len(ingress.hosts or []),
        "path_count": len(ingress.paths or []),
        "address_configured": bool(ingress.address),
        "tls_configured": bool(ingress.tls),
        "raw_data_configured": bool(ingress.raw_data),
    }


def _audit_deployment_snapshot(deployment: K8sDeployment) -> dict:
    return {
        "id": deployment.id,
        "cluster_id": deployment.cluster_id,
        "namespace": deployment.namespace,
        "name": deployment.name,
        "replicas": deployment.replicas,
        "ready_replicas": deployment.ready_replicas,
        "status": deployment.status,
        "image_configured": bool(deployment.image),
        "raw_data_configured": bool(deployment.raw_data),
    }


def _audit_helm_release_snapshot(release: HelmRelease) -> dict:
    return {
        "id": release.id,
        "cluster_id": release.cluster_id,
        "namespace": release.namespace,
        "release_name": release.release_name,
        "status": release.status,
        "chart_configured": bool(release.chart_name),
        "chart_version_configured": bool(release.chart_version),
        "values_configured": bool(release.values),
        "raw_data_configured": bool(release.raw_data),
    }


def _audit_argocd_app_snapshot(app) -> dict:
    return {
        "id": app.id,
        "cluster_id": app.cluster_id,
        "name": app.name,
        "health_status": app.health_status,
        "sync_status": app.sync_status,
        "repo_configured": bool(app.repo_url),
        "revision_configured": bool(app.target_revision),
        "sync_policy_configured": bool(app.sync_policy),
        "raw_data_configured": bool(app.raw_data),
    }


def _legacy_k8s_guard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    """Close action/scope bypasses in the pre-V3 Kubernetes compatibility APIs."""
    action = "read" if request.method == "GET" else "manage"
    if not RBACService.check_permission(db, user.id, "k8s", action):
        raise PermissionDeniedError("权限不足")
    raw_cluster_id = request.path_params.get("cluster_id") or request.query_params.get("cluster_id")
    if raw_cluster_id is None:
        # Cluster creation/listing has no existing cluster scope. Global legacy
        # Helm/ArgoCD operations are denied to scoped non-admin users.
        if not request.url.path.rstrip("/").endswith("/k8s-clusters") and user.role != "admin":
            raise PermissionDeniedError("旧版全局Kubernetes接口仅允许管理员访问")
        return
    try:
        cluster_id = int(raw_cluster_id)
    except (TypeError, ValueError) as exc:
        raise AppException("cluster_id不合法", status_code=422) from exc
    namespace = request.path_params.get("namespace") or request.query_params.get("namespace")
    KubernetesAccessService.require_cluster(
        db,
        user,
        cluster_id,
        namespace=namespace,
        cluster_scoped=namespace is None,
    )

k8s_router = APIRouter(prefix="/k8s-clusters", tags=["K8s集群管理"], dependencies=[Depends(_legacy_k8s_guard)])
helm_router = APIRouter(prefix="/helm-releases", tags=["Helm发布管理"], dependencies=[Depends(_legacy_k8s_guard)])
argocd_router = APIRouter(prefix="/argocd-apps", tags=["ArgoCD管理"], dependencies=[Depends(_legacy_k8s_guard)])
argocd_compat_router = APIRouter(prefix="/argocd-applications", tags=["ArgoCD管理"], dependencies=[Depends(_legacy_k8s_guard)])


# Kubernetes Cluster Endpoints
@k8s_router.get("/", summary="K8s集群列表")
def list_clusters(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    environment_id: int | None = Query(None),
):
    """Get list of Kubernetes clusters."""
    clusters, total = K8sService.list_clusters(
        db,
        skip=skip,
        limit=limit,
        environment_id=environment_id,
        cluster_ids=KubernetesAccessService.accessible_cluster_ids(db, current_user),
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": c.id,
                    "name": c.name,
                    "cluster_type": c.cluster_type,
                    "api_server": c.api_server,
                    "auth_type": c.auth_type or "token",
                    "verify_tls": c.verify_tls,
                    "credential_status": K8sService.credential_status(c),
                    "status": c.status,
                    "environment_id": c.environment_id,
                    "cloud_account_id": c.cloud_account_id,
                    "last_sync_at": c.last_sync_at.isoformat() if c.last_sync_at else None,
                    "discovery_enabled": c.discovery_enabled,
                    "discovery_interval_minutes": c.discovery_interval_minutes,
                    "discovery_timeout_seconds": c.discovery_timeout_seconds,
                    "discovery_maintenance_start": c.discovery_maintenance_start,
                    "discovery_maintenance_end": c.discovery_maintenance_end,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                    "access_scope": KubernetesAccessService.scope_for_cluster(db, current_user, c.id),
                }
                for c in clusters
            ],
        },
    }


@k8s_router.post("/", summary="创建K8s集群")
def create_cluster(
    request: Request,
    body: K8sClusterCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new Kubernetes cluster."""
    try:
        cluster = K8sService.create_cluster(
            db=db,
            name=body.name,
            api_server=str(body.api_server),
            token=body.token,
            auth_type=body.auth_type,
            client_cert=body.client_cert,
            client_key=body.client_key,
            cluster_type=body.cluster_type,
            ca_cert=body.ca_cert,
            verify_tls=body.verify_tls,
            namespace_filter=body.namespace_filter,
            environment_id=body.environment_id,
            cloud_account_id=body.cloud_account_id,
            discovery_enabled=body.discovery_enabled,
            discovery_interval_minutes=body.discovery_interval_minutes,
            discovery_timeout_seconds=body.discovery_timeout_seconds,
            discovery_maintenance_start=body.discovery_maintenance_start,
            discovery_maintenance_end=body.discovery_maintenance_end,
        )
        _credential_audit(db, cluster, current_user, request, action="created")
        if current_user.role != "admin":
            KubernetesAccessService.create_grant(
                db,
                cluster_id=cluster.id,
                namespace="*",
                user_id=current_user.id,
                role_id=None,
                expires_at=None,
                note="集群创建者自动授权",
                created_by=current_user.id,
            )
        record_audit_change(
            request,
            entity="k8s_cluster",
            entity_id=cluster.id,
            before=None,
            after=_audit_cluster_snapshot(cluster),
        )
        return {
            "code": 0,
            "message": "创建成功",
            "data": {"id": cluster.id, "name": cluster.name},
        }
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.post("/import-kubeconfig", summary="安全导入Kubeconfig创建集群")
def import_kubeconfig(
    request: Request,
    body: K8sKubeconfigImport,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    parsed = K8sService.parse_kubeconfig(body.kubeconfig, context_name=body.context)
    cluster = K8sService.create_cluster(
        db=db,
        name=body.name,
        api_server=parsed["api_server"],
        token=parsed["token"],
        auth_type=parsed["auth_type"],
        client_cert=parsed["client_cert"],
        client_key=parsed["client_key"],
        cluster_type=body.cluster_type,
        ca_cert=parsed["ca_cert"],
        verify_tls=body.verify_tls and parsed["verify_tls"],
        environment_id=body.environment_id,
        cloud_account_id=body.cloud_account_id,
    )
    _credential_audit(
        db, cluster, current_user, request,
        action="kubeconfig_imported",
        details={"context": parsed["context"], "default_namespace": parsed["default_namespace"]},
    )
    if current_user.role != "admin":
        KubernetesAccessService.create_grant(
            db, cluster_id=cluster.id, namespace="*", user_id=current_user.id,
            role_id=None, expires_at=None, note="集群导入者自动授权", created_by=current_user.id,
        )
    record_audit_change(
        request,
        entity="k8s_cluster",
        entity_id=cluster.id,
        before=None,
        after=_audit_cluster_snapshot(cluster),
    )
    return {"code": 0, "message": "Kubeconfig导入成功", "data": {
        "id": cluster.id,
        "name": cluster.name,
        "auth_type": cluster.auth_type,
        "credential_status": K8sService.credential_status(cluster),
    }}


@k8s_router.get("/{cluster_id}", summary="K8s集群详情")
def get_cluster(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get Kubernetes cluster details."""
    cluster = K8sService.get_cluster(db, cluster_id)
    if not cluster:
        raise AppException("集群不存在", status_code=404)

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "id": cluster.id,
            "name": cluster.name,
            "cluster_type": cluster.cluster_type,
            "api_server": cluster.api_server,
            "auth_type": cluster.auth_type or "token",
            "verify_tls": cluster.verify_tls,
            "credential_status": K8sService.credential_status(cluster),
            "status": cluster.status,
            "environment_id": cluster.environment_id,
            "cloud_account_id": cluster.cloud_account_id,
            "namespace_filter": cluster.namespace_filter,
            "last_sync_at": cluster.last_sync_at.isoformat() if cluster.last_sync_at else None,
            "discovery_enabled": cluster.discovery_enabled,
            "discovery_interval_minutes": cluster.discovery_interval_minutes,
            "discovery_timeout_seconds": cluster.discovery_timeout_seconds,
            "discovery_maintenance_start": cluster.discovery_maintenance_start,
            "discovery_maintenance_end": cluster.discovery_maintenance_end,
            "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
            "updated_at": cluster.updated_at.isoformat() if cluster.updated_at else None,
        },
    }


@k8s_router.put("/{cluster_id}", summary="更新K8s集群")
def update_cluster(
    cluster_id: int,
    request: Request,
    body: K8sClusterUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update Kubernetes cluster."""
    try:
        existing = K8sService.get_cluster(db, cluster_id)
        if not existing:
            raise AppException("集群不存在", status_code=404)
        before = _audit_cluster_snapshot(existing)
        data = body.model_dump(exclude_unset=True)
        if "api_server" in data and data["api_server"] is not None:
            data["api_server"] = str(data["api_server"])
        credential_changed = any(data.get(key) for key in ("token", "client_cert", "client_key")) or "auth_type" in data
        cluster = K8sService.update_cluster(db, cluster_id, **data)
        if credential_changed:
            _credential_audit(db, cluster, current_user, request, action="rotated")
        record_audit_change(
            request,
            entity="k8s_cluster",
            entity_id=cluster.id,
            before=before,
            after=_audit_cluster_snapshot(cluster),
        )
        return {
            "code": 0,
            "message": "更新成功",
            "data": {"id": cluster.id, "name": cluster.name},
        }
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.delete("/{cluster_id}", summary="删除K8s集群")
def delete_cluster(
    cluster_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete Kubernetes cluster."""
    try:
        cluster = K8sService.get_cluster(db, cluster_id)
        if not cluster:
            raise AppException("集群不存在", status_code=404)
        before = _audit_cluster_snapshot(cluster)
        K8sService.delete_cluster(db, cluster_id)
        record_audit_change(
            request,
            entity="k8s_cluster",
            entity_id=cluster_id,
            before=before,
            after={"deleted": True},
        )
        return {"code": 0, "message": "删除成功"}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.post("/{cluster_id}/sync", summary="同步集群状态")
async def sync_cluster(
    cluster_id: int,
    body: K8sClusterSync | None = None,
    request: Request = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Synchronize resources from the real Kubernetes API server."""
    try:
        existing = K8sService.get_cluster(db, cluster_id)
        if not existing:
            raise AppException("集群不存在", status_code=404)
        before = _audit_cluster_snapshot(existing)
        if body and body.status != "unknown":
            cluster = K8sService.sync_cluster_status(db, cluster_id, body.status)
            record_audit_change(
                request,
                entity="k8s_cluster_sync",
                entity_id=cluster.id,
                before=before,
                after={**_audit_cluster_snapshot(cluster), "sync_mode": "status_override"},
            )
            return {
                "code": 0,
                "message": "同步成功",
                "data": {"id": cluster.id, "status": cluster.status},
            }
        cluster = existing
        run = await KubernetesDiscoveryService.run(
            db,
            cluster,
            trigger="legacy_sync",
            initiated_by=current_user.id,
            timeout_seconds=cluster.discovery_timeout_seconds,
        )
        refreshed = K8sService.get_cluster(db, cluster_id) or cluster
        record_audit_change(
            request,
            entity="k8s_cluster_sync",
            entity_id=cluster.id,
            before=before,
            after={
                **_audit_cluster_snapshot(refreshed),
                "discovery_run_id": run.id,
                "discovery_status": run.status,
            },
        )
        return {
            "code": 0,
            "message": "同步成功",
            "data": {
                "id": cluster.id,
                "status": cluster.status,
                "run_id": run.id,
                "discovery_status": run.status,
                "resource_counts": run.resource_counts or {},
                "errors": run.errors or {},
            },
        }
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.post("/{cluster_id}/test-connection", summary="测试K8s集群连接")
async def test_cluster_connection(
    cluster_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Test the real Kubernetes API server."""
    cluster = K8sService.get_cluster(db, cluster_id)
    if not cluster:
        raise AppException("集群不存在", status_code=404)
    before = _audit_cluster_snapshot(cluster)
    try:
        result = await K8sService.test_connection(cluster)
    except AppException as exc:
        _credential_audit(
            db, cluster, current_user, request,
            action="connection_test", success=False,
            details={"error_code": exc.code, "status_code": exc.status_code},
        )
        record_audit_change(
            request,
            entity="k8s_cluster_connection_test",
            entity_id=cluster.id,
            before=before,
            after=_audit_cluster_snapshot(cluster),
        )
        raise
    cluster = K8sService.sync_cluster_status(db, cluster_id, result["status"])
    _credential_audit(
        db, cluster, current_user, request,
        action="connection_test", details={"version": result.get("version")},
    )
    record_audit_change(
        request,
        entity="k8s_cluster_connection_test",
        entity_id=cluster.id,
        before=before,
        after=_audit_cluster_snapshot(cluster),
    )
    return {
        "code": 0,
        "message": "连接成功",
        "data": {
            "id": cluster.id,
            "status": cluster.status,
            "version": result.get("version"),
            "credential_status": K8sService.credential_status(cluster),
        },
    }


@k8s_router.get("/{cluster_id}/credential-status", summary="K8s集群凭据状态")
def get_cluster_credential_status(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cluster = K8sService.get_cluster(db, cluster_id)
    if not cluster:
        raise AppException("集群不存在", status_code=404)
    return {"code": 0, "message": "ok", "data": K8sService.credential_status(cluster)}


@k8s_router.get("/{cluster_id}/credential-audits", summary="K8s集群凭据轮换审计")
def list_cluster_credential_audits(
    cluster_id: int,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
    rows = db.scalars(
        select(KubernetesCredentialAudit)
        .where(KubernetesCredentialAudit.cluster_id == cluster_id)
        .order_by(KubernetesCredentialAudit.created_at.desc(), KubernetesCredentialAudit.id.desc())
        .limit(limit)
    ).all()
    return {"code": 0, "message": "ok", "data": {"items": [{
        "id": item.id,
        "action": item.action,
        "auth_type": item.auth_type,
        "credential_fingerprint": item.credential_fingerprint,
        "expires_at": item.expires_at.isoformat() if item.expires_at else None,
        "username": item.username,
        "client_ip": item.client_ip,
        "success": item.success,
        "details": item.details or {},
        "created_at": item.created_at.isoformat(),
    } for item in rows]}}


@k8s_router.get("/{cluster_id}/workloads", summary="Workload列表")
def list_workloads(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    namespace: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    """Frontend compatibility alias for deployments."""
    deployments, total = K8sService.list_deployments(
        db, cluster_id, namespace=namespace, skip=skip, limit=limit
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": d.id,
                    "name": d.name,
                    "namespace": d.namespace,
                    "type": "Deployment",
                    "replicas": d.replicas,
                    "ready_replicas": d.ready_replicas,
                    "status": d.status,
                    "image": d.image,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
                for d in deployments
            ],
        },
    }


@k8s_router.get("/{cluster_id}/namespaces", summary="命名空间列表")
def list_namespaces(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    """Return persisted namespaces for the selected cluster."""
    cluster = K8sService.get_cluster(db, cluster_id)
    if not cluster:
        raise AppException("集群不存在", status_code=404)
    namespaces, total = K8sService.list_namespaces(db, cluster_id, keyword=keyword, skip=skip, limit=limit)
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": ns.id,
                    "name": ns.name,
                    "labels": ns.labels or {},
                    "status": ns.status or "Unknown",
                    "created_at": ns.created_at.isoformat() if ns.created_at else None,
                    "updated_at": ns.updated_at.isoformat() if ns.updated_at else None,
                }
                for ns in namespaces
            ],
        },
    }


@k8s_router.post("/{cluster_id}/namespaces", summary="创建命名空间")
def create_namespace(
    cluster_id: int,
    body: K8sNamespaceCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create or update a persisted Namespace record."""
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
    existing = db.scalar(select(K8sNamespace).where(
        K8sNamespace.cluster_id == cluster_id, K8sNamespace.name == body.name,
    ))
    before = _audit_namespace_snapshot(existing) if existing else None
    labels = body.labels
    if isinstance(labels, str):
        parsed: dict[str, str] = {}
        for line in labels.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                parsed[key.strip()] = value.strip().strip('"').strip("'")
            elif "=" in line:
                key, value = line.split("=", 1)
                parsed[key.strip()] = value.strip().strip('"').strip("'")
        labels = parsed
    namespace = K8sService.create_namespace(
        db,
        cluster_id=cluster_id,
        name=body.name,
        labels=labels if isinstance(labels, dict) else {},
        status=body.status,
        raw_data=body.raw_data,
    )
    record_audit_change(
        request, entity="k8s_namespace", entity_id=namespace.id,
        before=before, after=_audit_namespace_snapshot(namespace),
    )
    return {
        "code": 0,
        "message": "创建成功",
        "data": {
            "id": namespace.id,
            "name": namespace.name,
            "labels": namespace.labels or {},
            "status": namespace.status,
        },
    }


@k8s_router.delete("/{cluster_id}/namespaces/{namespace}", summary="删除命名空间")
def delete_namespace(
    cluster_id: int,
    namespace: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a persisted Namespace record."""
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
    existing = db.scalar(select(K8sNamespace).where(
        K8sNamespace.cluster_id == cluster_id, K8sNamespace.name == namespace,
    ))
    if not existing:
        raise AppException("命名空间不存在", status_code=404)
    before = _audit_namespace_snapshot(existing)
    K8sService.delete_namespace(db, cluster_id, namespace)
    record_audit_change(
        request, entity="k8s_namespace", entity_id=existing.id,
        before=before, after={"deleted": True},
    )
    return {"code": 0, "message": "删除成功", "data": {"name": namespace}}


@k8s_router.get("/{cluster_id}/services", summary="Service列表")
def list_services(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    namespace: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
    services, total = K8sService.list_service_resources(
        db, cluster_id, namespace=namespace, skip=skip, limit=limit
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": s.id,
                    "name": s.name,
                    "namespace": s.namespace,
                    "type": s.service_type,
                    "service_type": s.service_type,
                    "cluster_ip": s.cluster_ip,
                    "external_ip": s.external_ip,
                    "ports": s.ports or [],
                    "selector": s.selector,
                    "status": s.status,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                }
                for s in services
            ],
        }
    }


@k8s_router.post("/{cluster_id}/services", summary="创建Service")
def create_service(
    cluster_id: int,
    body: K8sServiceCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    existing = db.scalar(select(K8sServiceResource).where(
        K8sServiceResource.cluster_id == cluster_id,
        K8sServiceResource.namespace == body.namespace,
        K8sServiceResource.name == body.name,
    ))
    before = _audit_service_snapshot(existing) if existing else None
    service = K8sService.create_service_resource(
        db=db,
        cluster_id=cluster_id,
        namespace=body.namespace,
        name=body.name,
        service_type=body.service_type,
        cluster_ip=body.cluster_ip,
        external_ip=body.external_ip,
        ports=body.ports,
        selector=body.selector,
        status=body.status,
        raw_data=body.raw_data,
    )
    record_audit_change(
        request, entity="k8s_service", entity_id=service.id,
        before=before, after=_audit_service_snapshot(service),
    )
    return {"code": 0, "message": "创建成功", "data": {"id": service.id, "name": service.name}}


@k8s_router.delete("/{cluster_id}/services/{service_name}", summary="删除Service")
def delete_service(
    cluster_id: int,
    service_name: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    namespace: str = Query("default"),
):
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
    services, _ = K8sService.list_service_resources(db, cluster_id, namespace=namespace, skip=0, limit=1000)
    service = next((item for item in services if item.name == service_name), None)
    if not service:
        raise AppException("Service不存在", status_code=404)
    before = _audit_service_snapshot(service)
    K8sService.delete_service_resource(db, service.id)
    record_audit_change(
        request, entity="k8s_service", entity_id=service.id,
        before=before, after={"deleted": True},
    )
    return {"code": 0, "message": "删除成功", "data": {"name": service_name}}


@k8s_router.get("/{cluster_id}/ingresses", summary="Ingress列表")
def list_ingresses(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    namespace: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
    ingresses, total = K8sService.list_ingress_resources(
        db, cluster_id, namespace=namespace, skip=skip, limit=limit
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": i.id,
                    "name": i.name,
                    "namespace": i.namespace,
                    "ingress_class": i.ingress_class,
                    "hosts": i.hosts or [],
                    "paths": i.paths or [],
                    "address": i.address,
                    "tls": i.tls,
                    "status": i.status,
                    "created_at": i.created_at.isoformat() if i.created_at else None,
                    "updated_at": i.updated_at.isoformat() if i.updated_at else None,
                }
                for i in ingresses
            ],
        },
    }


@k8s_router.post("/{cluster_id}/ingresses", summary="创建Ingress")
def create_ingress(
    cluster_id: int,
    body: K8sIngressCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    existing = db.scalar(select(K8sIngressResource).where(
        K8sIngressResource.cluster_id == cluster_id,
        K8sIngressResource.namespace == body.namespace,
        K8sIngressResource.name == body.name,
    ))
    before = _audit_ingress_snapshot(existing) if existing else None
    ingress = K8sService.create_ingress_resource(
        db=db,
        cluster_id=cluster_id,
        namespace=body.namespace,
        name=body.name,
        ingress_class=body.ingress_class,
        hosts=body.hosts,
        paths=body.paths,
        address=body.address,
        tls=body.tls,
        status=body.status,
        raw_data=body.raw_data,
    )
    record_audit_change(
        request, entity="k8s_ingress", entity_id=ingress.id,
        before=before, after=_audit_ingress_snapshot(ingress),
    )
    return {"code": 0, "message": "创建成功", "data": {"id": ingress.id, "name": ingress.name}}


@k8s_router.delete("/{cluster_id}/ingresses/{ingress_name}", summary="删除Ingress")
def delete_ingress(
    cluster_id: int,
    ingress_name: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    namespace: str = Query("default"),
):
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
    ingresses, _ = K8sService.list_ingress_resources(db, cluster_id, namespace=namespace, skip=0, limit=1000)
    ingress = next((item for item in ingresses if item.name == ingress_name), None)
    if not ingress:
        raise AppException("Ingress不存在", status_code=404)
    before = _audit_ingress_snapshot(ingress)
    K8sService.delete_ingress_resource(db, ingress.id)
    record_audit_change(
        request, entity="k8s_ingress", entity_id=ingress.id,
        before=before, after={"deleted": True},
    )
    return {"code": 0, "message": "删除成功", "data": {"name": ingress_name}}


@k8s_router.get("/{cluster_id}/helm-releases", summary="集群Helm发布列表")
def list_cluster_helm_releases(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    namespace: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    releases, total = K8sService.list_helm_releases(
        db, cluster_id, namespace=namespace, skip=skip, limit=limit
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": r.id,
                    "name": r.release_name,
                    "release_name": r.release_name,
                    "chart": r.chart_name,
                    "chart_name": r.chart_name,
                    "version": r.chart_version,
                    "chart_version": r.chart_version,
                    "namespace": r.namespace,
                    "status": r.status,
                    "updated_at": r.updated_at.isoformat() if getattr(r, "updated_at", None) else None,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in releases
            ],
        },
    }


@k8s_router.post("/{cluster_id}/helm-install", summary="安装Helm Release")
def install_helm_release(
    cluster_id: int,
    body: ClusterHelmInstall,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        release_name = body.name or body.release_name
        existing = db.scalar(select(HelmRelease).where(
            HelmRelease.cluster_id == cluster_id,
            HelmRelease.namespace == (body.namespace or "default"),
            HelmRelease.release_name == release_name,
        ))
        before = _audit_helm_release_snapshot(existing) if existing else None
        release = K8sService.create_helm_release(
            db=db,
            cluster_id=cluster_id,
            namespace=body.namespace or "default",
            release_name=body.name or body.release_name,
            chart_name=body.chart or body.chart_name,
            chart_version=body.version or body.chart_version,
            values={"raw": body.values} if isinstance(body.values, str) else body.values,
            raw_data=body.raw_data,
        )
        record_audit_change(
            request, entity="k8s_helm_release", entity_id=release.id,
            before=before, after=_audit_helm_release_snapshot(release),
        )
        return {"code": 0, "message": "安装成功", "data": {"id": release.id}}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.get("/{cluster_id}/argocd-applications", summary="集群ArgoCD应用列表")
def list_cluster_argocd_apps(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    apps, total = K8sService.list_argocd_apps(
        db, cluster_id=cluster_id, skip=skip, limit=limit
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": a.id,
                    "name": a.name,
                    "namespace": "argocd",
                    "repo_url": a.repo_url,
                    "source_repo": a.repo_url,
                    "target_revision": a.target_revision,
                    "health_status": a.health_status,
                    "sync_status": a.sync_status,
                    "cluster_id": a.cluster_id,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in apps
            ],
        },
    }


@k8s_router.post("/{cluster_id}/argocd-applications", summary="创建ArgoCD应用")
def create_cluster_argocd_app(
    cluster_id: int,
    body: ArgoCDApplicationCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        existing = db.scalar(select(ArgoCDApplication).where(ArgoCDApplication.name == body.name))
        before = _audit_argocd_app_snapshot(existing) if existing else None
        app = K8sService.create_argocd_app(
            db=db,
            name=body.name,
            repo_url=body.repoUrl or body.repo_url,
            target_revision=body.target_revision or "HEAD",
            sync_policy=body.sync_policy or {"path": body.path, "destination": body.destination},
            cluster_id=cluster_id,
            raw_data=body.raw_data,
        )
        record_audit_change(
            request, entity="k8s_argocd_application", entity_id=app.id,
            before=before, after=_audit_argocd_app_snapshot(app),
        )
        return {"code": 0, "message": "创建成功", "data": {"id": app.id, "name": app.name}}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


# Deployment Endpoints
@k8s_router.get("/{cluster_id}/deployments", summary="部署列表")
def list_deployments(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    namespace: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    """Get list of deployments for cluster."""
    deployments, total = K8sService.list_deployments(
        db, cluster_id, namespace=namespace, skip=skip, limit=limit
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": d.id,
                    "namespace": d.namespace,
                    "name": d.name,
                    "replicas": d.replicas,
                    "ready_replicas": d.ready_replicas,
                    "image": d.image,
                    "status": d.status,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
                for d in deployments
            ],
        },
    }


@k8s_router.post("/{cluster_id}/deployments", summary="创建部署")
def create_deployment(
    cluster_id: int,
    body: K8sDeploymentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new deployment."""
    try:
        existing = db.scalar(select(K8sDeployment).where(
            K8sDeployment.cluster_id == cluster_id,
            K8sDeployment.namespace == body.namespace,
            K8sDeployment.name == body.name,
        ))
        before = _audit_deployment_snapshot(existing) if existing else None
        deployment = K8sService.create_deployment(
            db=db,
            cluster_id=cluster_id,
            namespace=body.namespace,
            name=body.name,
            image=body.image,
            replicas=body.replicas,
            ready_replicas=body.ready_replicas,
            status=body.status,
            raw_data=body.raw_data,
        )
        record_audit_change(
            request, entity="k8s_deployment", entity_id=deployment.id,
            before=before, after=_audit_deployment_snapshot(deployment),
        )
        return {
            "code": 0,
            "message": "创建成功",
            "data": {"id": deployment.id, "name": deployment.name},
        }
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.get("/{cluster_id}/deployments/{deployment_id}", summary="部署详情")
def get_deployment(
    cluster_id: int,
    deployment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get deployment details."""
    deployment = K8sService.get_deployment(db, deployment_id)
    if not deployment or deployment.cluster_id != cluster_id:
        raise AppException("部署不存在", status_code=404)

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "id": deployment.id,
            "cluster_id": deployment.cluster_id,
            "namespace": deployment.namespace,
            "name": deployment.name,
            "replicas": deployment.replicas,
            "ready_replicas": deployment.ready_replicas,
            "image": deployment.image,
            "status": deployment.status,
            "raw_data": deployment.raw_data,
            "created_at": deployment.created_at.isoformat() if deployment.created_at else None,
        },
    }


@k8s_router.put("/{cluster_id}/deployments/{deployment_id}", summary="更新部署")
def update_deployment(
    cluster_id: int,
    deployment_id: int,
    body: K8sDeploymentUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update deployment."""
    try:
        deployment = K8sService.get_deployment(db, deployment_id)
        if not deployment or deployment.cluster_id != cluster_id:
            raise AppException("部署不存在", status_code=404)
        before = _audit_deployment_snapshot(deployment)
        deployment = K8sService.update_deployment(db, deployment_id, **body.model_dump(exclude_unset=True))
        record_audit_change(
            request, entity="k8s_deployment", entity_id=deployment.id,
            before=before, after=_audit_deployment_snapshot(deployment),
        )
        return {
            "code": 0,
            "message": "更新成功",
            "data": {"id": deployment.id},
        }
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.delete("/{cluster_id}/deployments/{deployment_id}", summary="删除部署")
def delete_deployment(
    cluster_id: int,
    deployment_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete deployment."""
    try:
        deployment = K8sService.get_deployment(db, deployment_id)
        if not deployment or deployment.cluster_id != cluster_id:
            raise AppException("部署不存在", status_code=404)
        before = _audit_deployment_snapshot(deployment)
        K8sService.delete_deployment(db, deployment_id)
        record_audit_change(
            request, entity="k8s_deployment", entity_id=deployment_id,
            before=before, after={"deleted": True},
        )
        return {"code": 0, "message": "删除成功"}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


# Helm Release Endpoints
@helm_router.get("/", summary="Helm发布列表")
def list_helm_releases(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    cluster_id: int | None = Query(None),
    namespace: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    """Get list of Helm releases."""
    if not cluster_id:
        raise AppException("cluster_id参数必须", status_code=400)

    releases, total = K8sService.list_helm_releases(
        db, cluster_id, namespace=namespace, skip=skip, limit=limit
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": r.id,
                    "cluster_id": r.cluster_id,
                    "namespace": r.namespace,
                    "release_name": r.release_name,
                    "chart_name": r.chart_name,
                    "chart_version": r.chart_version,
                    "status": r.status,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in releases
            ],
        },
    }


@helm_router.post("/", summary="创建Helm发布")
def create_helm_release(
    body: HelmReleaseCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new Helm release."""
    try:
        existing = db.scalar(select(HelmRelease).where(
            HelmRelease.cluster_id == body.cluster_id,
            HelmRelease.namespace == body.namespace,
            HelmRelease.release_name == body.release_name,
        ))
        before = _audit_helm_release_snapshot(existing) if existing else None
        release = K8sService.create_helm_release(
            db=db,
            cluster_id=body.cluster_id,
            namespace=body.namespace,
            release_name=body.release_name,
            chart_name=body.chart_name,
            chart_version=body.chart_version,
            values=body.values,
            raw_data=body.raw_data,
        )
        record_audit_change(
            request, entity="k8s_helm_release", entity_id=release.id,
            before=before, after=_audit_helm_release_snapshot(release),
        )
        return {
            "code": 0,
            "message": "创建成功",
            "data": {"id": release.id, "release_name": release.release_name},
        }
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@helm_router.get("/{release_id}", summary="Helm发布详情")
def get_helm_release(
    release_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get Helm release details."""
    release = K8sService.get_helm_release(db, release_id)
    if not release:
        raise AppException("Helm发布不存在", status_code=404)

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "id": release.id,
            "cluster_id": release.cluster_id,
            "namespace": release.namespace,
            "release_name": release.release_name,
            "chart_name": release.chart_name,
            "chart_version": release.chart_version,
            "values": release.values,
            "status": release.status,
            "raw_data": release.raw_data,
            "created_at": release.created_at.isoformat() if release.created_at else None,
        },
    }


@helm_router.delete("/{release_id}", summary="删除Helm发布")
def delete_helm_release(
    release_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete Helm release."""
    try:
        release = K8sService.get_helm_release(db, release_id)
        if not release:
            raise AppException("Helm发布不存在", status_code=404)
        before = _audit_helm_release_snapshot(release)
        K8sService.delete_helm_release(db, release_id)
        record_audit_change(
            request, entity="k8s_helm_release", entity_id=release_id,
            before=before, after={"deleted": True},
        )
        return {"code": 0, "message": "删除成功"}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@helm_router.post("/{release_id}/rollback", summary="回滚Helm发布")
def rollback_helm_release(
    release_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a Helm release as deployed after a rollback request."""
    release = K8sService.get_helm_release(db, release_id)
    if not release:
        raise AppException("Helm发布不存在", status_code=404)
    before = _audit_helm_release_snapshot(release)
    release.status = "deployed"
    db.commit()
    record_audit_change(
        request, entity="k8s_helm_release_rollback", entity_id=release.id,
        before=before, after=_audit_helm_release_snapshot(release),
    )
    return {
        "code": 0,
        "message": "回滚成功",
        "data": {"id": release.id, "status": release.status},
    }


# ArgoCD Application Endpoints
@argocd_router.get("/", summary="ArgoCD应用列表")
def list_argocd_apps(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    cluster_id: int | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    """Get list of ArgoCD applications."""
    apps, total = K8sService.list_argocd_apps(
        db, cluster_id=cluster_id, skip=skip, limit=limit
    )
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "total": total,
            "items": [
                {
                    "id": a.id,
                    "name": a.name,
                    "repo_url": a.repo_url,
                    "target_revision": a.target_revision,
                    "health_status": a.health_status,
                    "sync_status": a.sync_status,
                    "cluster_id": a.cluster_id,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in apps
            ],
        },
    }


@argocd_router.post("/", summary="创建ArgoCD应用")
def create_argocd_app(
    body: ArgoCDApplicationCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new ArgoCD application."""
    try:
        existing = db.scalar(select(ArgoCDApplication).where(ArgoCDApplication.name == body.name))
        before = _audit_argocd_app_snapshot(existing) if existing else None
        app = K8sService.create_argocd_app(
            db=db,
            name=body.name,
            repo_url=body.repo_url or body.repoUrl,
            target_revision=body.target_revision,
            sync_policy=body.sync_policy,
            cluster_id=body.cluster_id,
            raw_data=body.raw_data,
        )
        record_audit_change(
            request, entity="k8s_argocd_application", entity_id=app.id,
            before=before, after=_audit_argocd_app_snapshot(app),
        )
        return {
            "code": 0,
            "message": "创建成功",
            "data": {"id": app.id, "name": app.name},
        }
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@argocd_router.post("/{app_name}/sync", summary="同步ArgoCD应用")
@argocd_compat_router.post("/{app_name}/sync", summary="同步ArgoCD应用")
def sync_argocd_app_by_name(
    app_name: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Frontend compatibility endpoint for ArgoCD sync by application name."""
    apps, _ = K8sService.list_argocd_apps(db, skip=0, limit=1000)
    app = next((item for item in apps if item.name == app_name), None)
    if not app:
        raise AppException("ArgoCD应用不存在", status_code=404)
    before = _audit_argocd_app_snapshot(app)
    app.sync_status = "Synced"
    app.health_status = "Healthy"
    db.commit()
    record_audit_change(
        request, entity="k8s_argocd_application_sync", entity_id=app.id,
        before=before, after=_audit_argocd_app_snapshot(app),
    )
    return {
        "code": 0,
        "message": "同步已启动",
        "data": {"id": app.id, "name": app.name},
    }


@argocd_router.post("/{app_name}/rollback", summary="回滚ArgoCD应用")
@argocd_compat_router.post("/{app_name}/rollback", summary="回滚ArgoCD应用")
def rollback_argocd_app_by_name(
    app_name: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Frontend compatibility endpoint for ArgoCD rollback by application name."""
    apps, _ = K8sService.list_argocd_apps(db, skip=0, limit=1000)
    app = next((item for item in apps if item.name == app_name), None)
    if not app:
        raise AppException("ArgoCD应用不存在", status_code=404)
    before = _audit_argocd_app_snapshot(app)
    app.sync_status = "OutOfSync"
    db.commit()
    record_audit_change(
        request, entity="k8s_argocd_application_rollback", entity_id=app.id,
        before=before, after=_audit_argocd_app_snapshot(app),
    )
    return {
        "code": 0,
        "message": "回滚已启动",
        "data": {"id": app.id, "name": app.name},
    }


@argocd_router.get("/{app_id}", summary="ArgoCD应用详情")
def get_argocd_app(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get ArgoCD application details."""
    app = K8sService.get_argocd_app(db, app_id)
    if not app:
        raise AppException("ArgoCD应用不存在", status_code=404)

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "id": app.id,
            "name": app.name,
            "repo_url": app.repo_url,
            "target_revision": app.target_revision,
            "sync_policy": app.sync_policy,
            "health_status": app.health_status,
            "sync_status": app.sync_status,
            "cluster_id": app.cluster_id,
            "raw_data": app.raw_data,
            "created_at": app.created_at.isoformat() if app.created_at else None,
        },
    }


@argocd_router.delete("/{app_id}", summary="删除ArgoCD应用")
def delete_argocd_app(
    app_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete ArgoCD application."""
    try:
        app = K8sService.get_argocd_app(db, app_id)
        if not app:
            raise AppException("ArgoCD应用不存在", status_code=404)
        before = _audit_argocd_app_snapshot(app)
        K8sService.delete_argocd_app(db, app_id)
        record_audit_change(
            request, entity="k8s_argocd_application", entity_id=app_id,
            before=before, after={"deleted": True},
        )
        return {"code": 0, "message": "删除成功"}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)
