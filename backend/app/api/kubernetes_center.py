"""Enterprise live-resource APIs for the Kubernetes center."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import ssl
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request, Response, WebSocket, WebSocketDisconnect
import websockets
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission, client_ip
from app.core.audit_change import record_audit_change
from app.core.exceptions import AppException, AuthError
from app.core.site_viewer import SITE_VIEWER
from app.database.session import get_db
from app.database.session import SessionLocal
from app.models.k8s import K8sCluster
from app.models.kubernetes_exec import KubernetesExecCommand, KubernetesExecSession
from app.models.kubernetes_access import KubernetesAccessGrant
from app.models.kubernetes_helm import KubernetesHelmOperation
from app.models.kubernetes_discovery import KubernetesDiscoveryRun
from app.models.kubernetes_argocd import KubernetesArgoCDOperation, KubernetesArgoCDServer
from app.models.kubernetes_export import KubernetesExportTask
from app.models.role import Role
from app.models.user import User
from app.schemas.kubernetes_access import KubernetesAccessGrantCreate
from app.schemas.kubernetes_center import (
    KubernetesDeleteRequest,
    KubernetesManifestRequest,
    KubernetesPatchRequest,
    KubernetesScaleRequest,
    KubernetesExportRequest,
    HelmReleaseInstallRequest,
    HelmReleaseRollbackRequest,
    HelmReleaseUninstallRequest,
    HelmReleaseUpgradeRequest,
    ArgoCDRefreshRequest,
    ArgoCDRollbackRequest,
    ArgoCDServerCreateRequest,
    ArgoCDServerUpdateRequest,
    ArgoCDSyncRequest,
)
from app.services.k8s_service import K8sService
from app.services.kubernetes_gateway import KubernetesGateway, RESOURCE_DEFINITIONS
from app.services.kubernetes_discovery_service import KubernetesDiscoveryService
from app.services.kubernetes_event_service import KubernetesEventService
from app.services.kubernetes_access_service import KubernetesAccessService
from app.services.helm_runner import HelmRunner
from app.services.kubernetes_helm_service import KubernetesHelmService
from app.services.kubernetes_argocd_service import ArgoCDGateway, KubernetesArgoCDService
from app.services.kubernetes_export_service import KubernetesExportService
from app.services.rbac_service import RBACService
from app.core.ws_auth import (
    authenticate_websocket_message, WebSocketSessionGuard, run_websocket_session,
    run_sync_off_loop,
)
from datetime import datetime, timezone


router = APIRouter(prefix="/kubernetes", tags=["Kubernetes资源中心"])
logger = logging.getLogger("opspilot.kubernetes")


def _cluster(db: Session, cluster_id: int) -> K8sCluster:
    cluster = K8sService.get_cluster(db, cluster_id)
    if not cluster:
        raise AppException("集群不存在", status_code=404)
    return cluster


def _argocd_server_data(server: KubernetesArgoCDServer) -> dict[str, Any]:
    return {
        "id": server.id,
        "name": server.name,
        "base_url": server.base_url,
        "verify_tls": server.verify_tls,
        "custom_ca": bool(server.ca_cert),
        "cluster_id": server.cluster_id,
        "status": server.status,
        "version": server.version,
        "last_tested_at": server.last_tested_at.isoformat() if server.last_tested_at else None,
        "credential_fingerprint": server.credential_fingerprint,
        "enabled": server.enabled,
        "created_at": server.created_at.isoformat() if server.created_at else None,
        "updated_at": server.updated_at.isoformat() if server.updated_at else None,
    }


def _audit_argocd_server_snapshot(server: KubernetesArgoCDServer) -> dict[str, Any]:
    """Return auditable server configuration without credentials or CA content."""
    return {
        "id": server.id,
        "name": server.name,
        "base_url": server.base_url,
        "verify_tls": server.verify_tls,
        "custom_ca_configured": bool(server.ca_cert),
        "cluster_id": server.cluster_id,
        "status": server.status,
        "version": server.version,
        "last_tested_at": server.last_tested_at.isoformat() if server.last_tested_at else None,
        "enabled": server.enabled,
    }


def _audit_argocd_operation_snapshot(record: KubernetesArgoCDOperation) -> dict[str, Any]:
    """Link a completed ArgoCD mutation without copying application data."""
    return {
        "id": record.id,
        "operation_id": record.operation_id,
        "server_id": record.server_id,
        "cluster_id": record.cluster_id,
        "application": record.application,
        "action": record.action,
        "status": record.status,
        "dry_run": record.dry_run,
        "started_at": record.started_at.isoformat() if record.started_at else None,
        "finished_at": record.finished_at.isoformat() if record.finished_at else None,
        "duration_ms": record.duration_ms,
    }


def _argocd_server(db: Session, user: User, server_id: int) -> KubernetesArgoCDServer:
    server = db.get(KubernetesArgoCDServer, server_id)
    if not server:
        raise AppException("ArgoCD Server不存在", status_code=404)
    if not server.enabled:
        raise AppException("ArgoCD Server已停用", status_code=404)
    if server.cluster_id is None:
        if user.role != "admin":
            raise AppException("未关联集群的ArgoCD Server仅管理员可访问", status_code=403)
    else:
        KubernetesAccessService.require_cluster(db, user, server.cluster_id, cluster_scoped=True)
    return server


def _require_resource_scope(
    db: Session,
    user: User,
    cluster_id: int,
    resource_key: str,
    *,
    namespace: str | None = None,
    resource_name: str | None = None,
) -> dict:
    definition = KubernetesGateway.definition(resource_key)
    if resource_key == "namespaces":
        # Listing namespaces is filtered later. A concrete Namespace object is
        # governed by that Namespace grant; creating one requires cluster scope.
        if resource_name:
            return KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=resource_name)
        return KubernetesAccessService.require_cluster(db, user, cluster_id)
    if not definition.namespaced:
        return KubernetesAccessService.require_cluster(db, user, cluster_id, cluster_scoped=True)
    scope = KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    if not namespace and not scope["all_namespaces"]:
        raise AppException(
            "当前账号仅有Namespace级授权，请先选择授权的Namespace",
            status_code=422,
            details={"authorized_namespaces": scope["namespaces"]},
        )
    return scope


def _grant_data(
    db: Session,
    grant: KubernetesAccessGrant,
    *,
    users: dict[int, User] | None = None,
    roles: dict[int, Role] | None = None,
    clusters: dict[int, K8sCluster] | None = None,
) -> dict[str, Any]:
    """Serialize an access grant without per-row lookups when maps are given."""
    user = users.get(grant.user_id) if users is not None and grant.user_id else (
        db.get(User, grant.user_id) if grant.user_id else None
    )
    role = roles.get(grant.role_id) if roles is not None and grant.role_id else (
        db.get(Role, grant.role_id) if grant.role_id else None
    )
    cluster = clusters.get(grant.cluster_id) if clusters is not None else db.get(K8sCluster, grant.cluster_id)
    return {
        "id": grant.id,
        "cluster_id": grant.cluster_id,
        "cluster_name": cluster.name if cluster else None,
        "namespace": grant.namespace,
        "subject_type": "user" if grant.user_id else "role",
        "user_id": grant.user_id,
        "role_id": grant.role_id,
        "subject_name": user.username if user else (role.name if role else None),
        "enabled": grant.enabled,
        "expires_at": grant.expires_at.isoformat() if grant.expires_at else None,
        "note": grant.note,
        "created_at": grant.created_at.isoformat() if grant.created_at else None,
    }


def _audit_access_grant_snapshot(grant: KubernetesAccessGrant) -> dict[str, Any]:
    """Return the security-relevant, non-free-text state of an access grant."""
    return {
        "id": grant.id,
        "cluster_id": grant.cluster_id,
        "namespace": grant.namespace,
        "subject_type": "user" if grant.user_id else "role",
        "user_id": grant.user_id,
        "role_id": grant.role_id,
        "enabled": grant.enabled,
        "expires_at": grant.expires_at.isoformat() if grant.expires_at else None,
        "created_by": grant.created_by,
    }


def _audit_helm_operation_snapshot(record: KubernetesHelmOperation) -> dict[str, Any]:
    """Summarize a Helm mutation without values, command text or runner errors."""
    return {
        "id": record.id,
        "operation_id": record.operation_id,
        "cluster_id": record.cluster_id,
        "namespace": record.namespace,
        "release_name": record.release_name,
        "action": record.action,
        "chart": record.chart,
        "chart_version": record.chart_version,
        "requested_revision": record.requested_revision,
        "status": record.status,
        "dry_run": record.dry_run,
        "values_sha256": record.values_sha256,
        "started_at": record.started_at.isoformat() if record.started_at else None,
        "finished_at": record.finished_at.isoformat() if record.finished_at else None,
        "duration_ms": record.duration_ms,
    }


def _json_sha256(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def _audit_kubernetes_resource_snapshot(
    *,
    cluster_id: int,
    resource_key: str,
    namespace: str | None,
    name: str,
    action: str,
    dry_run: bool,
    resource_version: str | None = None,
    payload_sha256: str | None = None,
    replicas: int | None = None,
    propagation_policy: str | None = None,
    grace_period_seconds: int | None = None,
) -> dict[str, Any]:
    """Stable mutation facts; never copy an arbitrary Kubernetes response body."""
    snapshot: dict[str, Any] = {
        "cluster_id": cluster_id,
        "resource_key": resource_key,
        "namespace": namespace,
        "name": name,
        "action": action,
        "dry_run": dry_run,
    }
    if resource_version is not None:
        snapshot["resource_version"] = resource_version
    if payload_sha256 is not None:
        snapshot["payload_sha256"] = payload_sha256
    if replicas is not None:
        snapshot["replicas"] = replicas
    if propagation_policy is not None:
        snapshot["propagation_policy"] = propagation_policy
    if grace_period_seconds is not None:
        snapshot["grace_period_seconds"] = grace_period_seconds
    return snapshot


def _audit_export_task_snapshot(task: KubernetesExportTask) -> dict[str, Any]:
    """Export task state without free-form filters, file details or error text."""
    return {
        "id": task.id,
        "task_no": task.task_no,
        "cluster_id": task.cluster_id,
        "resource_key": task.resource_key,
        "namespace": task.namespace,
        "retry_of_task_id": task.retry_of_task_id,
        "status": task.status,
        "scanned_items": task.scanned_items,
        "exported_items": task.exported_items,
        "created_by": task.created_by,
        "cancelled_by": task.cancelled_by,
        "cancel_requested_at": task.cancel_requested_at.isoformat() if task.cancel_requested_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "finished_at": task.finished_at.isoformat() if task.finished_at else None,
        "expires_at": task.expires_at.isoformat() if task.expires_at else None,
    }


def _discovery_result_data(item) -> dict[str, Any]:
    return {
        "resource_key": item.resource_key,
        "status": item.status,
        "resource_count": item.resource_count,
        "added": item.added_count,
        "updated": item.updated_count,
        "removed": item.removed_count,
        "unchanged": item.unchanged_count,
        "failed": item.failed_count,
        "api_latency_ms": item.api_latency_ms,
        "pages": item.pages,
        "snapshot_hash": item.snapshot_hash,
        "error_category": item.error_category,
        "error_message": item.error_message,
    }


def _discovery_data(run, results=()) -> dict[str, Any]:
    resource_statuses = {
        item.resource_key: _discovery_result_data(item)
        for item in results
    }
    return {
        "id": run.id,
        "cluster_id": run.cluster_id,
        "trigger": run.trigger,
        "status": run.status,
        "started_at": run.started_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "duration_ms": run.duration_ms,
        "resource_counts": run.resource_counts or {},
        "errors": run.errors or {},
        "resource_total": sum(value for value in (run.resource_counts or {}).values() if isinstance(value, int)),
        "resource_statuses": resource_statuses,
        "added": sum(item.added_count for item in results),
        "updated": sum(item.updated_count for item in results),
        "removed": sum(item.removed_count for item in results),
        "failed": sum(item.failed_count for item in results),
    }


def _audit_discovery_run_snapshot(run: KubernetesDiscoveryRun) -> dict[str, Any]:
    """Summarize a completed discovery without copying inventory or errors."""
    counts = run.resource_counts or {}
    return {
        "id": run.id,
        "cluster_id": run.cluster_id,
        "trigger": run.trigger,
        "status": run.status,
        "duration_ms": run.duration_ms,
        "resource_type_count": len(counts),
        "resource_total": sum(value for value in counts.values() if isinstance(value, int)),
        "error_type_count": len(run.errors or {}),
    }


def _audit_event_collection_snapshot(cluster_id: int, result: dict[str, Any]) -> dict[str, Any]:
    """Keep bounded aggregate event-collection facts only."""
    return {
        "cluster_id": cluster_id,
        "action": "event_history_collect",
        **{
            key: int(result.get(key, 0))
            for key in ("observed", "inserted", "updated", "skipped", "pruned", "pages")
            if isinstance(result.get(key), int)
        },
    }


def _websocket_ssl(cluster: K8sCluster) -> ssl.SSLContext:
    verify = K8sService._k8s_verify(cluster)
    if isinstance(verify, ssl.SSLContext):
        return verify
    context = ssl.create_default_context()
    if verify is False:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


def _client_ip(websocket: WebSocket) -> str | None:
    return client_ip(websocket)


def _request_ip(request: Request) -> str | None:
    return client_ip(request)


def _export_task(
    db: Session,
    user: User,
    task_no: str,
) -> KubernetesExportTask:
    task = db.scalar(select(KubernetesExportTask).where(KubernetesExportTask.task_no == task_no))
    if task is None or (user.role != "admin" and task.created_by != user.id):
        raise AppException("Kubernetes导出任务不存在", status_code=404)
    _cluster(db, task.cluster_id)
    _require_resource_scope(
        db,
        user,
        task.cluster_id,
        task.resource_key,
        namespace=task.namespace,
    )
    return task


@router.get("/resource-types", summary="支持的Kubernetes资源类型")
def resource_types(
    _: User = Depends(require_permission("k8s", "read")),
):
    return {
        "code": 0,
        "message": "ok",
        "data": [
            {
                "key": definition.key,
                "kind": definition.kind,
                "api_version": definition.api_version,
                "namespaced": definition.namespaced,
            }
            for definition in RESOURCE_DEFINITIONS.values()
        ],
    }


@router.get("/access-grants", summary="Kubernetes集群与Namespace访问授权")
def list_access_grants(
    cluster_id: int | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("k8s", "scope_manage")),
):
    query = select(KubernetesAccessGrant)
    if cluster_id is not None:
        query = query.where(KubernetesAccessGrant.cluster_id == cluster_id)
    grants = db.scalars(query.order_by(KubernetesAccessGrant.id.desc())).all()
    user_ids = {item.user_id for item in grants if item.user_id is not None}
    role_ids = {item.role_id for item in grants if item.role_id is not None}
    cluster_ids = {item.cluster_id for item in grants}
    users = {
        item.id: item for item in db.scalars(select(User).where(User.id.in_(user_ids))).all()
    } if user_ids else {}
    roles = {
        item.id: item for item in db.scalars(select(Role).where(Role.id.in_(role_ids))).all()
    } if role_ids else {}
    clusters = {
        item.id: item for item in db.scalars(select(K8sCluster).where(K8sCluster.id.in_(cluster_ids))).all()
    } if cluster_ids else {}
    return {"code": 0, "message": "ok", "data": {"items": [
        _grant_data(db, item, users=users, roles=roles, clusters=clusters) for item in grants
    ]}}


@router.get("/access-subjects", summary="Kubernetes访问授权候选主体")
def list_access_subjects(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("k8s", "scope_manage")),
):
    users = db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.username)).all()
    roles = db.scalars(select(Role).order_by(Role.name)).all()
    clusters = db.scalars(select(K8sCluster).order_by(K8sCluster.name)).all()
    return {"code": 0, "message": "ok", "data": {
        "users": [{"id": item.id, "name": item.username, "role": item.role} for item in users],
        "roles": [{"id": item.id, "name": item.name, "code": item.code} for item in roles],
        "clusters": [{"id": item.id, "name": item.name, "status": item.status} for item in clusters],
    }}


@router.post("/access-grants", summary="创建Kubernetes访问授权")
def create_access_grant(
    body: KubernetesAccessGrantCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "scope_manage")),
):
    grant = KubernetesAccessService.create_grant(
        db,
        **body.model_dump(),
        created_by=user.id,
    )
    record_audit_change(
        request,
        entity="kubernetes_access_grant",
        entity_id=grant.id,
        before=None,
        after=_audit_access_grant_snapshot(grant),
    )
    return {"code": 0, "message": "访问授权已创建", "data": _grant_data(db, grant)}


@router.delete("/access-grants/{grant_id}", summary="删除Kubernetes访问授权")
def delete_access_grant(
    grant_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("k8s", "scope_manage")),
):
    grant = db.get(KubernetesAccessGrant, grant_id)
    if grant is None:
        raise AppException("访问授权不存在", status_code=404)
    before = _audit_access_grant_snapshot(grant)
    KubernetesAccessService.delete_grant(db, grant_id)
    record_audit_change(
        request,
        entity="kubernetes_access_grant",
        entity_id=grant_id,
        before=before,
        after=None,
    )
    return {"code": 0, "message": "访问授权已删除"}


@router.get("/clusters/{cluster_id}/access-scope", summary="当前用户Kubernetes访问范围")
def current_access_scope(
    cluster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    _cluster(db, cluster_id)
    scope = KubernetesAccessService.require_cluster(db, user, cluster_id)
    return {"code": 0, "message": "ok", "data": scope}


@router.get("/argocd/servers", summary="ArgoCD Server配置列表")
def list_argocd_servers(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    servers = db.scalars(
        select(KubernetesArgoCDServer)
        .where(KubernetesArgoCDServer.enabled.is_(True))
        .order_by(KubernetesArgoCDServer.name)
    ).all()
    if user.role != "admin":
        cluster_ids = KubernetesAccessService.accessible_cluster_ids(db, user)
        servers = [item for item in servers if item.cluster_id in cluster_ids]
    return {"code": 0, "message": "ok", "data": {"items": [_argocd_server_data(item) for item in servers]}}


@router.post("/argocd/servers", summary="新增ArgoCD Server")
def create_argocd_server(
    body: ArgoCDServerCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    if body.cluster_id is None:
        if user.role != "admin":
            raise AppException("未关联集群的ArgoCD Server仅管理员可创建", status_code=403)
    else:
        _cluster(db, body.cluster_id)
        KubernetesAccessService.require_cluster(db, user, body.cluster_id, cluster_scoped=True)
    server = KubernetesArgoCDService.create_server(db, **body.model_dump())
    record_audit_change(
        request,
        entity="kubernetes_argocd_server",
        entity_id=server.id,
        before=None,
        after=_audit_argocd_server_snapshot(server),
    )
    return {"code": 0, "message": "ArgoCD Server已创建", "data": _argocd_server_data(server)}


@router.put("/argocd/servers/{server_id}", summary="更新ArgoCD Server")
def update_argocd_server(
    server_id: int,
    body: ArgoCDServerUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    server = _argocd_server(db, user, server_id)
    before = _audit_argocd_server_snapshot(server)
    data = body.model_dump(exclude_unset=True)
    if data.get("cluster_id"):
        _cluster(db, data["cluster_id"])
        KubernetesAccessService.require_cluster(db, user, data["cluster_id"], cluster_scoped=True)
    server = KubernetesArgoCDService.update_server(db, server, **data)
    record_audit_change(
        request,
        entity="kubernetes_argocd_server",
        entity_id=server.id,
        before=before,
        after=_audit_argocd_server_snapshot(server),
    )
    return {"code": 0, "message": "ArgoCD Server已更新", "data": _argocd_server_data(server)}


@router.delete("/argocd/servers/{server_id}", summary="删除ArgoCD Server")
def delete_argocd_server(
    server_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    server = _argocd_server(db, user, server_id)
    before = _audit_argocd_server_snapshot(server)
    server.enabled = False
    server.status = "disabled"
    db.commit()
    record_audit_change(
        request,
        entity="kubernetes_argocd_server",
        entity_id=server.id,
        before=before,
        after=_audit_argocd_server_snapshot(server),
    )
    return {"code": 0, "message": "ArgoCD Server已停用，操作审计已保留"}


@router.post("/argocd/servers/{server_id}/test", summary="测试ArgoCD Server连接")
async def test_argocd_server(
    server_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    server = _argocd_server(db, user, server_id)
    try:
        async with ArgoCDGateway(server) as gateway:
            version = await gateway.version()
        server.status = "active"
        server.version = version
    except AppException:
        server.status = "error"
        server.last_tested_at = datetime.now(timezone.utc)
        db.commit()
        raise
    server.last_tested_at = datetime.now(timezone.utc)
    db.commit()
    record_audit_change(
        request,
        entity="kubernetes_argocd_server",
        entity_id=server.id,
        before=None,
        after=_audit_argocd_server_snapshot(server),
    )
    return {"code": 0, "message": "ArgoCD连接成功", "data": _argocd_server_data(server)}


@router.get("/argocd/servers/{server_id}/applications", summary="实时查询ArgoCD Applications")
async def list_argocd_applications_live(
    server_id: int,
    project: str | None = Query(None, max_length=253),
    selector: str | None = Query(None, max_length=1024),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    server = _argocd_server(db, user, server_id)
    async with ArgoCDGateway(server) as gateway:
        items = await gateway.applications(project=project, selector=selector)
    return {"code": 0, "message": "ok", "data": {"items": items, "source": "argocd-live"}}


@router.get("/argocd/servers/{server_id}/applications/{application}", summary="实时查询ArgoCD Application详情")
async def get_argocd_application_live(
    server_id: int,
    application: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    server = _argocd_server(db, user, server_id)
    async with ArgoCDGateway(server) as gateway:
        result = await gateway.application(application)
    return {"code": 0, "message": "ok", "data": result}


@router.get("/argocd/servers/{server_id}/projects", summary="实时查询ArgoCD Projects")
async def list_argocd_projects_live(
    server_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    server = _argocd_server(db, user, server_id)
    async with ArgoCDGateway(server) as gateway:
        items = await gateway.projects()
    return {"code": 0, "message": "ok", "data": {"items": items, "source": "argocd-live"}}


@router.get("/argocd/servers/{server_id}/repositories", summary="实时查询ArgoCD Repositories")
async def list_argocd_repositories_live(
    server_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    server = _argocd_server(db, user, server_id)
    async with ArgoCDGateway(server) as gateway:
        items = await gateway.repositories()
    return {"code": 0, "message": "ok", "data": {"items": items, "source": "argocd-live"}}


@router.post("/argocd/servers/{server_id}/applications/{application}/refresh", summary="刷新ArgoCD Application")
async def refresh_argocd_application(
    request: Request,
    server_id: int,
    application: str,
    body: ArgoCDRefreshRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    server = _argocd_server(db, user, server_id)
    async with ArgoCDGateway(server) as gateway:
        record, result = await KubernetesArgoCDService.execute(
            db, server, application=application, action="refresh", user=user,
            client_ip=_request_ip(request), request_summary=body.model_dump(),
            operation=lambda: gateway.application(application, refresh=body.refresh_type),
        )
    record_audit_change(
        request,
        entity="kubernetes_argocd_operation",
        entity_id=record.id,
        before=None,
        after=_audit_argocd_operation_snapshot(record),
    )
    return {"code": 0, "message": "ArgoCD Application已刷新", "data": {"operation_id": record.operation_id, **result}}


@router.post("/argocd/servers/{server_id}/applications/{application}/sync", summary="同步ArgoCD Application")
async def sync_argocd_application_live(
    request: Request,
    server_id: int,
    application: str,
    body: ArgoCDSyncRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    server = _argocd_server(db, user, server_id)
    async with ArgoCDGateway(server) as gateway:
        record, result = await KubernetesArgoCDService.execute(
            db, server, application=application, action="sync", user=user,
            client_ip=_request_ip(request), request_summary=body.model_dump(), dry_run=body.dry_run,
            operation=lambda: gateway.sync(
                application, revision=body.revision, prune=body.prune,
                dry_run=body.dry_run, strategy=body.strategy,
            ),
        )
    record_audit_change(
        request,
        entity="kubernetes_argocd_operation",
        entity_id=record.id,
        before=None,
        after=_audit_argocd_operation_snapshot(record),
    )
    return {"code": 0, "message": "ArgoCD同步请求已提交", "data": {"operation_id": record.operation_id, **result}}


@router.post("/argocd/servers/{server_id}/applications/{application}/rollback", summary="回滚ArgoCD Application")
async def rollback_argocd_application_live(
    request: Request,
    server_id: int,
    application: str,
    body: ArgoCDRollbackRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    server = _argocd_server(db, user, server_id)
    async with ArgoCDGateway(server) as gateway:
        record, result = await KubernetesArgoCDService.execute(
            db, server, application=application, action="rollback", user=user,
            client_ip=_request_ip(request), request_summary=body.model_dump(),
            operation=lambda: gateway.rollback(application, body.history_id),
        )
    record_audit_change(
        request,
        entity="kubernetes_argocd_operation",
        entity_id=record.id,
        before=None,
        after=_audit_argocd_operation_snapshot(record),
    )
    return {"code": 0, "message": "ArgoCD回滚请求已提交", "data": {"operation_id": record.operation_id, **result}}


@router.get("/argocd/servers/{server_id}/operations", summary="ArgoCD操作审计")
def list_argocd_operations(
    server_id: int,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    server = _argocd_server(db, user, server_id)
    rows = db.scalars(
        select(KubernetesArgoCDOperation)
        .where(KubernetesArgoCDOperation.server_id == server.id)
        .order_by(KubernetesArgoCDOperation.started_at.desc(), KubernetesArgoCDOperation.id.desc())
        .limit(limit)
    ).all()
    return {"code": 0, "message": "ok", "data": {"items": [{
        "operation_id": item.operation_id,
        "application": item.application,
        "action": item.action,
        "status": item.status,
        "dry_run": item.dry_run,
        "request_summary": item.request_summary or {},
        "result_summary": item.result_summary or {},
        "username": item.username,
        "client_ip": item.client_ip,
        "started_at": item.started_at.isoformat(),
        "finished_at": item.finished_at.isoformat() if item.finished_at else None,
        "duration_ms": item.duration_ms,
        "error": item.error,
    } for item in rows]}}


@router.websocket("/ws/clusters/{cluster_id}/pods/{namespace}/{pod}/exec")
async def pod_exec_websocket(
    websocket: WebSocket,
    cluster_id: int,
    namespace: str,
    pod: str,
    container: str | None = None,
    shell: str = "/bin/sh",
):
    """Authenticated, audited WebSocket proxy for Kubernetes Pod exec."""
    await websocket.accept()
    user = await authenticate_websocket_message(websocket)
    if user is None:
        await websocket.close(code=1008, reason="Unauthorized")
        return
    if shell not in {"/bin/sh", "/bin/bash", "sh", "bash"}:
        await websocket.close(code=1008, reason="Unsupported shell")
        return

    def load_cluster() -> tuple[K8sCluster | None, str | None]:
        with SessionLocal() as db:
            if not RBACService.check_permission(db, user.id, "k8s", "exec"):
                return None, "Forbidden"
            cluster = db.get(K8sCluster, cluster_id)
            if not cluster:
                return None, "Cluster not found"
            try:
                KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
            except Exception:  # authorization failures must not expose scope details on the socket
                return None, "Forbidden scope"
            db.expunge(cluster)
            return cluster, None

    cluster, denial = await run_sync_off_loop(load_cluster)
    if denial:
        await websocket.close(code=1008, reason=denial)
        return

    def authorized(db, current_user):
        if not RBACService.check_permission(db, current_user.id, "k8s", "exec"):
            return False
        if db.get(K8sCluster, cluster_id) is None:
            return False
        KubernetesAccessService.require_cluster(db, current_user, cluster_id, namespace=namespace)
        return True

    guard = WebSocketSessionGuard(user, authorized)

    session_public_id = uuid4().hex
    started_at = datetime.now(timezone.utc)
    client_address = _client_ip(websocket)
    created_record: dict[str, int] = {}

    def create_record() -> int:
        with SessionLocal() as db:
            record = KubernetesExecSession(
                session_id=session_public_id,
                cluster_id=cluster_id,
                namespace=namespace,
                pod=pod,
                container=container,
                shell=shell,
                user_id=user.id,
                username=user.username,
                client_ip=client_address,
                status="connecting",
                started_at=started_at,
            )
            db.add(record)
            db.commit()
            created_record["id"] = record.id
            return record.id

    try:
        record_id = await run_sync_off_loop(create_record)
    except BaseException:
        # Cancellation waits for the worker's commit. If it completed, close
        # the newly created audit row instead of leaving it "connecting".
        try:
            if "id" in created_record:
                def close_pending_record() -> None:
                    with SessionLocal() as db:
                        session = db.get(KubernetesExecSession, created_record["id"])
                        if session:
                            session.status = "failed"
                            session.error = "Session setup interrupted"
                            session.ended_at = datetime.now(timezone.utc)
                            session.duration_seconds = max(0, int((session.ended_at - started_at).total_seconds()))
                            db.commit()

                await run_sync_off_loop(close_pending_record)
        except Exception:
            logger.exception("Failed to close interrupted Pod Exec audit record")
        finally:
            try:
                await websocket.close()
            except RuntimeError:
                pass
        raise

    def update_record(status: str, *, error: str | None = None, ended_at: datetime | None = None) -> None:
        with SessionLocal() as db:
            session = db.get(KubernetesExecSession, record_id)
            if session is None:
                return
            session.status = status
            if ended_at is not None:
                session.error = error
                session.ended_at = ended_at
                session.duration_seconds = max(0, int((ended_at - started_at).total_seconds()))
            db.commit()

    query: list[tuple[str, str]] = [
        ("command", shell),
        ("stdin", "true"),
        ("stdout", "true"),
        ("stderr", "true"),
        ("tty", "true"),
    ]
    if container:
        query.append(("container", container))
    base = cluster.api_server.rstrip("/")
    websocket_base = "wss://" + base.removeprefix("https://") if base.startswith("https://") else "ws://" + base.removeprefix("http://")
    upstream_url = f"{websocket_base}/api/v1/namespaces/{namespace}/pods/{pod}/exec?{urlencode(query)}"
    command_buffer = ""
    failure: str | None = None

    async def write_command(command: str) -> None:
        command = command.strip()[:4096]
        if not command:
            return
        def save_command() -> None:
            with SessionLocal() as db:
                db.add(KubernetesExecCommand(exec_session_id=record_id, command=command))
                db.commit()

        await run_sync_off_loop(save_command)

    try:
        await guard.check_async(force=True)
        headers = K8sService._k8s_headers(cluster)
        async with websockets.connect(
            upstream_url,
            additional_headers=headers,
            subprotocols=[
                "v5.channel.k8s.io",
                "v4.channel.k8s.io",
                "v3.channel.k8s.io",
                "v2.channel.k8s.io",
                "channel.k8s.io",
            ],
            ssl=_websocket_ssl(cluster) if upstream_url.startswith("wss://") else None,
            proxy=None,
            compression=None,
            open_timeout=15,
            close_timeout=5,
            max_size=4 * 1024 * 1024,
        ) as upstream:
            await guard.check_async(force=True)
            await run_sync_off_loop(update_record, "active")
            await websocket.send_json({"type": "connected", "session_id": session_public_id})

            async def upstream_to_browser() -> None:
                async for frame in upstream:
                    await guard.check_async()
                    payload = frame.encode() if isinstance(frame, str) else frame
                    if not payload:
                        continue
                    channel = payload[0]
                    text = payload[1:].decode("utf-8", errors="replace")
                    if channel in {1, 2}:
                        await websocket.send_json({"type": "output", "data": text, "stream": "stdout" if channel == 1 else "stderr"})
                    elif channel == 3:
                        await websocket.send_json({"type": "error", "message": text})

            async def browser_to_upstream() -> None:
                nonlocal command_buffer
                while True:
                    raw = await websocket.receive_text()
                    await guard.check_async(force=True)
                    try:
                        message = json.loads(raw)
                    except json.JSONDecodeError:
                        message = {"type": "input", "data": raw}
                    message_type = message.get("type")
                    if message_type == "input":
                        value = str(message.get("data") or "")
                        for character in value:
                            if character in {"\r", "\n"}:
                                await write_command(command_buffer)
                                command_buffer = ""
                            elif character in {"\b", "\x7f"}:
                                command_buffer = command_buffer[:-1]
                            elif character >= " " and character != "\x7f":
                                command_buffer += character
                        await upstream.send(bytes([0]) + value.encode())
                    elif message_type == "resize":
                        resize = json.dumps({
                            "Width": max(20, min(int(message.get("cols", 120)), 300)),
                            "Height": max(10, min(int(message.get("rows", 40)), 120)),
                        })
                        await upstream.send(bytes([4]) + resize.encode())
                    elif message_type == "heartbeat":
                        await websocket.send_json({"type": "pong"})

            await run_websocket_session(
                upstream_to_browser(), browser_to_upstream(), guard.monitor(),
            )
    except AuthError:
        failure = "Session authorization revoked"
        await websocket.close(code=1008, reason=failure)
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        failure = str(exc)[:1000]
        try:
            await websocket.send_json({"type": "error", "message": f"Pod Exec连接失败: {failure}"})
        except Exception:  # noqa: BLE001
            pass
    finally:
        ended_at = datetime.now(timezone.utc)
        try:
            await run_sync_off_loop(
                update_record, "failed" if failure else "closed",
                error=failure, ended_at=ended_at,
            )
        finally:
            try:
                await websocket.close()
            except RuntimeError:
                pass


@router.get("/exec-sessions", summary="Kubernetes Pod Exec审计")
def list_exec_sessions(
    cluster_id: int | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "exec_audit")),
):
    query = select(KubernetesExecSession)
    if cluster_id:
        query = query.where(KubernetesExecSession.cluster_id == cluster_id)
    scope_filter = KubernetesAccessService.sql_scope_filter(
        db, user, KubernetesExecSession.cluster_id, KubernetesExecSession.namespace
    )
    if scope_filter is not None:
        query = query.where(scope_filter)
    sessions = db.scalars(query.order_by(KubernetesExecSession.started_at.desc()).limit(limit)).all()
    return {"code": 0, "message": "ok", "data": {"items": [
        {
            "session_id": item.session_id,
            "cluster_id": item.cluster_id,
            "namespace": item.namespace,
            "pod": item.pod,
            "container": item.container,
            "shell": item.shell,
            "username": item.username,
            "client_ip": item.client_ip,
            "status": item.status,
            "started_at": item.started_at.isoformat(),
            "ended_at": item.ended_at.isoformat() if item.ended_at else None,
            "duration_seconds": item.duration_seconds,
        }
        for item in sessions
    ]}}


@router.get("/exec-sessions/{session_id}", summary="Kubernetes Pod Exec审计详情")
def get_exec_session(
    session_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "exec_audit")),
):
    session = db.scalar(select(KubernetesExecSession).where(KubernetesExecSession.session_id == session_id))
    if session is None:
        raise AppException("Exec审计会话不存在", status_code=404)
    KubernetesAccessService.require_cluster(
        db, user, session.cluster_id, namespace=session.namespace
    )
    commands = db.scalars(
        select(KubernetesExecCommand)
        .where(KubernetesExecCommand.exec_session_id == session.id)
        .order_by(KubernetesExecCommand.executed_at, KubernetesExecCommand.id)
    ).all()
    return {"code": 0, "message": "ok", "data": {
        "session_id": session.session_id,
        "cluster_id": session.cluster_id,
        "namespace": session.namespace,
        "pod": session.pod,
        "container": session.container,
        "shell": session.shell,
        "username": session.username,
        "client_ip": session.client_ip,
        "status": session.status,
        "started_at": session.started_at.isoformat(),
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "duration_seconds": session.duration_seconds,
        "error": session.error,
        "commands": [{
            "command": item.command,
            "executed_at": item.executed_at.isoformat(),
        } for item in commands],
    }}


@router.post("/clusters/{cluster_id}/discovery", summary="立即执行Kubernetes资源发现")
async def run_discovery(
    cluster_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "sync")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, cluster_scoped=True)
    run = await KubernetesDiscoveryService.run(
        db,
        cluster,
        trigger="manual",
        initiated_by=user.id,
        timeout_seconds=cluster.discovery_timeout_seconds,
    )
    results = KubernetesDiscoveryService.resource_results(db, [run.id]).get(run.id, [])
    record_audit_change(
        request,
        entity="kubernetes_discovery_run",
        entity_id=run.id,
        before=None,
        after=_audit_discovery_run_snapshot(run),
    )
    return {"code": 0, "message": "资源发现完成", "data": _discovery_data(run, results)}


@router.get("/clusters/{cluster_id}/discovery-runs", summary="Kubernetes资源发现历史")
def list_discovery_runs(
    cluster_id: int,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, cluster_scoped=True)
    runs = KubernetesDiscoveryService.list_runs(db, cluster_id, limit)
    grouped = KubernetesDiscoveryService.resource_results(db, [run.id for run in runs])
    return {"code": 0, "message": "ok", "data": {
        "items": [_discovery_data(run, grouped.get(run.id, [])) for run in runs]
    }}


@router.get("/clusters/{cluster_id}/discovery-runs/{run_id}/changes", summary="Kubernetes资源发现变更明细")
def list_discovery_changes(
    cluster_id: int,
    run_id: int,
    resource_key: str | None = Query(None, max_length=64),
    change_type: str | None = Query(None, max_length=32),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, cluster_scoped=True)
    run = db.get(KubernetesDiscoveryRun, run_id)
    if run is None or run.cluster_id != cluster_id:
        raise AppException("资源发现记录不存在", status_code=404)
    if resource_key and resource_key not in RESOURCE_DEFINITIONS:
        raise AppException("不支持的Kubernetes资源类型", status_code=422)
    if change_type and change_type not in {"added", "updated", "removed", "failed", "unsupported"}:
        raise AppException("不支持的变更类型", status_code=422)
    rows, total = KubernetesDiscoveryService.list_changes(
        db,
        run_id,
        resource_key=resource_key,
        change_type=change_type,
        limit=limit,
        offset=offset,
    )
    return {"code": 0, "message": "ok", "data": {
        "items": [{
            "id": item.id,
            "resource_key": item.resource_key,
            "change_type": item.change_type,
            "uid": item.resource_uid,
            "namespace": item.namespace,
            "name": item.name,
            "previous_resource_version": item.previous_resource_version,
            "current_resource_version": item.current_resource_version,
            "error_category": item.error_category,
            "error_message": item.error_message,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        } for item in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }}


@router.post("/clusters/{cluster_id}/events/collect", summary="立即采集Kubernetes Events历史")
async def collect_event_history(
    cluster_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "sync")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, cluster_scoped=True)
    result = await KubernetesEventService.collect(db, cluster)
    record_audit_change(
        request,
        entity="kubernetes_event_collection",
        entity_id=cluster_id,
        before=None,
        after=_audit_event_collection_snapshot(cluster_id, result),
    )
    return {"code": 0, "message": "Events采集完成", "data": result}


@router.get("/clusters/{cluster_id}/events/history", summary="查询Kubernetes Events历史")
def list_event_history(
    cluster_id: int,
    hours: int = Query(24),
    namespace: str | None = Query(None, max_length=253),
    event_type: str | None = Query(None, alias="type", max_length=32),
    keyword: str | None = Query(None, max_length=256),
    regarding_uid: str | None = Query(None, max_length=128),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    _cluster(db, cluster_id)
    scope = KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    if hours not in {24, 168}:
        raise AppException("hours仅支持24或168", status_code=422)
    result = KubernetesEventService.history(
        db,
        cluster_id,
        hours=hours,
        namespace=namespace,
        event_type=event_type,
        keyword=keyword,
        regarding_uid=regarding_uid,
        allowed_namespaces=None if scope["all_namespaces"] or namespace else set(scope["namespaces"]),
        limit=limit,
        offset=offset,
    )
    return {"code": 0, "message": "ok", "data": result}


def _cluster_overview_target(
    cluster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
) -> tuple[K8sCluster, dict[str, Any]]:
    cluster = _cluster(db, cluster_id)
    scope = KubernetesAccessService.require_cluster(db, user, cluster_id)
    db.expunge(cluster)
    return cluster, scope


@router.get("/clusters/{cluster_id}/overview", summary="Kubernetes集群实时概览")
async def cluster_overview(
    target: tuple[K8sCluster, dict[str, Any]] = Depends(_cluster_overview_target),
):
    cluster, scope = target

    def count(page: dict[str, Any]) -> int | None:
        remaining = page.get("remaining_item_count")
        if isinstance(remaining, int):
            return len(page["items"]) + remaining
        return None if page.get("continue_token") else len(page["items"])

    async with KubernetesGateway(cluster) as gateway:
        if scope["all_namespaces"]:
            version, nodes, namespaces, pods = await asyncio.gather(
                gateway.version(),
                gateway.list_resources("nodes", limit=1),
                gateway.list_resources("namespaces", limit=1),
                gateway.list_resources("pods", limit=1),
            )
        else:
            version = await gateway.version()
            pod_pages = await asyncio.gather(*(
                gateway.list_resources("pods", namespace=item, limit=1)
                for item in scope["namespaces"]
            ))
            nodes = {"items": [], "continue_token": None, "remaining_item_count": None, "observed_at": datetime.now(timezone.utc).isoformat()}
            namespaces = {"items": [{}] * len(scope["namespaces"]), "continue_token": None, "remaining_item_count": None}
            pods = {"items": [], "continue_token": None, "remaining_item_count": sum(count(page) or 0 for page in pod_pages)}

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "cluster_id": cluster.id,
            "name": cluster.name,
            "provider": cluster.cluster_type,
            "version": version,
            "status": "active",
            "counts": {
                "nodes": count(nodes) if scope["all_namespaces"] else None,
                "namespaces": count(namespaces),
                "pods": count(pods),
            },
            "source": "live",
            "observed_at": nodes["observed_at"],
            "access_scope": scope,
        },
    }


def _fleet_overview_targets(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
) -> list[tuple[K8sCluster, dict[str, Any]]]:
    """Resolve authorization in FastAPI's sync worker before live probes."""
    inventory_only = user.role == SITE_VIEWER and user.is_active
    scopes = KubernetesAccessService.scopes_for_user(db, user)
    stmt = select(K8sCluster).order_by(K8sCluster.name, K8sCluster.id)
    if scopes is not None and not inventory_only:
        stmt = stmt.where(K8sCluster.id.in_(scopes))
    clusters = list(db.execute(stmt).scalars().all())
    targets = []
    for cluster in clusters:
        scope = (
            {"allowed": True, "all_namespaces": True, "namespaces": []}
            if scopes is None else scopes.get(cluster.id, {"allowed": False, "all_namespaces": False, "namespaces": []})
        )
        if inventory_only:
            scope = {**scope, "inventory_only": True}
        if scope["allowed"] or inventory_only:
            # The async live probes must not use a request-scoped Session.
            db.expunge(cluster)
            targets.append((cluster, scope))
    return targets


