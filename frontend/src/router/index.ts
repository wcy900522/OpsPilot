import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'

// Views
import Login from '@/views/Login.vue'
import Dashboard from '@/views/Dashboard.vue'

// Placeholder layout for now
const DefaultLayout = () => import('@/layouts/DefaultLayout.vue')

export interface RouteMeta extends Record<string, any> {
  title?: string
  icon?: string
  order?: number
  hidden?: boolean
  roles?: string[]
  permissions?: string[]
}

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'Login',
    component: Login,
    meta: { requiresAuth: false, hidden: true }
  },
  {
    path: '/',
    component: DefaultLayout,
    meta: { requiresAuth: true },
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: Dashboard,
        meta: {
          title: '资源总览',
          icon: 'Monitor',
          order: 1
        }
      },
      // CMDB routes
      {
        path: 'cmdb',
        meta: {
          title: 'CMDB管理',
          icon: 'DataAnalysis',
          order: 2
        },
        children: [
          {
            path: 'assets',
            name: 'Assets',
            component: () => import('@/views/cmdb/Assets.vue'),
            meta: {
              title: '资产中心',
              icon: 'Briefcase',
              order: 1
            }
          },
          {
            path: 'accounts',
            name: 'Accounts',
            component: () => import('@/views/cmdb/Accounts.vue'),
            meta: {
              title: '云账号管理',
              icon: 'User',
              order: 2
            }
          },
          {
            path: 'resources',
            name: 'Resources',
            component: () => import('@/views/cmdb/Resources.vue'),
            meta: {
              title: '资源列表',
              hidden: true
            }
          },
          {
            path: 'sync-tasks',
            name: 'SyncTasks',
            component: () => import('@/views/cmdb/SyncTasks.vue'),
            meta: {
              title: '同步日志',
              icon: 'DocumentCopy',
              order: 3
            }
          }
        ]
      },
      // Cloud Resource Center routes
      {
        path: 'cloud-resource-center',
        redirect: '/cloud-resource-center/overview',
        meta: {
          title: '云资源中心',
          icon: 'Cloudy',
          order: 3
        },
        children: [
          { path: 'overview', name: 'CloudResourceOverview', component: () => import('@/views/cloud-resource-center/Overview.vue'), meta: { title: '云资源概览', icon: 'DataAnalysis', order: 1, permissions: ['cloud_resource:view'] } },
          { path: 'ecs', name: 'CloudEcs', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'ECS / CVM', icon: 'Monitor', order: 2, permissions: ['cloud_resource:view'], resourceType: 'ECS' } },
          { path: 'rds', name: 'CloudRds', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'RDS', icon: 'Coin', order: 3, permissions: ['cloud_resource:view'], resourceType: 'RDS' } },
          { path: 'redis', name: 'CloudRedis', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'Redis', icon: 'Connection', order: 4, permissions: ['cloud_resource:view'], resourceType: 'REDIS' } },
          { path: 'oss', name: 'CloudOss', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'OSS / COS', icon: 'FolderOpened', order: 5, permissions: ['cloud_resource:view'], resourceType: 'OSS' } },
          { path: 'lb', name: 'CloudLb', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'SLB / CLB', icon: 'Share', order: 6, permissions: ['cloud_resource:view'], resourceType: 'LB' } },
          { path: 'vpc', name: 'CloudVpc', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'VPC', icon: 'Connection', order: 7, permissions: ['cloud_resource:view'], resourceType: 'VPC' } },
          { path: 'eip', name: 'CloudEip', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'EIP', icon: 'Link', order: 8, permissions: ['cloud_resource:view'], resourceType: 'EIP' } },
          { path: 'dns', name: 'CloudDns', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'DNS', icon: 'Guide', order: 9, permissions: ['cloud_resource:view'], resourceType: 'DNS' } },
          { path: 'kubernetes', name: 'CloudKubernetes', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'Kubernetes', icon: 'Platform', order: 10, permissions: ['cloud_resource:view'], resourceType: 'K8S' } },
          { path: 'security-groups', name: 'CloudSecurityGroups', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '安全组', icon: 'Lock', order: 11, permissions: ['cloud_resource:view'], resourceType: 'SECURITY_GROUP' } },
          { path: 'disks', name: 'CloudDisks', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '云盘', icon: 'Coin', order: 12, permissions: ['cloud_resource:view'], resourceType: 'DISK' } },
          { path: 'snapshots', name: 'CloudSnapshots', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '快照', icon: 'Camera', order: 13, permissions: ['cloud_resource:view'], resourceType: 'SNAPSHOT' } },
          { path: 'images', name: 'CloudImages', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '镜像', icon: 'Picture', order: 14, permissions: ['cloud_resource:view'], resourceType: 'IMAGE' } },
          { path: 'tags', name: 'CloudTags', component: () => import('@/views/cloud-resource-center/Tags.vue'), meta: { title: '标签管理', icon: 'PriceTag', order: 15, permissions: ['cloud_resource:tag'] } },
          { path: 'monitoring', name: 'CloudMonitoring', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '云监控', icon: 'TrendCharts', order: 16, permissions: ['cloud_resource:view'] } },
          { path: 'batch', name: 'CloudBatch', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '批量操作', icon: 'SetUp', order: 17, permissions: ['cloud_resource:batch'], resourceType: 'ECS' } },
          { path: 'lifecycle', name: 'CloudLifecycle', component: () => import('@/views/cloud-resource-center/Tasks.vue'), meta: { title: '资源生命周期', icon: 'RefreshRight', order: 18, permissions: ['cloud_task:manage'] } },
          { path: 'operations', name: 'CloudOperations', component: () => import('@/views/cloud-resource-center/Operations.vue'), meta: { title: '操作记录', icon: 'DocumentCopy', order: 19, permissions: ['cloud_resource:view'] } },
          { path: 'tasks', name: 'CloudTasks', component: () => import('@/views/cloud-resource-center/Tasks.vue'), meta: { title: '异步任务中心', icon: 'Clock', order: 20, permissions: ['cloud_task:manage'] } },
          { path: 'costs', name: 'CloudCosts', component: () => import('@/views/cloud-resource-center/Costs.vue'), meta: { title: '成本分析', icon: 'Money', order: 21, permissions: ['cloud_resource:cost'] } },
          { path: 'providers', name: 'CloudProviders', component: () => import('@/views/cloud-resource-center/Providers.vue'), meta: { title: 'Provider管理', icon: 'Setting', order: 22, permissions: ['cloud_provider:manage'] } },
          { path: 'topology', name: 'CloudTopology', component: () => import('@/views/cloud-resource-center/Topology.vue'), meta: { title: '资源关系拓扑', icon: 'Share', order: 23, permissions: ['cloud_resource:view'] } },
          { path: 'history', name: 'CloudHistory', component: () => import('@/views/cloud-resource-center/History.vue'), meta: { title: '资源变更历史', icon: 'Clock', order: 24, permissions: ['cloud_resource:view'] } },
          { path: 'events', name: 'CloudEvents', component: () => import('@/views/cloud-resource-center/Events.vue'), meta: { title: '运营事件流', icon: 'Bell', order: 25, permissions: ['cloud_resource:view'] } }
        ]
      },
      // Application routes
      {
        path: 'applications',
        meta: {
          title: '应用中心',
          icon: 'Box',
          order: 4
        },
        children: [
          {
            path: '',
            name: 'Applications',
            component: () => import('@/views/applications/ApplicationList.vue'),
            meta: {
              title: '应用管理',
              icon: 'List',
              order: 1
            }
          },
          {
            path: 'environments',
            name: 'Environments',
            component: () => import('@/views/applications/Environments.vue'),
            meta: {
              title: '环境管理',
              icon: 'Management',
              order: 2
            }
          },
          {
            path: 'topology',
            name: 'Topology',
            component: () => import('@/views/applications/Topology.vue'),
            meta: {
              title: '应用拓扑',
              icon: 'Share',
              order: 3
            }
          }
        ]
      },
      // CI/CD routes
      {
        path: 'cicd',
        meta: {
          title: 'CI/CD中心',
          icon: 'DocumentCopy',
          order: 5
        },
        children: [
          {
            path: 'platforms',
            name: 'CIPlatforms',
            component: () => import('@/views/cicd/Platforms.vue'),
            meta: {
              title: 'CI平台管理',
              icon: 'Setting',
              order: 1
            }
          },
          {
            path: 'pipelines',
            name: 'Pipelines',
            component: () => import('@/views/cicd/Pipelines.vue'),
            meta: {
              title: '流水线管理',
              icon: 'Connection',
              order: 2
            }
          },
          {
            path: 'releases',
            name: 'Releases',
            component: () => import('@/views/cicd/Releases.vue'),
            meta: {
              title: '发布管理',
              icon: 'Upload',
              order: 3
            }
          },
          {
            path: 'approvals',
            name: 'Approvals',
            component: () => import('@/views/cicd/Approvals.vue'),
            meta: {
              title: '审批管理',
              icon: 'CircleCheckFilled',
              order: 4
            }
          },
          {
            path: 'history',
            name: 'History',
            component: () => import('@/views/cicd/History.vue'),
            meta: {
              title: '发布历史',
              icon: 'Clock',
              order: 5
            }
          },
          {
            path: 'rollback',
            name: 'Rollback',
            component: () => import('@/views/cicd/Rollback.vue'),
            meta: {
              title: '回滚管理',
              icon: 'RefreshLeft',
              order: 6
            }
          },
          {
            path: 'statistics',
            name: 'Statistics',
            component: () => import('@/views/cicd/Statistics.vue'),
            meta: {
              title: '发布统计',
              icon: 'DataAnalysis',
              order: 7
            }
          }
        ]
      },
      // Kubernetes routes
      {
        path: 'kubernetes',
        meta: {
          title: 'Kubernetes中心',
          icon: 'Platform',
          order: 6
        },
        children: [
          {
            path: 'clusters',
            name: 'Clusters',
            component: () => import('@/views/kubernetes/Clusters.vue'),
            meta: {
              title: '集群管理',
              icon: 'Monitor',
              order: 1
            }
          },
          {
            path: 'namespaces',
            name: 'Namespaces',
            component: () => import('@/views/kubernetes/Namespaces.vue'),
            meta: {
              title: 'Namespace管理',
              icon: 'FolderOpened',
              order: 2
            }
          },
          {
            path: 'workloads',
            name: 'Workloads',
            component: () => import('@/views/kubernetes/Workloads.vue'),
            meta: {
              title: 'Workload管理',
              icon: 'Operation',
              order: 3
            }
          },
          {
            path: 'services',
            name: 'Services',
            component: () => import('@/views/kubernetes/Services.vue'),
            meta: {
              title: 'Service管理',
              icon: 'Link',
              order: 4
            }
          },
          {
            path: 'ingress',
            name: 'Ingress',
            component: () => import('@/views/kubernetes/Ingress.vue'),
            meta: {
              title: 'Ingress管理',
              icon: 'Share',
              order: 5
            }
          },
          {
            path: 'helm',
            name: 'Helm',
            component: () => import('@/views/kubernetes/Helm.vue'),
            meta: {
              title: 'Helm管理',
              icon: 'Coin',
              order: 6
            }
          },
          {
            path: 'argocd',
            name: 'ArgoCD',
            component: () => import('@/views/kubernetes/ArgoCD.vue'),
            meta: {
              title: 'ArgoCD管理',
              icon: 'Compass',
              order: 7
            }
          }
        ]
      },
      // Monitoring center routes
      {
        path: 'monitoring',
        meta: {
          title: '监控中心',
          icon: 'TrendCharts',
          order: 7
        },
        children: [
          {
            path: 'overview',
            name: 'MonitoringOverview',
            component: () => import('@/views/monitoring/Overview.vue'),
            meta: { title: '监控总览', icon: 'DataAnalysis', order: 1, permissions: ['monitor:view'] }
          },
          {
            path: 'hosts',
            name: 'MonitoringHosts',
            component: () => import('@/views/monitoring/Objects.vue'),
            meta: { title: '主机监控', icon: 'Monitor', order: 2, permissions: ['monitor:view'], monitorObjectType: 'hosts' }
          },
          {
            path: 'kubernetes',
            name: 'MonitoringKubernetes',
            component: () => import('@/views/monitoring/Objects.vue'),
            meta: { title: 'Kubernetes监控', icon: 'Platform', order: 3, permissions: ['monitor:view'], monitorObjectType: 'kubernetes' }
          },
          {
            path: 'applications',
            name: 'MonitoringApplications',
            component: () => import('@/views/monitoring/Objects.vue'),
            meta: { title: '应用监控', icon: 'Box', order: 4, permissions: ['monitor:view'], monitorObjectType: 'applications' }
          },
          {
            path: 'databases',
            name: 'MonitoringDatabases',
            component: () => import('@/views/monitoring/Targets.vue'),
            meta: { title: '数据库监控', icon: 'Coin', order: 5, permissions: ['monitor:view'], targetType: 'database' }
          },
          {
            path: 'middleware',
            name: 'MonitoringMiddleware',
            component: () => import('@/views/monitoring/Targets.vue'),
            meta: { title: '中间件监控', icon: 'Connection', order: 6, permissions: ['monitor:view'], targetType: 'middleware' }
          },
          {
            path: 'custom',
            name: 'MonitoringCustom',
            component: () => import('@/views/monitoring/Targets.vue'),
            meta: { title: '自定义监控', icon: 'Operation', order: 7, permissions: ['monitor:view'], targetType: 'custom' }
          },
          {
            path: 'dashboards',
            name: 'MonitoringDashboards',
            component: () => import('@/views/monitoring/Dashboards.vue'),
            meta: { title: 'Dashboard', icon: 'Grid', order: 8, permissions: ['dashboard:view'] }
          },
          {
            path: 'alerts',
            name: 'MonitoringAlerts',
            component: () => import('@/views/monitoring/Alerts.vue'),
            meta: { title: '告警中心', icon: 'Bell', order: 9, permissions: ['alert:view'] }
          },
          {
            path: 'alert-rules',
            name: 'MonitoringAlertRules',
            component: () => import('@/views/monitoring/AlertRules.vue'),
            meta: { title: '告警规则', icon: 'SetUp', order: 10, permissions: ['alert:view'] }
          },
          {
            path: 'notifications',
            name: 'MonitoringNotifications',
            component: () => import('@/views/monitoring/Notifications.vue'),
            meta: { title: '通知渠道', icon: 'Message', order: 11, permissions: ['notification:manage'] }
          },
          {
            path: 'sla',
            name: 'MonitoringSla',
            component: () => import('@/views/monitoring/Sla.vue'),
            meta: { title: 'SLA统计', icon: 'Histogram', order: 12, permissions: ['sla:view'] }
          },
          {
            path: 'settings',
            name: 'MonitoringSettings',
            component: () => import('@/views/monitoring/Settings.vue'),
            meta: { title: '监控设置', icon: 'Setting', order: 13, permissions: ['monitor:edit'] }
          }
        ]
      },
      // Log center routes
      {
        path: 'log-center',
        meta: {
          title: '日志中心',
          icon: 'Document',
          order: 8
        },
        children: [
          { path: 'overview', name: 'LogOverview', component: () => import('@/views/log-center/Overview.vue'), meta: { title: '日志概览', icon: 'DataAnalysis', order: 1, permissions: ['log:view'] } },
          { path: 'search', name: 'LogSearch', component: () => import('@/views/log-center/Search.vue'), meta: { title: '日志检索', icon: 'Search', order: 2, permissions: ['log:view'] } },
          { path: 'linux', name: 'LinuxLogs', component: () => import('@/views/log-center/Sources.vue'), meta: { title: 'Linux日志', icon: 'Monitor', order: 3, permissions: ['log:view'], sourceType: 'linux' } },
          { path: 'windows', name: 'WindowsLogs', component: () => import('@/views/log-center/Sources.vue'), meta: { title: 'Windows日志', icon: 'Monitor', order: 4, permissions: ['log:view'], sourceType: 'windows' } },
          { path: 'kubernetes', name: 'KubernetesLogs', component: () => import('@/views/log-center/Sources.vue'), meta: { title: 'Kubernetes日志', icon: 'Platform', order: 5, permissions: ['log:view'], sourceType: 'kubernetes' } },
          { path: 'applications', name: 'ApplicationLogs', component: () => import('@/views/log-center/Sources.vue'), meta: { title: '应用日志', icon: 'Box', order: 6, permissions: ['log:view'], sourceType: 'application' } },
          { path: 'audit', name: 'UnifiedAuditLogs', component: () => import('@/views/log-center/Audit.vue'), meta: { title: '审计日志', icon: 'DocumentCopy', order: 7, permissions: ['log:view'] } },
          { path: 'fulltext', name: 'LogFulltext', component: () => import('@/views/log-center/Search.vue'), meta: { title: '全文搜索', icon: 'Search', order: 8, permissions: ['log:view'] } },
          { path: 'analysis', name: 'LogAnalysis', component: () => import('@/views/log-center/Analysis.vue'), meta: { title: '日志分析', icon: 'TrendCharts', order: 9, permissions: ['log:view'] } },
          { path: 'archives', name: 'LogArchives', component: () => import('@/views/log-center/Archives.vue'), meta: { title: '日志归档', icon: 'FolderOpened', order: 10, permissions: ['log_archive:manage'] } },
          { path: 'settings', name: 'LogSettings', component: () => import('@/views/log-center/Settings.vue'), meta: { title: '日志配置', icon: 'Setting', order: 11, permissions: ['log_provider:manage'] } }
        ]
      },
      // Automation center routes
      {
        path: 'automation',
        meta: {
          title: '自动化中心',
          icon: 'Operation',
          order: 9
        },
        children: [
          { path: 'playbooks', name: 'AutomationPlaybooks', component: () => import('@/views/automation/Scripts.vue'), meta: { title: 'Playbook', icon: 'Tickets', order: 1, permissions: ['automation_script:view'], scriptType: 'ansible' } },
          { path: 'shell', name: 'AutomationShell', component: () => import('@/views/automation/Scripts.vue'), meta: { title: 'Shell脚本', icon: 'Cpu', order: 2, permissions: ['automation_script:view'], scriptType: 'shell' } },
          { path: 'python', name: 'AutomationPython', component: () => import('@/views/automation/Scripts.vue'), meta: { title: 'Python脚本', icon: 'Document', order: 3, permissions: ['automation_script:view'], scriptType: 'python' } },
          { path: 'powershell', name: 'AutomationPowerShell', component: () => import('@/views/automation/Scripts.vue'), meta: { title: 'PowerShell', icon: 'Platform', order: 4, permissions: ['automation_script:view'], scriptType: 'powershell' } },
          { path: 'repository', name: 'AutomationRepository', component: () => import('@/views/automation/Scripts.vue'), meta: { title: 'Script仓库', icon: 'Folder', order: 5, permissions: ['automation_script:view'] } },
          { path: 'schedules', name: 'AutomationSchedules', component: () => import('@/views/automation/Templates.vue'), meta: { title: '定时任务', icon: 'Clock', order: 6, permissions: ['automation_template:view'] } },
          { path: 'jobs', name: 'AutomationJobs', component: () => import('@/views/automation/Jobs.vue'), meta: { title: '作业模板', icon: 'Grid', order: 7, permissions: ['automation_job:view'] } },
          { path: 'batch', name: 'AutomationBatch', component: () => import('@/views/automation/Executions.vue'), meta: { title: '批量执行', icon: 'SetUp', order: 8, permissions: ['automation_execution:execute'] } },
          { path: 'inspection', name: 'AutomationInspection', component: () => import('@/views/automation/Templates.vue'), meta: { title: '巡检模板', icon: 'View', order: 9, permissions: ['automation_template:view'], templateType: 'inspection' } },
          { path: 'healing', name: 'AutomationHealing', component: () => import('@/views/automation/Templates.vue'), meta: { title: '自动修复', icon: 'MagicStick', order: 10, permissions: ['automation_template:view'], templateType: 'healing' } },
          { path: 'deploy', name: 'AutomationDeploy', component: () => import('@/views/automation/Templates.vue'), meta: { title: '自动发布', icon: 'Upload', order: 11, permissions: ['automation_template:view'], templateType: 'deploy' } },
          { path: 'history', name: 'AutomationHistory', component: () => import('@/views/automation/Executions.vue'), meta: { title: '执行历史', icon: 'Clock', order: 12, permissions: ['automation_execution:view'] } },
          { path: 'logs', name: 'AutomationLogs', component: () => import('@/views/automation/Executions.vue'), meta: { title: '执行日志', icon: 'DocumentCopy', order: 13, permissions: ['automation_execution:view'] } },
          { path: 'approvals', name: 'AutomationApprovals', component: () => import('@/views/automation/Approvals.vue'), meta: { title: '执行审批', icon: 'CircleCheckFilled', order: 14, permissions: ['automation_approval:manage'] } },
          { path: 'statistics', name: 'AutomationStatistics', component: () => import('@/views/automation/Overview.vue'), meta: { title: '执行统计', icon: 'DataAnalysis', order: 15, permissions: ['automation:view'] } }
        ]
      },
      // Operations center routes
      {
        path: 'operations',
        meta: {
          title: '运维中心',
          icon: 'Tools',
          order: 10
        },
        children: [
          {
            path: 'resources',
            name: 'OpsResources',
            component: () => import('@/views/operations/ServerResources.vue'),
            meta: {
              title: '服务器资源',
              icon: 'Monitor',
              order: 1
            }
          },
          {
            path: 'management',
            name: 'ServerManagement',
            component: () => import('@/views/operations/ServerManagement.vue'),
            meta: {
              title: '服务器管理',
              icon: 'Monitor',
              order: 2
            }
          },
          {
            path: 'files',
            name: 'OpsFiles',
            component: () => import('@/views/operations/FileManager.vue'),
            meta: {
              title: '文件管理',
              icon: 'Folder',
              order: 3
            }
          },
          {
            path: 'ssh-terminal',
            name: 'OpsSshTerminal',
            component: () => import('@/views/operations/SshTerminal.vue'),
            meta: {
              title: 'SSH终端',
              icon: 'Connection',
              order: 3,
              hidden: true
            }
          },
          {
            path: 'command-audit',
            name: 'OpsCommandAudit',
            component: () => import('@/views/operations/CommandAudit.vue'),
            meta: {
              title: '命令审计',
              icon: 'DocumentCopy',
              order: 4
            }
          },
          {
            path: 'login-audit',
            name: 'OpsLoginAudit',
            component: () => import('@/views/operations/LoginAudit.vue'),
            meta: {
              title: '登录审计',
              icon: 'DocumentCopy',
              order: 5
            }
          },
          {
            path: 'sessions',
            name: 'OpsSessions',
            component: () => import('@/views/operations/SessionManagement.vue'),
            meta: {
              title: '会话管理',
              icon: 'Connection',
              order: 6
            }
          },
          {
            path: 'replay',
            name: 'OpsReplay',
            component: () => import('@/views/operations/SessionReplay.vue'),
            meta: {
              title: '会话回放',
              icon: 'VideoPlay',
              order: 7
            }
          },
          {
            path: 'permissions',
            name: 'OpsPermissions',
            component: () => import('@/views/operations/PermissionGrant.vue'),
            meta: {
              title: '权限授权',
              icon: 'Lock',
              order: 8
            }
          },
          {
            path: 'statistics',
            name: 'OpsStatistics',
            component: () => import('@/views/operations/Statistics.vue'),
            meta: {
              title: '运维统计',
              icon: 'DataAnalysis',
              order: 9
            }
          },
          {
            path: 'windows-commands',
            name: 'OpsWindowsCommands',
            component: () => import('@/views/operations/WindowsCommandAudit.vue'),
            meta: {
              title: 'Windows命令审计',
              icon: 'DocumentCopy',
              order: 10,
              hidden: true
            }
          },
          {
            path: 'windows-services',
            name: 'OpsWindowsServices',
            component: () => import('@/views/operations/WindowsServiceManagement.vue'),
            meta: {
              title: 'Windows服务管理',
              icon: 'Tools',
              order: 11,
              hidden: true
            }
          },
          {
            path: 'windows-files',
            name: 'OpsWindowsFiles',
            component: () => import('@/views/operations/WindowsFileAudit.vue'),
            meta: {
              title: 'Windows文件审计',
              icon: 'DocumentCopy',
              order: 12,
              hidden: true
            }
          }
        ]
      },
      // System routes
      {
        path: 'system',
        meta: {
          title: '系统管理',
          icon: 'Setting',
          order: 11
        },
        children: [
          {
            path: 'users',
            name: 'Users',
            component: () => import('@/views/system/Users.vue'),
            meta: {
              title: '用户管理',
              icon: 'User',
              order: 1,
              permissions: ['user:read']
            }
          },
          {
            path: 'roles',
            name: 'Roles',
            component: () => import('@/views/system/Roles.vue'),
            meta: {
              title: '角色管理',
              icon: 'UserFilled',
              order: 2,
              permissions: ['role:read']
            }
          },
          {
            path: 'permissions',
            name: 'Permissions',
            component: () => import('@/views/system/Permissions.vue'),
            meta: {
              title: '权限管理',
              icon: 'Lock',
              order: 3,
              permissions: ['role:read']
            }
          },
          {
            path: 'dictionaries',
            name: 'Dictionaries',
            component: () => import('@/views/system/Dictionaries.vue'),
            meta: {
              title: '数据字典',
              icon: 'DocumentCopy',
              order: 4,
              permissions: ['dict:read']
            }
          },
          {
            path: 'audit-logs',
            name: 'AuditLogs',
            component: () => import('@/views/system/AuditLogs.vue'),
            meta: {
              title: '操作日志',
              icon: 'DocumentCopy',
              order: 5,
              permissions: ['audit:read']
            }
          }
        ]
      }
    ]
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/dashboard'
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})

// Navigation guards
router.beforeEach((to, from, next) => {
  const token = sessionStorage.getItem('opspilot_token') || localStorage.getItem('opspilot_token')
  if (token && !sessionStorage.getItem('opspilot_token')) {
    sessionStorage.setItem('opspilot_token', token)
    localStorage.removeItem('opspilot_token')
  }
  const requiresAuth = to.meta.requiresAuth !== false

  if (requiresAuth && !token) {
    next('/login')
  } else if (to.path === '/login' && token) {
    next('/dashboard')
  } else {
    next()
  }
})

export default router
