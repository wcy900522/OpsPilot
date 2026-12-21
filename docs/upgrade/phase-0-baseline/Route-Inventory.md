# 当前路由 · 165 条记录 / 163 个地址

静态解析 router/index.ts；权限仅列本层，不代表最终授权或实测可访问。

| 路由 | 名称 | 视图或重定向 | 权限 | 角色 | 隐藏 |
| --- | --- | --- | --- | --- | --- |
| /change-password | 'ChangePassword' | () => import('@/views/ChangePassword.vue') |  |  | true |
| /login | 'Login' | Login |  |  | true |
| / |  | DefaultLayout |  |  | false |
| /dashboard | 'Dashboard' | Dashboard | ['dashboard:view'] |  | false |
| /cmdb |  |  |  |  | false |
| /cmdb/assets | 'Assets' | () => import('@/views/cmdb/Assets.vue') | ['cloud_resource:view'] |  | false |
| /cmdb/accounts | 'Accounts' | () => import('@/views/cmdb/Accounts.vue') | ['cloud_provider:manage'] |  | false |
| /cmdb/resources | 'Resources' | () => import('@/views/cmdb/Resources.vue') | ['cloud_resource:view'] |  | true |
| /cmdb/sync-tasks | 'SyncTasks' | () => import('@/views/cmdb/SyncTasks.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center |  | '/cloud-resource-center/overview' |  |  | false |
| /cloud-resource-center/overview | 'CloudResourceOverview' | () => import('@/views/cloud-resource-center/Overview.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/product-catalog | 'CloudProductCatalog' | () => import('@/views/cloud-resource-center/ProductCatalog.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/resources | 'CloudResources' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | true |
| /cloud-resource-center/ecs | 'CloudEcs' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/rds | 'CloudRds' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/redis | 'CloudRedis' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/oss | 'CloudOss' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/lb | 'CloudLb' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/vpc | 'CloudVpc' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/eip | 'CloudEip' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/dns | 'CloudDns' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/kubernetes | 'CloudKubernetes' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/domains | 'CloudDomains' | () => import('@/views/cloud-resource-center/Domains.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/security-groups | 'CloudSecurityGroups' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/disks | 'CloudDisks' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/snapshots | 'CloudSnapshots' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/images | 'CloudImages' | () => import('@/views/cloud-resource-center/Resources.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/tags | 'CloudTags' | () => import('@/views/cloud-resource-center/Tags.vue') | ['cloud_resource:tag'] |  | false |
| /cloud-resource-center/monitoring | 'CloudMonitoring' | '/monitoring/overview' | ['monitor:view'] |  | true |
| /cloud-resource-center/batch | 'CloudBatch' | (to) => ({ name: 'CloudEcs', query: { ...to.query, mode: 'batch' } }) | ['cloud_resource:batch'] |  | true |
| /cloud-resource-center/lifecycle | 'CloudLifecycle' | (to) => ({ name: 'CloudTasks', query: { ...to.query, view: 'lifecycle' } }) | ['cloud_task:manage'] |  | true |
| /cloud-resource-center/operations | 'CloudOperations' | () => import('@/views/cloud-resource-center/Operations.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/tasks | 'CloudTasks' | () => import('@/views/cloud-resource-center/Tasks.vue') | ['cloud_task:manage'] |  | false |
| /cloud-resource-center/costs | 'CloudCosts' | (to) => ({ name: 'FinOpsCostAnalysis', query: to.query }) | ['finops:cost_read'] |  | true |
| /cloud-resource-center/providers | 'CloudProviders' | () => import('@/views/cloud-resource-center/Providers.vue') | ['cloud_provider:manage'] |  | false |
| /cloud-resource-center/topology | 'CloudTopology' | () => import('@/views/cloud-resource-center/Topology.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/history | 'CloudHistory' | () => import('@/views/cloud-resource-center/History.vue') | ['cloud_resource:view'] |  | false |
| /cloud-resource-center/events | 'CloudEvents' | () => import('@/views/cloud-resource-center/Events.vue') | ['cloud_resource:view'] |  | false |
| /applications |  |  |  |  | false |
| /applications | 'Applications' | () => import('@/views/applications/ApplicationList.vue') | ['app:read'] |  | false |
| /applications/environments | 'Environments' | () => import('@/views/applications/Environments.vue') | ['app:read'] |  | false |
| /applications/topology | 'Topology' | () => import('@/views/applications/Topology.vue') | ['app:read'] |  | false |
| /applications/business-systems | 'BusinessSystems' | () => import('@/views/applications/BusinessSystems.vue') | ['app:read'] |  | false |
| /applications/architecture | 'ApplicationArchitecture' | () => import('@/views/applications/Architecture.vue') | ['app:read'] |  | false |
| /finops |  | '/finops/overview' |  |  | false |
| /finops/overview | 'FinOpsOverview' | () => import('@/views/finops/Overview.vue') | ['finops:overview'] |  | false |
| /finops/cost-analysis | 'FinOpsCostAnalysis' | () => import('@/views/finops/CostAnalysis.vue') | ['finops:cost_read'] |  | false |
| /finops/business-costs | 'FinOpsBusinessCosts' | () => import('@/views/finops/BusinessCosts.vue') | ['finops:cost_read'] |  | false |
| /finops/billing | 'FinOpsBilling' | () => import('@/views/finops/Billing.vue') | ['finops:cost_read'] |  | false |
| /finops/efficiency | 'FinOpsEfficiency' | () => import('@/views/finops/Efficiency.vue') | ['finops:recommendation_read'] |  | false |
| /finops/optimization | 'FinOpsOptimization' | () => import('@/views/finops/Optimization.vue') | ['finops:recommendation_read'] |  | false |
| /finops/governance | 'FinOpsGovernance' | () => import('@/views/finops/Governance.vue') | ['finops:governance_manage'] |  | false |
| /cicd |  |  |  |  | false |
| /cicd/platforms | 'CIPlatforms' | () => import('@/views/cicd/Platforms.vue') |  | ['admin', 'operator'] | false |
| /cicd/pipelines | 'Pipelines' | () => import('@/views/cicd/Pipelines.vue') |  |  | false |
| /cicd/releases | 'Releases' | () => import('@/views/cicd/Releases.vue') |  |  | false |
| /cicd/approvals | 'Approvals' | () => import('@/views/cicd/Approvals.vue') |  |  | false |
| /cicd/history | 'History' | (to) => ({ name: 'Releases', query: { ...to.query, view: to.query.view \|\| (to.query.status ? 'all' : 'finished') }, hash: to.hash }) |  |  | true |
| /cicd/rollback | 'Rollback' | () => import('@/views/cicd/Rollback.vue') |  |  | false |
| /cicd/statistics | 'Statistics' | () => import('@/views/cicd/Statistics.vue') |  |  | false |
| /kubernetes |  |  |  |  | false |
| /kubernetes/overview | 'K8sOverview' | () => import('@/views/kubernetes/KubernetesOverview.vue') | ['k8s:read'] |  | false |
| /kubernetes/clusters | 'Clusters' | () => import('@/views/kubernetes/Clusters.vue') | ['k8s:read'] |  | false |
| /kubernetes/nodes | 'K8sNodes' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/namespaces | 'Namespaces' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/workloads |  |  | ['k8s:read'] |  | false |
| /kubernetes/workloads |  | { name: 'K8sPods' } |  |  | true |
| /kubernetes/workloads/pods | 'K8sPods' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/workloads/deployments | 'K8sDeployments' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/workloads/statefulsets | 'K8sStatefulSets' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/workloads/daemonsets | 'K8sDaemonSets' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/workloads/replicasets | 'K8sReplicaSets' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/workloads/jobs | 'K8sJobs' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/workloads/cronjobs | 'K8sCronJobs' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/network |  |  | ['k8s:read'] |  | false |
| /kubernetes/network/services | 'K8sServices' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/network/endpoints | 'K8sEndpoints' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/network/endpointslices | 'K8sEndpointSlices' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/network/ingresses | 'K8sIngresses' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/network/networkpolicies | 'K8sNetworkPolicies' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/storage |  |  | ['k8s:read'] |  | false |
| /kubernetes/storage/persistentvolumes | 'K8sPVs' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/storage/persistentvolumeclaims | 'K8sPVCs' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/storage/storageclasses | 'K8sStorageClasses' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/configuration |  |  | ['k8s:read'] |  | false |
| /kubernetes/configuration/configmaps | 'K8sConfigMaps' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/configuration/secrets | 'K8sSecrets' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/helm | 'Helm' | () => import('@/views/kubernetes/KubernetesHelm.vue') | ['k8s:read'] |  | false |
| /kubernetes/argocd | 'ArgoCD' | () => import('@/views/kubernetes/KubernetesArgoCD.vue') | ['k8s:read'] |  | false |
| /kubernetes/events | 'K8sEvents' | () => import('@/views/kubernetes/KubernetesResourceExplorer.vue') | ['k8s:read'] |  | false |
| /kubernetes/discovery | 'K8sDiscovery' | () => import('@/views/kubernetes/KubernetesDiscovery.vue') | ['k8s:read'] |  | false |
| /kubernetes/access-grants | 'K8sAccessGrants' | () => import('@/views/kubernetes/KubernetesAccessGrants.vue') | ['k8s:scope_manage'] |  | false |
| /kubernetes/exec-audit | 'K8sExecAudit' | () => import('@/views/kubernetes/KubernetesExecAudit.vue') | ['k8s:exec_audit'] |  | false |
| /kubernetes/services |  | { name: 'K8sServices' } |  |  | true |
| /kubernetes/ingress |  | { name: 'K8sIngresses' } |  |  | true |
| /kubernetes/workloads-legacy |  | { name: 'K8sDeployments' } |  |  | true |
| /monitoring |  |  |  |  | false |
| /monitoring/overview | 'MonitoringOverview' | () => import('@/views/monitoring/Overview.vue') | ['monitor:view'] |  | false |
| /monitoring/hosts | 'MonitoringHosts' | () => import('@/views/monitoring/Objects.vue') | ['monitor:view'] |  | false |
| /monitoring/kubernetes | 'MonitoringKubernetes' | () => import('@/views/monitoring/Objects.vue') | ['monitor:view'] |  | false |
| /monitoring/applications | 'MonitoringApplications' | () => import('@/views/monitoring/Objects.vue') | ['monitor:view'] |  | false |
| /monitoring/databases | 'MonitoringDatabases' | () => import('@/views/monitoring/Targets.vue') | ['monitor:view'] |  | false |
| /monitoring/middleware | 'MonitoringMiddleware' | () => import('@/views/monitoring/Targets.vue') | ['monitor:view'] |  | false |
| /monitoring/custom | 'MonitoringCustom' | () => import('@/views/monitoring/Targets.vue') | ['monitor:view'] |  | false |
| /monitoring/certificates | 'MonitoringCertificates' | () => import('@/views/monitoring/Certificates.vue') | ['monitor:view'] |  | false |
| /monitoring/dashboards | 'MonitoringDashboards' | () => import('@/views/monitoring/Dashboards.vue') | ['dashboard:view'] |  | false |
| /monitoring/alerts | 'MonitoringAlerts' | () => import('@/views/monitoring/Alerts.vue') | ['alert:view'] |  | false |
| /monitoring/alert-rules | 'MonitoringAlertRules' | () => import('@/views/monitoring/AlertRules.vue') | ['alert:view'] |  | false |
| /monitoring/notifications | 'MonitoringNotifications' | () => import('@/views/monitoring/Notifications.vue') | ['notification:manage'] |  | false |
| /monitoring/sla | 'MonitoringSla' | () => import('@/views/monitoring/Sla.vue') | ['sla:view'] |  | false |
| /monitoring/settings | 'MonitoringSettings' | () => import('@/views/monitoring/Settings.vue') | ['monitor:edit'] |  | false |
| /log-center |  |  |  |  | false |
| /log-center/overview | 'LogOverview' | () => import('@/views/log-center/Overview.vue') | ['log:view'] | ['admin'] | false |
| /log-center/search | 'LogSearch' | () => import('@/views/log-center/Search.vue') | ['log:view'] | ['admin'] | false |
| /log-center/sources | 'LogSources' | () => import('@/views/log-center/Sources.vue') | ['log:view'] | ['admin'] | false |
| /log-center/linux | 'LinuxLogs' | to => ({ name: 'LogSources', query: { ...to.query, source_type: 'linux' }, hash: to.hash }) | ['log:view'] | ['admin'] | true |
| /log-center/windows | 'WindowsLogs' | to => ({ name: 'LogSources', query: { ...to.query, source_type: 'windows' }, hash: to.hash }) | ['log:view'] | ['admin'] | true |
| /log-center/kubernetes | 'KubernetesLogs' | to => ({ name: 'LogSources', query: { ...to.query, source_type: 'kubernetes' }, hash: to.hash }) | ['log:view'] | ['admin'] | true |
| /log-center/applications | 'ApplicationLogs' | to => ({ name: 'LogSources', query: { ...to.query, source_type: 'application' }, hash: to.hash }) | ['log:view'] | ['admin'] | true |
| /log-center/audit | 'UnifiedAuditLogs' | () => import('@/views/log-center/Audit.vue') | ['audit:read', 'ops:audit:read', 'ops:audit_read'] |  | false |
| /log-center/fulltext | 'LogFulltext' | (to) => ({ name: 'LogSearch', query: to.query }) | ['log:view'] | ['admin'] | true |
| /log-center/analysis | 'LogAnalysis' | to => ({ name: 'LogSearch', query: to.query, hash: to.hash }) | ['log:view'] | ['admin'] | true |
| /log-center/archives | 'LogArchives' | () => import('@/views/log-center/Archives.vue') | ['log_archive:manage'] |  | false |
| /log-center/settings | 'LogSettings' | () => import('@/views/log-center/Settings.vue') | ['log_provider:manage'] | ['admin'] | false |
| /automation |  |  |  |  | false |
| /automation/overview | 'AutomationOverview' | () => import('@/views/automation/Overview.vue') | ['automation:view'] |  | false |
| /automation/scripts | 'AutomationScripts' | () => import('@/views/automation/Scripts.vue') | ['automation_script:view'] |  | false |
| /automation/jobs | 'AutomationJobs' | () => import('@/views/automation/Jobs.vue') | ['automation_job:view'] |  | false |
| /automation/templates | 'AutomationTemplates' | () => import('@/views/automation/Templates.vue') | ['automation_template:view'] |  | false |
| /automation/schedules | 'AutomationSchedules' | () => import('@/views/automation/Schedules.vue') | ['automation_schedule:view'] |  | false |
| /automation/executions | 'AutomationExecutions' | () => import('@/views/automation/Executions.vue') | ['automation_execution:view'] |  | false |
| /automation/approvals | 'AutomationApprovals' | () => import('@/views/automation/Approvals.vue') | ['automation_approval:manage'] |  | false |
| /automation/playbooks | 'AutomationPlaybooks' | { path: '/automation/scripts', query: { type: 'ansible' } } |  |  | true |
| /automation/shell | 'AutomationShell' | { path: '/automation/scripts', query: { type: 'shell' } } |  |  | true |
| /automation/python | 'AutomationPython' | { path: '/automation/scripts', query: { type: 'python' } } |  |  | true |
| /automation/powershell | 'AutomationPowerShell' | { path: '/automation/scripts', query: { type: 'powershell' } } |  |  | true |
| /automation/repository | 'AutomationRepository' | { name: 'AutomationScripts' } |  |  | true |
| /automation/batch | 'AutomationBatch' | { path: '/automation/executions', query: { view: 'execute' } } |  |  | true |
| /automation/inspection | 'AutomationInspection' | { path: '/automation/templates', query: { type: 'inspection' } } |  |  | true |
| /automation/healing | 'AutomationHealing' | { path: '/automation/templates', query: { type: 'healing' } } |  |  | true |
| /automation/deploy | 'AutomationDeploy' | { path: '/automation/templates', query: { type: 'deploy' } } |  |  | true |
| /automation/history | 'AutomationHistory' | { path: '/automation/executions', query: { view: 'history' } } |  |  | true |
| /automation/logs | 'AutomationLogs' | { path: '/automation/executions', query: { view: 'logs' } } |  |  | true |
| /automation/statistics | 'AutomationStatistics' | { name: 'AutomationOverview' } |  |  | true |
| /operations |  |  |  |  | false |
| /operations/resources | 'OpsResources' | () => import('@/views/operations/ServerResources.vue') | ['ops:read'] |  | false |
| /operations/management | 'ServerManagement' | to => ({ name: 'OpsResources', query: to.query, hash: to.hash }) | ['ops:read'] |  | true |
| /operations/files | 'OpsFiles' | () => import('@/views/operations/FileManager.vue') | ['ops:file_manage'] |  | false |
| /operations/ssh-terminal | 'OpsSshTerminal' | () => import('@/views/operations/SshTerminal.vue') | ['ops:terminal_connect'] |  | true |
| /operations/command-audit | 'OpsCommandAudit' | () => import('@/views/operations/CommandAudit.vue') | ['ops:audit_read'] |  | false |
| /operations/login-audit | 'OpsLoginAudit' | () => import('@/views/operations/LoginAudit.vue') | ['ops:audit_read'] |  | false |
| /operations/sessions | 'OpsSessions' | () => import('@/views/operations/SessionManagement.vue') | ['ops:session_manage'] |  | false |
| /operations/replay | 'OpsReplay' | () => import('@/views/operations/SessionReplay.vue') | ['ops:audit_read'] |  | false |
| /operations/permissions | 'OpsPermissions' | () => import('@/views/operations/PermissionGrant.vue') |  | ['admin'] | false |
| /operations/statistics | 'OpsStatistics' | () => import('@/views/operations/Statistics.vue') | ['ops:read'] |  | false |
| /operations/windows-commands | 'OpsWindowsCommands' | () => import('@/views/operations/WindowsCommandAudit.vue') | ['ops:audit_read'] |  | true |
| /operations/windows-services | 'OpsWindowsServices' | () => import('@/views/operations/WindowsServiceManagement.vue') | ['ops:windows_manage'] |  | true |
| /operations/windows-files | 'OpsWindowsFiles' | () => import('@/views/operations/WindowsFileAudit.vue') | ['ops:audit_read'] |  | true |
| /system |  |  |  |  | false |
| /system/users | 'Users' | () => import('@/views/system/Users.vue') | ['user:read'] |  | false |
| /system/roles | 'Roles' | () => import('@/views/system/Roles.vue') | ['role:read'] |  | false |
| /system/permissions | 'Permissions' | () => import('@/views/system/Permissions.vue') | ['role:read'] |  | false |
| /system/dictionaries | 'Dictionaries' | () => import('@/views/system/Dictionaries.vue') | ['dict:read'] |  | false |
| /system/audit-logs | 'AuditLogs' | () => import('@/views/system/AuditLogs.vue') | ['audit:read'] |  | true |
| /:pathMatch(.*)* |  | '/dashboard' |  |  | false |