@router.get("/overview", summary="Kubernetes多集群实时态势")
async def fleet_overview(
    targets: list[tuple[K8sCluster, dict[str, Any]]] = Depends(_fleet_overview_targets),
):
    """Return a permission-scoped, bounded live snapshot of every cluster."""
    semaphore = asyncio.Semaphore(4)

    def count(page: dict[str, Any]) -> int | None:
        remaining = page.get("remaining_item_count")
        if isinstance(remaining, int):
            return len(page.get("items") or []) + remaining
        return None if page.get("continue_token") else len(page.get("items") or [])

    async def snapshot(cluster: K8sCluster, scope: dict[str, Any]) -> dict[str, Any]:
        base = {
            "cluster_id": cluster.id,
            "name": cluster.name,
            "provider": cluster.cluster_type,
            "configured_status": cluster.status,
            "last_sync_at": cluster.last_sync_at.isoformat() if cluster.last_sync_at else None,
            "access_scope": scope,
        }
        if cluster.status not in {"active", "online", "healthy"}:
            return {
                **base,
                "health": "disabled",
                "version": None,
                "counts": {},
                "error": "集群当前未启用实时连接",
                "observed_at": datetime.now(timezone.utc).isoformat(),
            }
        try:
            async with semaphore:
                async with KubernetesGateway(cluster) as gateway:
                    if scope["all_namespaces"] or scope.get("inventory_only"):
                        keys = ["nodes", "namespaces", "pods", "deployments", "statefulsets", "daemonsets", "services", "ingresses", "persistentvolumeclaims"]
                        results = await asyncio.gather(
                            gateway.version(),
                            *(gateway.list_resources(key, limit=1) for key in keys),
                        )
                        version = results[0]
                        pages = results[1:]
                        counts = {key: count(page) for key, page in zip(keys, pages)}
                        observed_at = pages[0].get("observed_at") or datetime.now(timezone.utc).isoformat()
                    else:
                        version = await gateway.version()
                        pod_pages = await asyncio.gather(*(
                            gateway.list_resources("pods", namespace=namespace, limit=1)
                            for namespace in scope["namespaces"]
                        )) if scope["namespaces"] else []
                        counts = {
                            "nodes": None,
                            "namespaces": len(scope["namespaces"]),
                            "pods": sum(count(page) or 0 for page in pod_pages),
                        }
                        observed_at = datetime.now(timezone.utc).isoformat()
            return {
                **base,
                "health": "healthy",
                "version": version,
                "counts": counts,
                "error": None,
                "observed_at": observed_at,
            }
        except Exception as exc:  # noqa: BLE001 - one cluster must not blank the fleet
            logger.warning("Kubernetes fleet probe failed cluster=%s: %s", cluster.id, exc)
            return {
                **base,
                "health": "unavailable",
                "version": None,
                "counts": {},
                "error": "集群状态暂不可用" if scope.get("inventory_only") else str(exc),
                "observed_at": datetime.now(timezone.utc).isoformat(),
            }

    items = await asyncio.gather(*(snapshot(cluster, scope) for cluster, scope in targets))
    totals: dict[str, int] = {}
    for key in ["nodes", "namespaces", "pods", "deployments", "statefulsets", "daemonsets", "services", "ingresses", "persistentvolumeclaims"]:
        values = [item.get("counts", {}).get(key) for item in items]
        known = [value for value in values if isinstance(value, int)]
        totals[key] = sum(known)
    health = {
        "total": len(items),
        "healthy": sum(item["health"] == "healthy" for item in items),
        "unavailable": sum(item["health"] == "unavailable" for item in items),
        "disabled": sum(item["health"] == "disabled" for item in items),
    }
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "health": health,
            "totals": totals,
            "items": items,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "source": "live",
        },
    }


