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
from app.models.ssl_certificate import SslCertificate
from app.models.application import Application
from app.models.environment import Environment
from app.models.application_resource import ApplicationResource, ApplicationRuntimeBinding
from app.models.application_audit import ApplicationAuditLog
from app.models.application_monitoring import ApplicationMonitoringIntegration
from app.models.role import Role
from app.models.permission import Permission
from app.models.ci_platform import CIPlatform, Pipeline
from app.models.pipeline_build import PipelineBuild
from app.models.release_process import ReleaseStrategy, ReleaseProcess
from app.models.strategy_management import StrategyRule, StrategyHistory
from app.models.release_history import ReleaseHistory
from app.models.k8s import (
    K8sCluster,
    K8sDeployment,
    K8sNamespace,
    K8sServiceResource,
    K8sIngressResource,
    ArgoCDApplication,
    KubernetesCredentialAudit,
)
from app.models.kubernetes_discovery import (
    KubernetesDiscoveryChange,
    KubernetesDiscoveryResourceResult,
    KubernetesDiscoveryRun,
    KubernetesResourceInventoryState,
)
from app.models.kubernetes_exec import KubernetesExecSession, KubernetesExecCommand
from app.models.kubernetes_event import KubernetesEventRecord
from app.models.kubernetes_access import KubernetesAccessGrant
from app.models.kubernetes_helm import KubernetesHelmOperation
from app.models.kubernetes_argocd import KubernetesArgoCDOperation, KubernetesArgoCDServer
from app.models.kubernetes_export import KubernetesExportTask
from app.models.audit_and_change import ResourceChange, AuditLog
from app.models.risk_center import RiskAsset, RiskAssessment, RiskHistory
from app.models.app_topology import ApplicationTopology, ApplicationTopologyEdge
from app.models.helm_management import HelmRepository, HelmChart, HelmRelease as HelmReleaseModel
from app.models.argocd_management import ArgoCDApp, ArgoCDSync, ArgoCDSource
from app.models.log_center import (
    LogEntry,
    LogAggregate,
    LogProviderConfig,
    LogSourceConfig,
    LogArchive,
    LogFavorite,
    LogHistory,
    LogSavedQuery,
    LogAlert,
    LogStatistics,
)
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
from app.models.monitoring import (
    MonitorDatasource,
    MonitorTarget,
    MonitorMetric,
    MonitorDashboard,
    MonitorDashboardWidget,
    MonitorAlert,
    MonitorAlertRule,
    MonitorNotification,
    MonitorSla,
    MonitorHistory,
    MonitorAnnotation,
    MonitorTag,
)
from app.models.automation import (
    AutomationScript,
    AutomationJob,
    AutomationSchedule,
    AutomationExecution,
    AutomationLog,
    AutomationTemplate,
    AutomationPolicy,
    AutomationPermission,
    AutomationStatistics,
)
from app.models.cloud_resource_center import (
    CloudProviderRegistry,
    CloudRegion,
    CloudResourceOperation,
    CloudResourceTask,
    CloudResourceSnapshot,
    CloudResourceImage,
    CloudResourceMonitor,
    CloudResourceTag,
    CloudResourceCost,
    CloudRequestLog,
    CloudResourceHistory,
    CloudResourceDriftFact,
    CloudResourceDriftObservation,
)
from app.models.finops import (
    ApplicationComponent,
    ApplicationResourceBinding,
    ApplicationResourceRequirement,
    BusinessSystem,
    CostAllocationRule,
    CloudBillSnapshot,
    CloudCostLineItem,
    FinOpsAllocationRun,
    FinOpsAllocationResult,
    FinOpsTask,
    FinOpsBudget,
    FinOpsBusinessMetric,
    FinOpsRecommendation,
    FinOpsAuditLog,
)
from app.models.platform_health import PlatformHealthSnapshot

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
    "ApplicationRuntimeBinding",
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
    "KubernetesCredentialAudit",
    "KubernetesEventRecord",
    "KubernetesDiscoveryRun",
    "KubernetesDiscoveryResourceResult",
    "KubernetesResourceInventoryState",
    "KubernetesDiscoveryChange",
    "KubernetesAccessGrant",
    "KubernetesHelmOperation",
    "KubernetesArgoCDServer",
    "KubernetesArgoCDOperation",
    "KubernetesExportTask",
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
    # Log Center
    "LogEntry",
    "LogAggregate",
    "LogProviderConfig",
    "LogSourceConfig",
    "LogArchive",
    "LogFavorite",
    "LogHistory",
    "LogSavedQuery",
    "LogAlert",
    "LogStatistics",
    # Monitoring Center
    "MonitorDatasource",
    "MonitorTarget",
    "MonitorMetric",
    "MonitorDashboard",
    "MonitorDashboardWidget",
    "MonitorAlert",
    "MonitorAlertRule",
    "MonitorNotification",
    "MonitorSla",
    "MonitorHistory",
    "MonitorAnnotation",
    "MonitorTag",
    # Automation Center
    "AutomationScript",
    "AutomationJob",
    "AutomationSchedule",
    "AutomationExecution",
    "AutomationLog",
    "AutomationTemplate",
    "AutomationPolicy",
    "AutomationPermission",
    "AutomationStatistics",
    # Cloud Resource Center
    "CloudProviderRegistry",
    "CloudRegion",
    "CloudResourceOperation",
    "CloudResourceTask",
    "CloudResourceSnapshot",
    "CloudResourceImage",
    "CloudResourceMonitor",
    "CloudResourceTag",
    "CloudResourceCost",
    "CloudRequestLog",
    "CloudResourceHistory",
    "CloudResourceDriftFact",
    "CloudResourceDriftObservation",
    # FinOps and business ownership
    "BusinessSystem",
    "ApplicationComponent",
    "ApplicationResourceRequirement",
    "ApplicationResourceBinding",
    "CostAllocationRule",
    "CloudBillSnapshot",
    "CloudCostLineItem",
    "FinOpsAllocationRun",
    "FinOpsAllocationResult",
    "FinOpsTask",
    "FinOpsBudget",
    "FinOpsBusinessMetric",
    "FinOpsRecommendation",
    "FinOpsAuditLog",
    "PlatformHealthSnapshot",
]

from app.models.resource_type_catalog import CloudResourceTypeCatalog

from app.models.cloud_product_catalog import (
    CloudCatalogProduct, CloudCatalogPublication, CloudCatalogRelease, CloudCatalogResourceType,
)

from app.models.knowledge import (
    KnowledgeSpace, KnowledgeSpaceMember, KnowledgeFolder, KnowledgeDocument, KnowledgeDraft,
    KnowledgeReview, KnowledgeDocumentVersion, KnowledgeAttachment, KnowledgeVersionAttachment, KnowledgeTag,
    KnowledgeDocumentTag, KnowledgeRelation, KnowledgeTemplate, KnowledgeFavorite, KnowledgeVisit,
    KnowledgeSearchPosting,
)
