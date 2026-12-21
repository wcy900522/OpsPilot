"""Top-level API router aggregating every feature router."""
from __future__ import annotations

from fastapi import APIRouter

from app.api import (
    accounts,
    knowledge,
    auth,
    dashboard,
    resources,
    sync_tasks,
    system,
    users,
    applications,
    rbac,
    cicd_and_release,
    k8s_management,
    operations,
    shared_ssh,
    server_management,
    windows_management,
    terminal,
    file_manager,
    audit,
    sessions_replay,
    session_recording_api,
    permissions,
    statistics,
    monitoring,
    ssl_certificates,
    log_center,
    automation,
    cloud_resource_center,
    cloud_product_catalog,
    finops,
    kubernetes_center,
)

api_router = APIRouter()

# Existing routes
api_router.include_router(auth.router)
api_router.include_router(accounts.router)
api_router.include_router(resources.router)
api_router.include_router(sync_tasks.router)
api_router.include_router(dashboard.router)
api_router.include_router(users.router)
api_router.include_router(system.router)

# New V3.0 routes
api_router.include_router(applications.router)
api_router.include_router(rbac.router)
api_router.include_router(rbac.permissions_router)
api_router.include_router(cicd_and_release.ci_router)
api_router.include_router(cicd_and_release.pipeline_router)
api_router.include_router(cicd_and_release.release_router)

# K8s management routes
api_router.include_router(k8s_management.k8s_router)
api_router.include_router(k8s_management.helm_router)
api_router.include_router(k8s_management.argocd_router)
api_router.include_router(k8s_management.argocd_compat_router)
api_router.include_router(kubernetes_center.router)

# Operations center routes
api_router.include_router(server_management.router)  # New unified server management
api_router.include_router(operations.router)
api_router.include_router(shared_ssh.router)
api_router.include_router(windows_management.router)
api_router.include_router(terminal.router)
api_router.include_router(file_manager.router)
api_router.include_router(audit.router)
api_router.include_router(sessions_replay.router)
api_router.include_router(session_recording_api.router)
api_router.include_router(permissions.router)
api_router.include_router(statistics.router)
api_router.include_router(monitoring.router)
api_router.include_router(ssl_certificates.router)
api_router.include_router(log_center.router)
api_router.include_router(automation.router)
api_router.include_router(cloud_resource_center.router)
api_router.include_router(cloud_product_catalog.router)
api_router.include_router(finops.router)

api_router.include_router(knowledge.router)