@router.get("/clusters/{cluster_id}/helm/releases", summary="实时查询Helm Releases")
async def list_helm_releases_live(
    cluster_id: int,
    namespace: str | None = Query(None, max_length=253),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    cluster = _cluster(db, cluster_id)
    scope = KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    if not namespace and not scope["all_namespaces"]:
        raise AppException("请选择授权的Namespace", status_code=422, details={"authorized_namespaces": scope["namespaces"]})
    if HelmRunner.binary():
        result = await HelmRunner.list_releases(cluster, namespace=namespace)
        result["observed_at"] = datetime.now(timezone.utc).isoformat()
        result["runner_version"] = await HelmRunner.version()
    else:
        async with KubernetesGateway(cluster) as gateway:
            result = await gateway.helm_releases(namespace=namespace)
    return {"code": 0, "message": "ok", "data": result}


@router.get("/clusters/{cluster_id}/helm/releases/{namespace}/{name}/history", summary="实时查询Helm Release历史")
async def helm_release_history_live(
    cluster_id: int,
    namespace: str,
    name: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    if HelmRunner.binary():
        result = {
            "items": await HelmRunner.history(cluster, namespace, name),
            "source": "live",
            "management_available": True,
        }
    else:
        async with KubernetesGateway(cluster) as gateway:
            result = await gateway.helm_releases(namespace=namespace, release_name=name)
    return {"code": 0, "message": "ok", "data": result}


@router.get("/clusters/{cluster_id}/helm/releases/{namespace}/{name}/values", summary="受控读取Helm Values")
async def helm_release_values(
    cluster_id: int,
    namespace: str,
    name: str,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "secret_reveal")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    values = await HelmRunner.values(cluster, namespace, name)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    response.headers["Pragma"] = "no-cache"
    import yaml
    return {"code": 0, "message": "ok", "data": {
        "values": values,
        "yaml": yaml.safe_dump(values, allow_unicode=True, sort_keys=False),
    }}


@router.get("/clusters/{cluster_id}/helm/operations", summary="Helm操作审计")
def list_helm_operations(
    cluster_id: int,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id)
    query = select(KubernetesHelmOperation).where(KubernetesHelmOperation.cluster_id == cluster_id)
    scope_filter = KubernetesAccessService.sql_scope_filter(
        db, user, KubernetesHelmOperation.cluster_id, KubernetesHelmOperation.namespace
    )
    if scope_filter is not None:
        query = query.where(scope_filter)
    items = db.scalars(query.order_by(KubernetesHelmOperation.started_at.desc()).limit(limit)).all()
    return {"code": 0, "message": "ok", "data": {"items": [KubernetesHelmService.serialize(item) for item in items]}}


@router.post("/clusters/{cluster_id}/helm/releases", summary="安装Helm Release")
async def install_helm_release(
    cluster_id: int,
    body: HelmReleaseInstallRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=body.namespace)
    record = await KubernetesHelmService.execute(
        db,
        cluster_id=cluster_id,
        namespace=body.namespace,
        release_name=body.release_name,
        action="install",
        chart=body.chart,
        chart_version=body.version,
        values=body.values,
        dry_run=body.dry_run,
        user=user,
        client_ip=_request_ip(request),
        command=["helm", "install", body.release_name, body.chart, "--namespace", body.namespace]
        + (["--repo", body.repository_url] if body.repository_url else [])
        + (["--disable-openapi-validation"] if body.disable_openapi_validation else [])
        + ["--values", "<redacted>"],
        operation=lambda: HelmRunner.install(cluster, body),
    )
    record_audit_change(
        request,
        entity="kubernetes_helm_operation",
        entity_id=record.id,
        before=None,
        after=_audit_helm_operation_snapshot(record),
    )
    return {"code": 0, "message": "Dry Run通过" if body.dry_run else "Helm Release安装成功", "data": KubernetesHelmService.serialize(record)}


@router.put("/clusters/{cluster_id}/helm/releases/{namespace}/{name}", summary="升级Helm Release")
async def upgrade_helm_release(
    cluster_id: int,
    namespace: str,
    name: str,
    body: HelmReleaseUpgradeRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    record = await KubernetesHelmService.execute(
        db,
        cluster_id=cluster_id,
        namespace=namespace,
        release_name=name,
        action="upgrade",
        chart=body.chart,
        chart_version=body.version,
        values=body.values,
        dry_run=body.dry_run,
        user=user,
        client_ip=_request_ip(request),
        command=["helm", "upgrade", name, body.chart, "--namespace", namespace]
        + (["--repo", body.repository_url] if body.repository_url else [])
        + (["--disable-openapi-validation"] if body.disable_openapi_validation else [])
        + (["--no-hooks"] if body.skip_hooks else [])
        + ["--values", "<redacted>"],
        operation=lambda: HelmRunner.upgrade(cluster, namespace, name, body),
    )
    record_audit_change(
        request,
        entity="kubernetes_helm_operation",
        entity_id=record.id,
        before=None,
        after=_audit_helm_operation_snapshot(record),
    )
    return {"code": 0, "message": "Dry Run通过" if body.dry_run else "Helm Release升级成功", "data": KubernetesHelmService.serialize(record)}


@router.post("/clusters/{cluster_id}/helm/releases/{namespace}/{name}/rollback", summary="回滚Helm Release")
async def rollback_helm_release(
    cluster_id: int,
    namespace: str,
    name: str,
    body: HelmReleaseRollbackRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    record = await KubernetesHelmService.execute(
        db,
        cluster_id=cluster_id,
        namespace=namespace,
        release_name=name,
        action="rollback",
        revision=body.revision,
        dry_run=body.dry_run,
        user=user,
        client_ip=_request_ip(request),
        command=["helm", "rollback", name, body.revision, "--namespace", namespace],
        operation=lambda: HelmRunner.rollback(cluster, namespace, name, body),
    )
    record_audit_change(
        request,
        entity="kubernetes_helm_operation",
        entity_id=record.id,
        before=None,
        after=_audit_helm_operation_snapshot(record),
    )
    return {"code": 0, "message": "Dry Run通过" if body.dry_run else "Helm Release回滚成功", "data": KubernetesHelmService.serialize(record)}


@router.delete("/clusters/{cluster_id}/helm/releases/{namespace}/{name}", summary="卸载Helm Release")
async def uninstall_helm_release(
    cluster_id: int,
    namespace: str,
    name: str,
    body: HelmReleaseUninstallRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    record = await KubernetesHelmService.execute(
        db,
        cluster_id=cluster_id,
        namespace=namespace,
        release_name=name,
        action="uninstall",
        user=user,
        client_ip=_request_ip(request),
        command=["helm", "uninstall", name, "--namespace", namespace, "--keep-history" if body.keep_history else ""],
        operation=lambda: HelmRunner.uninstall(cluster, namespace, name, body),
    )
    record_audit_change(
        request,
        entity="kubernetes_helm_operation",
        entity_id=record.id,
        before=None,
        after=_audit_helm_operation_snapshot(record),
    )
    return {"code": 0, "message": "Helm Release卸载成功", "data": KubernetesHelmService.serialize(record)}


@router.get("/clusters/{cluster_id}/resources/{resource_key}", summary="实时查询Kubernetes资源")
async def list_resources(
    cluster_id: int,
    resource_key: str,
    namespace: str | None = Query(None, max_length=253),
    limit: int = Query(100, ge=1, le=500),
    continue_token: str | None = Query(None, max_length=4096),
    keyword: str | None = Query(None, max_length=256),
    status: str | None = Query(None, max_length=128),
    sort_by: str | None = Query(None, min_length=1, max_length=64, pattern=r"^[a-z_][a-z0-9_]*$"),
    sort_order: str = Query("asc", pattern=r"^(asc|desc)$"),
    label_selector: str | None = Query(None, max_length=1024),
    field_selector: str | None = Query(None, max_length=1024),
    include_metrics: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    cluster = _cluster(db, cluster_id)
    scope = _require_resource_scope(db, user, cluster_id, resource_key, namespace=namespace)
    async with KubernetesGateway(cluster) as gateway:
        if resource_key == "namespaces" and not scope["all_namespaces"]:
            details = await asyncio.gather(*(
                gateway.get_resource("namespaces", item) for item in scope["namespaces"]
            ))
            items = [item["summary"] for item in details]
            if keyword:
                items = [item for item in items if keyword.casefold() in (item.get("name") or "").casefold()]
            if status:
                items = [item for item in items if status.casefold() == str(item.get("status") or "").casefold()]
            if sort_by:
                populated = [item for item in items if item.get(sort_by) is not None]
                missing = [item for item in items if item.get(sort_by) is None]
                populated.sort(
                    key=lambda item: str(item.get(sort_by)).casefold(),
                    reverse=sort_order == "desc",
                )
                items = populated + missing
            result = {
                "items": items[:limit],
                "continue_token": None,
                "resource_version": None,
                "remaining_item_count": max(0, len(items) - limit),
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "source": "live",
                "stale": False,
            }
        else:
            result = await gateway.list_resources(
                resource_key,
                namespace=namespace,
                limit=limit,
                continue_token=continue_token,
                keyword=keyword,
                status=status,
                sort_by=sort_by,
                sort_order=sort_order,
                label_selector=label_selector,
                field_selector=field_selector,
            )
        if resource_key in {"nodes", "pods"} and include_metrics:
            metrics = await gateway.resource_metrics(resource_key, namespace=namespace)
            for item in result["items"]:
                key = item["name"] if resource_key == "nodes" else f"{item.get('namespace') or 'default'}/{item['name']}"
                usage = metrics["items"].get(key)
                if usage and resource_key == "nodes":
                    cpu_capacity = item.get("allocatable_cpu_millicores")
                    memory_capacity = item.get("allocatable_memory_bytes")
                    usage["cpu_percent"] = (
                        round(usage["cpu_millicores"] / cpu_capacity * 100, 2)
                        if usage.get("cpu_millicores") is not None and cpu_capacity else None
                    )
                    usage["memory_percent"] = (
                        round(usage["memory_bytes"] / memory_capacity * 100, 2)
                        if usage.get("memory_bytes") is not None and memory_capacity else None
                    )
                item["usage"] = usage
            result["metrics"] = {key: value for key, value in metrics.items() if key != "items"}
    return {"code": 0, "message": "ok", "data": result}


@router.post(
    "/clusters/{cluster_id}/resources/{resource_key}/exports",
    status_code=202,
    summary="创建Kubernetes资源全量CSV导出任务",
)
def create_resource_export(
    cluster_id: int,
    resource_key: str,
    body: KubernetesExportRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    _cluster(db, cluster_id)
    _require_resource_scope(db, user, cluster_id, resource_key, namespace=body.namespace)
    task, created = KubernetesExportService.enqueue(
        db,
        cluster_id=cluster_id,
        resource_key=resource_key,
        created_by=user.id,
        **body.model_dump(),
    )
    if created:
        record_audit_change(
            request,
            entity="kubernetes_export_task",
            entity_id=task.id,
            before=None,
            after=_audit_export_task_snapshot(task),
        )
    return {
        "code": 0,
        "message": "导出任务已创建" if created else "相同导出任务正在执行",
        "data": KubernetesExportService.serialize(task),
    }


@router.get("/exports", summary="查询Kubernetes资源导出任务")
def list_resource_exports(
    cluster_id: int | None = Query(None, ge=1),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    conditions = []
    if cluster_id is not None:
        conditions.append(KubernetesExportTask.cluster_id == cluster_id)
    if user.role != "admin":
        conditions.append(KubernetesExportTask.created_by == user.id)
        accessible = KubernetesAccessService.accessible_cluster_ids(db, user)
        conditions.append(
            KubernetesExportTask.cluster_id.in_(accessible) if accessible else KubernetesExportTask.id < 0
        )
    rows = list(db.scalars(
        select(KubernetesExportTask)
        .where(*conditions)
        .order_by(KubernetesExportTask.id.desc())
        .limit(limit)
    ).all())
    return {"code": 0, "message": "ok", "data": {
        "items": [KubernetesExportService.serialize(item) for item in rows]
    }}


@router.get("/exports/{task_no}", summary="查询Kubernetes资源导出任务状态")
def get_resource_export(
    task_no: str,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    task = _export_task(db, user, task_no)
    response.headers["Cache-Control"] = "no-store"
    return {"code": 0, "message": "ok", "data": KubernetesExportService.serialize(task)}


@router.delete("/exports/{task_no}", status_code=202, summary="取消Kubernetes资源导出任务")
def cancel_resource_export(
    task_no: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    task = _export_task(db, user, task_no)
    before = _audit_export_task_snapshot(task)
    task = KubernetesExportService.cancel(db, task, cancelled_by=user.id)
    record_audit_change(
        request,
        entity="kubernetes_export_task",
        entity_id=task.id,
        before=before,
        after=_audit_export_task_snapshot(task),
    )
    return {
        "code": 0,
        "message": "取消请求已提交" if task.status == "cancelling" else "导出任务已取消",
        "data": KubernetesExportService.serialize(task),
    }


@router.post("/exports/{task_no}/retry", status_code=202, summary="重试Kubernetes资源导出任务")
def retry_resource_export(
    task_no: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    source = _export_task(db, user, task_no)
    task, created = KubernetesExportService.retry(db, source, created_by=user.id)
    if created:
        record_audit_change(
            request,
            entity="kubernetes_export_task",
            entity_id=task.id,
            before=None,
            after=_audit_export_task_snapshot(task),
        )
    return {
        "code": 0,
        "message": "重试任务已创建" if created else "相同导出任务正在执行",
        "data": KubernetesExportService.serialize(task),
    }


@router.get("/exports/{task_no}/download", summary="下载Kubernetes资源全量CSV")
def download_resource_export(
    task_no: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    task = _export_task(db, user, task_no)
    now = datetime.now(timezone.utc)
    expires_at = task.expires_at
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at and expires_at <= now:
        raise AppException("导出文件已过期", status_code=410)
    path = KubernetesExportService.file_path(task)
    return FileResponse(
        path,
        media_type="text/csv; charset=utf-8",
        filename=f"{task.resource_key}-{task.task_no}.csv",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "X-InfraControlHub-Content-SHA256": task.file_sha256 or "",
        },
    )


@router.get("/clusters/{cluster_id}/watch/{resource_key}", summary="Kubernetes资源实时Watch流")
async def watch_resources(
    request: Request,
    cluster_id: int,
    resource_key: str,
    namespace: str | None = Query(None, max_length=253),
    resource_version: str | None = Query(None, max_length=128),
    label_selector: str | None = Query(None, max_length=1024),
    field_selector: str | None = Query(None, max_length=1024),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    cluster = _cluster(db, cluster_id)
    _require_resource_scope(db, user, cluster_id, resource_key, namespace=namespace)
    db.expunge(cluster)

    async def events():
        yield "event: ready\ndata: {\"source\":\"kubernetes-watch\"}\n\n"
        try:
            async with KubernetesGateway(cluster, timeout=310) as gateway:
                async for event in gateway.watch_resources(
                    resource_key,
                    namespace=namespace,
                    resource_version=resource_version,
                    label_selector=label_selector,
                    field_selector=field_selector,
                ):
                    if await request.is_disconnected():
                        break
                    event_id = event.get("resource_version") or ""
                    yield f"id: {event_id}\nevent: resource\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as exc:  # noqa: BLE001 - stream errors are delivered without breaking the envelope
            logger.exception(
                "Kubernetes watch stream failed (cluster_id=%s resource=%s namespace=%s)",
                cluster_id,
                resource_key,
                namespace or "*",
            )
            message = exc.message if isinstance(exc, AppException) else "Kubernetes Watch连接中断"
            payload = json.dumps({"type": "ERROR", "message": message[:500]}, ensure_ascii=False)
            yield f"event: error\ndata: {payload}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/clusters/{cluster_id}/resources/{resource_key}/{name}/related",
    summary="Kubernetes资源实时关联关系",
)
async def get_related_resources(
    cluster_id: int,
    resource_key: str,
    name: str,
    namespace: str | None = Query(None, max_length=253),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    cluster = _cluster(db, cluster_id)
    _require_resource_scope(db, user, cluster_id, resource_key, namespace=namespace, resource_name=name)
    async with KubernetesGateway(cluster) as gateway:
        result = await gateway.related_resources(resource_key, name, namespace=namespace)
    return {"code": 0, "message": "ok", "data": result}


@router.get(
    "/clusters/{cluster_id}/resources/{resource_key}/{name}",
    summary="Kubernetes资源实时详情与YAML",
)
async def get_resource(
    cluster_id: int,
    resource_key: str,
    name: str,
    namespace: str | None = Query(None, max_length=253),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "read")),
):
    cluster = _cluster(db, cluster_id)
    _require_resource_scope(db, user, cluster_id, resource_key, namespace=namespace, resource_name=name)
    async with KubernetesGateway(cluster) as gateway:
        result = await gateway.get_resource(
            resource_key,
            name,
            namespace=namespace,
            reveal_secret=False,
        )
    return {"code": 0, "message": "ok", "data": result}


@router.post(
    "/clusters/{cluster_id}/secrets/{namespace}/{name}/reveal",
    summary="受控查看Secret内容",
)
async def reveal_secret(
    cluster_id: int,
    namespace: str,
    name: str,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "secret_reveal")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    async with KubernetesGateway(cluster) as gateway:
        result = await gateway.get_resource("secrets", name, namespace=namespace, reveal_secret=True)
    # Secret data is intentionally returned only to the specifically
    # authorized caller. The immutable operation audit proves that a reveal
    # occurred, but must not become a second disclosure channel for its name,
    # Namespace, keys or values.
    record_audit_change(
        request,
        entity="kubernetes_secret_reveal",
        entity_id=cluster_id,
        before=None,
        after={"cluster_id": cluster_id, "resource_key": "secrets", "revealed": True},
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    response.headers["Pragma"] = "no-cache"
    return {"code": 0, "message": "ok", "data": result}


@router.post("/clusters/{cluster_id}/resources/{resource_key}", summary="创建Kubernetes资源")
async def create_resource(
    cluster_id: int,
    resource_key: str,
    body: KubernetesManifestRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    cluster = _cluster(db, cluster_id)
    try:
        manifest = body.parsed_manifest()
    except ValueError as exc:
        raise AppException(str(exc), status_code=422) from exc
    target_namespace = body.namespace or (manifest.get("metadata") or {}).get("namespace")
    if resource_key == "namespaces":
        KubernetesAccessService.require_cluster(db, user, cluster_id, cluster_scoped=True)
    else:
        _require_resource_scope(db, user, cluster_id, resource_key, namespace=target_namespace)
    async with KubernetesGateway(cluster) as gateway:
        result = await gateway.create_resource(
            resource_key,
            manifest,
            namespace=body.namespace,
            dry_run=body.dry_run,
        )
    summary = result.get("summary") or {}
    record_audit_change(
        request,
        entity="kubernetes_resource",
        entity_id=summary.get("uid") or f"{cluster_id}:{resource_key}:{target_namespace or ''}:{summary.get('name') or ''}",
        before=None,
        after=_audit_kubernetes_resource_snapshot(
            cluster_id=cluster_id,
            resource_key=resource_key,
            namespace=summary.get("namespace") or target_namespace,
            name=summary.get("name") or (manifest.get("metadata") or {}).get("name") or "<unnamed>",
            action="create",
            dry_run=body.dry_run,
            resource_version=summary.get("resource_version"),
            payload_sha256=_json_sha256(manifest),
        ),
    )
    return {"code": 0, "message": "校验通过" if body.dry_run else "创建成功", "data": result}


@router.patch(
    "/clusters/{cluster_id}/resources/{resource_key}/{name}",
    summary="修改Kubernetes资源",
)
async def patch_resource(
    cluster_id: int,
    resource_key: str,
    name: str,
    request: Request,
    body: KubernetesPatchRequest,
    namespace: str | None = Query(None, max_length=253),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    try:
        patch = dict(body.parsed_patch())
    except ValueError as exc:
        raise AppException(str(exc), status_code=422) from exc
    if body.resource_version:
        metadata = dict(patch.get("metadata") or {})
        metadata["resourceVersion"] = body.resource_version
        patch["metadata"] = metadata
    cluster = _cluster(db, cluster_id)
    _require_resource_scope(db, user, cluster_id, resource_key, namespace=namespace, resource_name=name)
    async with KubernetesGateway(cluster) as gateway:
        result = await gateway.patch_resource(
            resource_key,
            name,
            patch,
            namespace=namespace,
            dry_run=body.dry_run,
        )
    summary = result.get("summary") or {}
    payload_sha256 = _json_sha256(patch)
    record_audit_change(
        request,
        entity="kubernetes_resource",
        entity_id=summary.get("uid") or f"{cluster_id}:{resource_key}:{namespace or ''}:{name}",
        before=_audit_kubernetes_resource_snapshot(
            cluster_id=cluster_id,
            resource_key=resource_key,
            namespace=namespace,
            name=name,
            action="patch_requested",
            dry_run=body.dry_run,
            resource_version=body.resource_version,
            payload_sha256=payload_sha256,
        ),
        after=_audit_kubernetes_resource_snapshot(
            cluster_id=cluster_id,
            resource_key=resource_key,
            namespace=summary.get("namespace") or namespace,
            name=summary.get("name") or name,
            action="patch",
            dry_run=body.dry_run,
            resource_version=summary.get("resource_version"),
            payload_sha256=payload_sha256,
        ),
    )
    return {"code": 0, "message": "校验通过" if body.dry_run else "更新成功", "data": result}


@router.delete(
    "/clusters/{cluster_id}/resources/{resource_key}/{name}",
    summary="删除Kubernetes资源",
)
async def delete_resource(
    cluster_id: int,
    resource_key: str,
    name: str,
    request: Request,
    body: KubernetesDeleteRequest | None = None,
    namespace: str | None = Query(None, max_length=253),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    body = body or KubernetesDeleteRequest()
    if resource_key == "namespaces" and name in {"default", "kube-system", "kube-public", "kube-node-lease"}:
        raise AppException("系统Namespace受保护，不能删除", status_code=403)
    cluster = _cluster(db, cluster_id)
    _require_resource_scope(db, user, cluster_id, resource_key, namespace=namespace, resource_name=name)
    async with KubernetesGateway(cluster) as gateway:
        result = await gateway.delete_resource(
            resource_key,
            name,
            namespace=namespace,
            uid=body.uid,
            propagation_policy=body.propagation_policy,
            grace_period_seconds=body.grace_period_seconds,
            dry_run=body.dry_run,
        )
    before = _audit_kubernetes_resource_snapshot(
        cluster_id=cluster_id,
        resource_key=resource_key,
        namespace=namespace,
        name=name,
        action="delete_requested",
        dry_run=body.dry_run,
        propagation_policy=body.propagation_policy,
        grace_period_seconds=body.grace_period_seconds,
    )
    record_audit_change(
        request,
        entity="kubernetes_resource",
        entity_id=f"{cluster_id}:{resource_key}:{namespace or ''}:{name}",
        before=before,
        after={**before, "action": "delete", "deletion_requested": True},
    )
    return {"code": 0, "message": "校验通过" if body.dry_run else "删除请求已提交", "data": result}


@router.post(
    "/clusters/{cluster_id}/workloads/{resource_key}/{namespace}/{name}/scale",
    summary="Kubernetes工作负载扩缩容",
)
async def scale_workload(
    cluster_id: int,
    resource_key: str,
    namespace: str,
    name: str,
    body: KubernetesScaleRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    async with KubernetesGateway(cluster) as gateway:
        result = await gateway.scale_workload(resource_key, namespace, name, body.replicas)
    record_audit_change(
        request,
        entity="kubernetes_resource",
        entity_id=f"{cluster_id}:{resource_key}:{namespace}:{name}",
        before=None,
        after=_audit_kubernetes_resource_snapshot(
            cluster_id=cluster_id,
            resource_key=resource_key,
            namespace=namespace,
            name=name,
            action="scale",
            dry_run=False,
            replicas=body.replicas,
        ),
    )
    return {"code": 0, "message": "扩缩容请求已提交", "data": result}


@router.post(
    "/clusters/{cluster_id}/workloads/{resource_key}/{namespace}/{name}/restart",
    summary="Kubernetes工作负载滚动重启",
)
async def restart_workload(
    cluster_id: int,
    resource_key: str,
    namespace: str,
    name: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "manage")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    async with KubernetesGateway(cluster) as gateway:
        result = await gateway.restart_workload(resource_key, namespace, name)
    record_audit_change(
        request,
        entity="kubernetes_resource",
        entity_id=f"{cluster_id}:{resource_key}:{namespace}:{name}",
        before=None,
        after=_audit_kubernetes_resource_snapshot(
            cluster_id=cluster_id,
            resource_key=resource_key,
            namespace=namespace,
            name=name,
            action="restart",
            dry_run=False,
        ),
    )
    return {"code": 0, "message": "滚动重启请求已提交", "data": result}


@router.get(
    "/clusters/{cluster_id}/pods/{namespace}/{pod}/logs",
    summary="读取Pod日志",
)
async def pod_logs(
    cluster_id: int,
    namespace: str,
    pod: str,
    container: str | None = Query(None, max_length=253),
    tail_lines: int = Query(500, ge=1, le=5000),
    since_seconds: int | None = Query(None, ge=1, le=604800),
    previous: bool = Query(False),
    timestamps: bool = Query(True),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "logs")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    async with KubernetesGateway(cluster) as gateway:
        content = await gateway.pod_logs(
            namespace,
            pod,
            container=container,
            tail_lines=tail_lines,
            since_seconds=since_seconds,
            previous=previous,
            timestamps=timestamps,
        )
    return {"code": 0, "message": "ok", "data": {"content": content, "truncated": False}}


@router.get(
    "/clusters/{cluster_id}/pods/{namespace}/{pod}/logs/stream",
    summary="实时跟随Pod日志",
)
async def stream_pod_logs(
    request: Request,
    cluster_id: int,
    namespace: str,
    pod: str,
    container: str | None = Query(None, max_length=253),
    tail_lines: int = Query(500, ge=1, le=5000),
    since_seconds: int | None = Query(None, ge=1, le=604800),
    since_time: str | None = Query(None, max_length=64),
    timeout_seconds: int = Query(1700, ge=30, le=1800),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "logs")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    db.expunge(cluster)
    reconnect_cursor = since_time or request.headers.get("last-event-id")

    async def events():
        yield "event: ready\ndata: {\"source\":\"kubernetes-pod-log\"}\n\n"
        try:
            async with KubernetesGateway(cluster, timeout=timeout_seconds + 15) as gateway:
                async for line in gateway.pod_log_stream(
                    namespace,
                    pod,
                    container=container,
                    tail_lines=tail_lines,
                    since_seconds=since_seconds,
                    since_time=reconnect_cursor,
                    timeout_seconds=timeout_seconds,
                ):
                    if await request.is_disconnected():
                        break
                    if line is None:
                        yield ": keep-alive\n\n"
                        continue
                    timestamp = line.split(" ", 1)[0] if line else ""
                    payload = json.dumps({"line": line, "timestamp": timestamp}, ensure_ascii=False)
                    yield f"id: {timestamp}\nevent: log\ndata: {payload}\n\n"
            yield "event: end\ndata: {\"reason\":\"upstream_closed\"}\n\n"
        except Exception as exc:  # noqa: BLE001 - deliver safe stream error event
            logger.exception(
                "Kubernetes Pod log stream failed (cluster_id=%s namespace=%s pod=%s)",
                cluster_id,
                namespace,
                pod,
            )
            message = exc.message if isinstance(exc, AppException) else "Pod日志流连接中断"
            payload = json.dumps({"message": message[:500]}, ensure_ascii=False)
            yield f"event: error\ndata: {payload}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/clusters/{cluster_id}/pods/{namespace}/{pod}/logs/download",
    summary="下载Pod日志",
)
async def download_pod_logs(
    cluster_id: int,
    namespace: str,
    pod: str,
    container: str | None = Query(None, max_length=253),
    tail_lines: int = Query(5000, ge=1, le=20000),
    since_seconds: int | None = Query(None, ge=1, le=604800),
    previous: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("k8s", "logs")),
):
    cluster = _cluster(db, cluster_id)
    KubernetesAccessService.require_cluster(db, user, cluster_id, namespace=namespace)
    async with KubernetesGateway(cluster) as gateway:
        content = await gateway.pod_logs(
            namespace,
            pod,
            container=container,
            tail_lines=tail_lines,
            since_seconds=since_seconds,
            previous=previous,
            timestamps=True,
            max_bytes=10 * 1024 * 1024,
        )
    return Response(
        content=content,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="pod-logs.txt"',
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )
