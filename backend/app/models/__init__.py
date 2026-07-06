"""ORM models package.

Importing this package imports every model so that ``Base.metadata`` is fully
populated (needed for ``create_all`` and Alembic autogenerate).
"""
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.operation_log import OperationLog
from app.models.system_dictionary import SystemDictionary
from app.models.sync_task import SyncTask
from app.models.user import User
from app.models.application import Application
from app.models.environment import Environment
from app.models.application_resource import ApplicationResource
from app.models.application_audit import ApplicationAuditLog
from app.models.application_monitoring import ApplicationMonitoringIntegration
from app.models.role import Role
from app.models.permission import Permission
from app.models.ci_platform import CIPlatform, Pipeline
from app.models.pipeline_build import PipelineBuild
from app.models.release_process import ReleaseStrategy, ReleaseProcess
from app.models.release_history import ReleaseHistory
from app.models.k8s import (
    K8sCluster,
    K8sDeployment,
    K8sNamespace,
    K8sServiceResource,
    K8sIngressResource,
    ArgoCDApplication,
)
from app.models.audit_and_change import ResourceChange, AuditLog
from app.models.risk_center import RiskAsset, RiskAssessment, RiskHistory
from app.models.app_topology import ApplicationTopology, ApplicationTopologyEdge
from app.models.helm_management import HelmRepository, HelmChart, HelmRelease as HelmReleaseModel
from app.models.argocd_management import ArgoCDApp, ArgoCDSync, ArgoCDSource
from app.models.log_center import LogEntry, LogAggregate
from app.models.release_stats import ReleaseMetrics, ReleaseStats, ReleaseTopStats
from app.models.operations import (
    OpsHostCredential,
    OpsSession,
    OpsCommandLog,
    OpsLoginLog,
    OpsSessionRecord,
    OpsFileAuditLog,
    OpsResourceGrant,
)

__all__ = [
    # Existing models
    "User",
    "CloudAccount",
    "CloudResource",
    "SyncTask",
    "OperationLog",
    "SystemDictionary",
    # Application management
    "Application",
    "Environment",
    "ApplicationResource",
    "ApplicationAuditLog",
    "ApplicationMonitoringIntegration",
    "ApplicationTopology",
    "ApplicationTopologyEdge",
    # RBAC
    "Role",
    "Permission",
    # CI/CD
    "CIPlatform",
    "Pipeline",
    "PipelineBuild",
    # Release management
    "ReleaseStrategy",
    "ReleaseProcess",
    "ReleaseHistory",
    # Kubernetes
    "K8sCluster",
    "K8sDeployment",
    "K8sNamespace",
    "K8sServiceResource",
    "K8sIngressResource",
    "HelmRelease",
    "ArgoCDApplication",
    # Audit and change tracking
    "ResourceChange",
    "AuditLog",
    # Operations Center
    "OpsHostCredential",
    "OpsSession",
    "OpsCommandLog",
    "OpsLoginLog",
    "OpsSessionRecord",
    "OpsFileAuditLog",
    "OpsResourceGrant",
]
