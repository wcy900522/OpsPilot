"""Kubernetes cluster management API endpoints."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.k8s_resource import (
    ArgoCDApplicationCreate,
    ClusterHelmInstall,
    HelmReleaseCreate,
    K8sClusterCreate,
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

k8s_router = APIRouter(prefix="/k8s-clusters", tags=["K8s集群管理"])
helm_router = APIRouter(prefix="/helm-releases", tags=["Helm发布管理"])
argocd_router = APIRouter(prefix="/argocd-apps", tags=["ArgoCD管理"])
argocd_compat_router = APIRouter(prefix="/argocd-applications", tags=["ArgoCD管理"])


# Kubernetes Cluster Endpoints
@k8s_router.get("/", summary="K8s集群列表")
async def list_clusters(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    environment_id: int | None = Query(None),
):
    """Get list of Kubernetes clusters."""
    clusters, total = K8sService.list_clusters(
        db, skip=skip, limit=limit, environment_id=environment_id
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
                    "status": c.status,
                    "environment_id": c.environment_id,
                    "cloud_account_id": c.cloud_account_id,
                    "last_sync_at": c.last_sync_at.isoformat() if c.last_sync_at else None,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                }
                for c in clusters
            ],
        },
    }


@k8s_router.post("/", summary="创建K8s集群")
async def create_cluster(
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
            cluster_type=body.cluster_type,
            ca_cert=body.ca_cert,
            namespace_filter=body.namespace_filter,
            environment_id=body.environment_id,
            cloud_account_id=body.cloud_account_id,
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


@k8s_router.get("/{cluster_id}", summary="K8s集群详情")
async def get_cluster(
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
            "status": cluster.status,
            "environment_id": cluster.environment_id,
            "cloud_account_id": cluster.cloud_account_id,
            "namespace_filter": cluster.namespace_filter,
            "last_sync_at": cluster.last_sync_at.isoformat() if cluster.last_sync_at else None,
            "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
            "updated_at": cluster.updated_at.isoformat() if cluster.updated_at else None,
        },
    }


@k8s_router.put("/{cluster_id}", summary="更新K8s集群")
async def update_cluster(
    cluster_id: int,
    body: K8sClusterUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update Kubernetes cluster."""
    try:
        data = body.model_dump(exclude_unset=True)
        if "api_server" in data and data["api_server"] is not None:
            data["api_server"] = str(data["api_server"])
        cluster = K8sService.update_cluster(db, cluster_id, **data)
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
async def delete_cluster(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete Kubernetes cluster."""
    try:
        K8sService.delete_cluster(db, cluster_id)
        return {"code": 0, "message": "删除成功"}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.post("/{cluster_id}/sync", summary="同步集群状态")
async def sync_cluster(
    cluster_id: int,
    body: K8sClusterSync | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Synchronize resources from the real Kubernetes API server."""
    try:
        if body and body.status != "unknown":
            cluster = K8sService.sync_cluster_status(db, cluster_id, body.status)
            return {
                "code": 0,
                "message": "同步成功",
                "data": {"id": cluster.id, "status": cluster.status},
            }
        result = await K8sService.sync_cluster_resources(db, cluster_id)
        cluster = K8sService.get_cluster(db, cluster_id)
        return {
            "code": 0,
            "message": "同步成功",
            "data": {"id": cluster.id, "status": cluster.status, **result},
        }
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.post("/{cluster_id}/test-connection", summary="测试K8s集群连接")
async def test_cluster_connection(
    cluster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Test the real Kubernetes API server."""
    cluster = K8sService.get_cluster(db, cluster_id)
    if not cluster:
        raise AppException("集群不存在", status_code=404)
    result = await K8sService.test_connection(cluster)
    cluster = K8sService.sync_cluster_status(db, cluster_id, result["status"])
    return {
        "code": 0,
        "message": "连接成功",
        "data": {"id": cluster.id, "status": cluster.status, "version": result.get("version")},
    }


@k8s_router.get("/{cluster_id}/workloads", summary="Workload列表")
async def list_workloads(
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
async def list_namespaces(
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
async def create_namespace(
    cluster_id: int,
    body: K8sNamespaceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create or update a persisted Namespace record."""
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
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
async def delete_namespace(
    cluster_id: int,
    namespace: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a persisted Namespace record."""
    if not K8sService.get_cluster(db, cluster_id):
        raise AppException("集群不存在", status_code=404)
    K8sService.delete_namespace(db, cluster_id, namespace)
    return {"code": 0, "message": "删除成功", "data": {"name": namespace}}


@k8s_router.get("/{cluster_id}/services", summary="Service列表")
async def list_services(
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
async def create_service(
    cluster_id: int,
    body: K8sServiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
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
    return {"code": 0, "message": "创建成功", "data": {"id": service.id, "name": service.name}}


@k8s_router.delete("/{cluster_id}/services/{service_name}", summary="删除Service")
async def delete_service(
    cluster_id: int,
    service_name: str,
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
    K8sService.delete_service_resource(db, service.id)
    return {"code": 0, "message": "删除成功", "data": {"name": service_name}}


@k8s_router.get("/{cluster_id}/ingresses", summary="Ingress列表")
async def list_ingresses(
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
async def create_ingress(
    cluster_id: int,
    body: K8sIngressCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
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
    return {"code": 0, "message": "创建成功", "data": {"id": ingress.id, "name": ingress.name}}


@k8s_router.delete("/{cluster_id}/ingresses/{ingress_name}", summary="删除Ingress")
async def delete_ingress(
    cluster_id: int,
    ingress_name: str,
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
    K8sService.delete_ingress_resource(db, ingress.id)
    return {"code": 0, "message": "删除成功", "data": {"name": ingress_name}}


@k8s_router.get("/{cluster_id}/helm-releases", summary="集群Helm发布列表")
async def list_cluster_helm_releases(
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
async def install_helm_release(
    cluster_id: int,
    body: ClusterHelmInstall,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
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
        return {"code": 0, "message": "安装成功", "data": {"id": release.id}}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@k8s_router.get("/{cluster_id}/argocd-applications", summary="集群ArgoCD应用列表")
async def list_cluster_argocd_apps(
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
async def create_cluster_argocd_app(
    cluster_id: int,
    body: ArgoCDApplicationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        app = K8sService.create_argocd_app(
            db=db,
            name=body.name,
            repo_url=body.repoUrl or body.repo_url,
            target_revision=body.target_revision or "HEAD",
            sync_policy=body.sync_policy or {"path": body.path, "destination": body.destination},
            cluster_id=cluster_id,
            raw_data=body.raw_data,
        )
        return {"code": 0, "message": "创建成功", "data": {"id": app.id, "name": app.name}}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


# Deployment Endpoints
@k8s_router.get("/{cluster_id}/deployments", summary="部署列表")
async def list_deployments(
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
async def create_deployment(
    cluster_id: int,
    body: K8sDeploymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new deployment."""
    try:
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
async def get_deployment(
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
async def update_deployment(
    cluster_id: int,
    deployment_id: int,
    body: K8sDeploymentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update deployment."""
    try:
        deployment = K8sService.get_deployment(db, deployment_id)
        if not deployment or deployment.cluster_id != cluster_id:
            raise AppException("部署不存在", status_code=404)

        deployment = K8sService.update_deployment(db, deployment_id, **body.model_dump(exclude_unset=True))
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
async def delete_deployment(
    cluster_id: int,
    deployment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete deployment."""
    try:
        deployment = K8sService.get_deployment(db, deployment_id)
        if not deployment or deployment.cluster_id != cluster_id:
            raise AppException("部署不存在", status_code=404)

        K8sService.delete_deployment(db, deployment_id)
        return {"code": 0, "message": "删除成功"}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


# Helm Release Endpoints
@helm_router.get("/", summary="Helm发布列表")
async def list_helm_releases(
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
async def create_helm_release(
    body: HelmReleaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new Helm release."""
    try:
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
async def get_helm_release(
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
async def delete_helm_release(
    release_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete Helm release."""
    try:
        K8sService.delete_helm_release(db, release_id)
        return {"code": 0, "message": "删除成功"}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)


@helm_router.post("/{release_id}/rollback", summary="回滚Helm发布")
async def rollback_helm_release(
    release_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a Helm release as deployed after a rollback request."""
    release = K8sService.get_helm_release(db, release_id)
    if not release:
        raise AppException("Helm发布不存在", status_code=404)
    release.status = "deployed"
    db.commit()
    return {
        "code": 0,
        "message": "回滚成功",
        "data": {"id": release.id, "status": release.status},
    }


# ArgoCD Application Endpoints
@argocd_router.get("/", summary="ArgoCD应用列表")
async def list_argocd_apps(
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
async def create_argocd_app(
    body: ArgoCDApplicationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new ArgoCD application."""
    try:
        app = K8sService.create_argocd_app(
            db=db,
            name=body.name,
            repo_url=body.repo_url or body.repoUrl,
            target_revision=body.target_revision,
            sync_policy=body.sync_policy,
            cluster_id=body.cluster_id,
            raw_data=body.raw_data,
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
async def sync_argocd_app_by_name(
    app_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Frontend compatibility endpoint for ArgoCD sync by application name."""
    apps, _ = K8sService.list_argocd_apps(db, skip=0, limit=1000)
    app = next((item for item in apps if item.name == app_name), None)
    if not app:
        raise AppException("ArgoCD应用不存在", status_code=404)
    app.sync_status = "Synced"
    app.health_status = "Healthy"
    db.commit()
    return {
        "code": 0,
        "message": "同步已启动",
        "data": {"id": app.id, "name": app.name},
    }


@argocd_router.post("/{app_name}/rollback", summary="回滚ArgoCD应用")
@argocd_compat_router.post("/{app_name}/rollback", summary="回滚ArgoCD应用")
async def rollback_argocd_app_by_name(
    app_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Frontend compatibility endpoint for ArgoCD rollback by application name."""
    apps, _ = K8sService.list_argocd_apps(db, skip=0, limit=1000)
    app = next((item for item in apps if item.name == app_name), None)
    if not app:
        raise AppException("ArgoCD应用不存在", status_code=404)
    app.sync_status = "OutOfSync"
    db.commit()
    return {
        "code": 0,
        "message": "回滚已启动",
        "data": {"id": app.id, "name": app.name},
    }


@argocd_router.get("/{app_id}", summary="ArgoCD应用详情")
async def get_argocd_app(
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
async def delete_argocd_app(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete ArgoCD application."""
    try:
        K8sService.delete_argocd_app(db, app_id)
        return {"code": 0, "message": "删除成功"}
    except AppException as e:
        raise e
    except Exception as e:
        raise AppException(str(e), status_code=400)
