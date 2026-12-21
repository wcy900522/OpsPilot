import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { usePermission } from '@/composables/usePermission'

// Views
import Login from '@/views/Login.vue'
const Dashboard = () => import('@/views/Dashboard.vue')

// Placeholder layout for now
const DefaultLayout = () => import('@/layouts/DefaultLayout.vue')

const cloudMenuGroups = {
  compute: { key: 'compute', title: '计算', icon: 'Monitor', order: 2 },
  data: { key: 'data', title: '数据服务', icon: 'Coin', order: 3 },
  network: { key: 'network', title: '网络与安全', icon: 'Connection', order: 4 },
  storage: { key: 'storage', title: '存储', icon: 'FolderOpened', order: 5 },
  containers: { key: 'containers', title: '容器资产', icon: 'Platform', order: 6 },
  governance: { key: 'governance', title: '资源治理', icon: 'PriceTag', order: 7 },
  operations: { key: 'operations', title: '任务与变更', icon: 'Clock', order: 8 },
  configuration: { key: 'configuration', title: '云适配配置', icon: 'Setting', order: 9 },
}

export interface RouteMeta extends Record<string, any> {
  title?: string
  icon?: string
  order?: number
  hidden?: boolean
  roles?: string[]
  permissions?: string[]
  menuGroup?: { key: string; title: string; icon?: string; order?: number }
}

const routes: RouteRecordRaw[] = [
  {
    path: '/change-password',
    name: 'ChangePassword',
    component: () => import('@/views/ChangePassword.vue'),
    meta: { requiresAuth: true, hidden: true }
  },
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
          title: '运维驾驶舱',
          icon: 'Monitor',
          order: 1,
          permissions: ['dashboard:view']
        }
      },
      // CMDB routes
      {
        path: 'cmdb',
        meta: {
          title: 'CMDB',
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
              order: 1,
              permissions: ['cloud_resource:view']
            }
          },
          {
            path: 'accounts',
            name: 'Accounts',
            component: () => import('@/views/cmdb/Accounts.vue'),
            meta: {
              title: '云账号管理',
              icon: 'User',
              order: 2,
              permissions: ['cloud_provider:manage']
            }
          },
          {
            path: 'resources',
            name: 'Resources',
            component: () => import('@/views/cmdb/Resources.vue'),
            meta: {
              title: '资源列表',
              hidden: true,
              permissions: ['cloud_resource:view']
            }
          },
          {
            path: 'sync-tasks',
            name: 'SyncTasks',
            component: () => import('@/views/cmdb/SyncTasks.vue'),
            meta: {
              title: '同步日志',
              icon: 'DocumentCopy',
              order: 3,
              permissions: ['cloud_resource:view']
            }
          }
        ]
      },
      // Cloud Resource Center routes
      {
        path: 'cloud-resource-center',
        redirect: '/cloud-resource-center/overview',
        meta: {
          title: '云资源',
          icon: 'Cloudy',
          order: 3
        },
        children: [
          { path: 'overview', name: 'CloudResourceOverview', component: () => import('@/views/cloud-resource-center/Overview.vue'), meta: { title: '云资源概览', icon: 'DataAnalysis', order: 1, permissions: ['cloud_resource:view'] } },
          { path: 'resources', name: 'CloudResources', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '全部云资源', hidden: true, permissions: ['cloud_resource:view'] } },
          { path: 'ecs', name: 'CloudEcs', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'ECS / CVM', icon: 'Monitor', order: 1, permissions: ['cloud_resource:view'], resourceType: 'ECS', menuGroup: cloudMenuGroups.compute } },
          { path: 'rds', name: 'CloudRds', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'RDS', icon: 'Coin', order: 1, permissions: ['cloud_resource:view'], resourceType: 'RDS', menuGroup: cloudMenuGroups.data } },
          { path: 'redis', name: 'CloudRedis', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'Redis', icon: 'Connection', order: 2, permissions: ['cloud_resource:view'], resourceType: 'REDIS', menuGroup: cloudMenuGroups.data } },
          { path: 'oss', name: 'CloudOss', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'OSS / COS', icon: 'FolderOpened', order: 1, permissions: ['cloud_resource:view'], resourceType: 'OSS', menuGroup: cloudMenuGroups.storage } },
          { path: 'lb', name: 'CloudLb', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'SLB / CLB', icon: 'Share', order: 1, permissions: ['cloud_resource:view'], resourceType: 'LB', menuGroup: cloudMenuGroups.network } },
          { path: 'vpc', name: 'CloudVpc', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'VPC', icon: 'Connection', order: 2, permissions: ['cloud_resource:view'], resourceType: 'VPC', menuGroup: cloudMenuGroups.network } },
          { path: 'eip', name: 'CloudEip', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'EIP', icon: 'Link', order: 3, permissions: ['cloud_resource:view'], resourceType: 'EIP', menuGroup: cloudMenuGroups.network } },
          { path: 'dns', name: 'CloudDns', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'DNS', icon: 'Guide', order: 4, permissions: ['cloud_resource:view'], resourceType: 'DNS', menuGroup: cloudMenuGroups.network } },
          { path: 'kubernetes', name: 'CloudKubernetes', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'K8s 集群资产', icon: 'Platform', order: 1, permissions: ['cloud_resource:view'], resourceType: 'K8S', menuGroup: cloudMenuGroups.containers } },
          { path: 'security-groups', name: 'CloudSecurityGroups', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '安全组', icon: 'Lock', order: 5, permissions: ['cloud_resource:view'], resourceType: 'SECURITY_GROUP', menuGroup: cloudMenuGroups.network } },
          { path: 'disks', name: 'CloudDisks', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '云盘', icon: 'Coin', order: 2, permissions: ['cloud_resource:view'], resourceType: 'DISK', menuGroup: cloudMenuGroups.storage } },
          { path: 'snapshots', name: 'CloudSnapshots', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '快照', icon: 'Camera', order: 3, permissions: ['cloud_resource:view'], resourceType: 'SNAPSHOT', menuGroup: cloudMenuGroups.storage } },
          { path: 'images', name: 'CloudImages', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '镜像', icon: 'Picture', order: 4, permissions: ['cloud_resource:view'], resourceType: 'IMAGE', menuGroup: cloudMenuGroups.storage } },
          { path: 'tags', name: 'CloudTags', component: () => import('@/views/cloud-resource-center/Tags.vue'), meta: { title: '标签管理', icon: 'PriceTag', order: 1, permissions: ['cloud_resource:tag'], menuGroup: cloudMenuGroups.governance } },
          { path: 'monitoring', name: 'CloudMonitoring', redirect: '/monitoring/overview', meta: { title: '云监控', hidden: true, permissions: ['monitor:view'] } },
          { path: 'batch', name: 'CloudBatch', redirect: (to) => ({ name: 'CloudEcs', query: { ...to.query, mode: 'batch' } }), meta: { title: '批量操作', hidden: true, permissions: ['cloud_resource:batch'] } },
          { path: 'lifecycle', name: 'CloudLifecycle', redirect: (to) => ({ name: 'CloudTasks', query: { ...to.query, view: 'lifecycle' } }), meta: { title: '资源生命周期', hidden: true, permissions: ['cloud_task:manage'] } },
          { path: 'operations', name: 'CloudOperations', component: () => import('@/views/cloud-resource-center/Operations.vue'), meta: { title: '操作记录', icon: 'DocumentCopy', order: 1, permissions: ['cloud_resource:view'], menuGroup: cloudMenuGroups.operations } },
          { path: 'tasks', name: 'CloudTasks', component: () => import('@/views/cloud-resource-center/Tasks.vue'), meta: { title: '异步任务', icon: 'Clock', order: 2, permissions: ['cloud_task:manage'], menuGroup: cloudMenuGroups.operations } },
          { path: 'costs', name: 'CloudCosts', redirect: (to) => ({ name: 'FinOpsCostAnalysis', query: to.query }), meta: { title: '成本分析', hidden: true, permissions: ['finops:cost_read'] } },
          { path: 'providers', name: 'CloudProviders', component: () => import('@/views/cloud-resource-center/Providers.vue'), meta: { title: '云适配器', icon: 'Setting', order: 1, permissions: ['cloud_provider:manage'], menuGroup: cloudMenuGroups.configuration } },
          { path: 'topology', name: 'CloudTopology', component: () => import('@/views/cloud-resource-center/Topology.vue'), meta: { title: '资源关系拓扑', icon: 'Share', order: 2, permissions: ['cloud_resource:view'], menuGroup: cloudMenuGroups.governance } },
          { path: 'history', name: 'CloudHistory', component: () => import('@/views/cloud-resource-center/History.vue'), meta: { title: '资源变更历史', icon: 'Clock', order: 3, permissions: ['cloud_resource:view'], menuGroup: cloudMenuGroups.operations } },
          { path: 'events', name: 'CloudEvents', component: () => import('@/views/cloud-resource-center/Events.vue'), meta: { title: '运营事件流', icon: 'Bell', order: 4, permissions: ['cloud_resource:view'], menuGroup: cloudMenuGroups.operations } }
        ]
      },
      // Application routes
      {
        path: 'applications',
        meta: {
          title: '应用与业务',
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
          },
          {
            path: 'architecture',
            name: 'ApplicationArchitecture',
            component: () => import('@/views/applications/Architecture.vue'),
            meta: {
              title: '资源架构与归属',
              icon: 'Connection',
              order: 4,
              permissions: ['app:read']
            }
          }
        ]
      },
      // Cloud Cost Governance routes
      {
        path: 'finops',
        redirect: '/finops/overview',
        meta: {
          title: 'FinOps 云成本',
          icon: 'Money',
          order: 4.5
        },
        children: [
          { path: 'overview', name: 'FinOpsOverview', component: () => import('@/views/finops/Overview.vue'), meta: { title: '成本总览', icon: 'DataAnalysis', order: 1, permissions: ['finops:overview'] } },
          { path: 'cost-analysis', name: 'FinOpsCostAnalysis', component: () => import('@/views/finops/CostAnalysis.vue'), meta: { title: '费用分析', icon: 'TrendCharts', order: 2, permissions: ['finops:cost_read'] } },
          { path: 'business-costs', name: 'FinOpsBusinessCosts', component: () => import('@/views/finops/BusinessCosts.vue'), meta: { title: '业务系统成本', icon: 'PieChart', order: 3, permissions: ['finops:cost_read'] } },
          { path: 'billing', name: 'FinOpsBilling', component: () => import('@/views/finops/Billing.vue'), meta: { title: '账单与分摊', icon: 'Tickets', order: 4, permissions: ['finops:cost_read'] } },
          { path: 'efficiency', name: 'FinOpsEfficiency', component: () => import('@/views/finops/Efficiency.vue'), meta: { title: '资源效率', icon: 'TrendCharts', order: 5, permissions: ['finops:recommendation_read'] } },
          { path: 'optimization', name: 'FinOpsOptimization', component: () => import('@/views/finops/Optimization.vue'), meta: { title: '优化执行', icon: 'CircleCheck', order: 6, permissions: ['finops:recommendation_read'] } },
          { path: 'governance', name: 'FinOpsGovernance', component: () => import('@/views/finops/Governance.vue'), meta: { title: '预算与治理配置', icon: 'SetUp', order: 7, permissions: ['finops:governance_manage'] } },
        ]
      },
      // CI/CD routes
      {
        path: 'cicd',
        meta: {
          title: '交付中心',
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
          title: '容器平台',
          icon: 'Platform',
          order: 6
        },
        children: [
          {
            path: 'overview',
            name: 'K8sOverview',
            component: () => import('@/views/kubernetes/KubernetesOverview.vue'),
            meta: { title: 'Kubernetes概览', icon: 'DataAnalysis', order: 1, permissions: ['k8s:read'] }
          },
          {
            path: 'clusters',
            name: 'Clusters',
            component: () => import('@/views/kubernetes/Clusters.vue'),
            meta: { title: '集群管理', icon: 'Monitor', order: 2, permissions: ['k8s:read'] }
          },
          {
            path: 'nodes',
            name: 'K8sNodes',
            component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'),
            meta: { title: '节点管理', icon: 'Cpu', order: 3, permissions: ['k8s:read'], k8sResource: 'nodes' }
          },
          {
            path: 'namespaces',
            name: 'Namespaces',
            component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'),
            meta: { title: 'Namespace管理', icon: 'FolderOpened', order: 4, permissions: ['k8s:read'], k8sResource: 'namespaces' }
          },
          {
            path: 'workloads',
            meta: { title: '工作负载', icon: 'Operation', order: 5, permissions: ['k8s:read'] },
            children: [
              { path: '', redirect: { name: 'K8sPods' }, meta: { hidden: true } },
              { path: 'pods', name: 'K8sPods', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'Pod', icon: 'Box', order: 1, permissions: ['k8s:read'], k8sResource: 'pods' } },
              { path: 'deployments', name: 'K8sDeployments', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'Deployment', icon: 'Operation', order: 2, permissions: ['k8s:read'], k8sResource: 'deployments' } },
              { path: 'statefulsets', name: 'K8sStatefulSets', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'StatefulSet', icon: 'Operation', order: 3, permissions: ['k8s:read'], k8sResource: 'statefulsets' } },
              { path: 'daemonsets', name: 'K8sDaemonSets', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'DaemonSet', icon: 'Operation', order: 4, permissions: ['k8s:read'], k8sResource: 'daemonsets' } },
              { path: 'replicasets', name: 'K8sReplicaSets', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'ReplicaSet', icon: 'CopyDocument', order: 5, permissions: ['k8s:read'], k8sResource: 'replicasets' } },
              { path: 'jobs', name: 'K8sJobs', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'Job', icon: 'Tickets', order: 6, permissions: ['k8s:read'], k8sResource: 'jobs' } },
              { path: 'cronjobs', name: 'K8sCronJobs', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'CronJob', icon: 'Clock', order: 7, permissions: ['k8s:read'], k8sResource: 'cronjobs' } }
            ]
          },
          {
            path: 'network',
            meta: { title: '网络', icon: 'Share', order: 6, permissions: ['k8s:read'] },
            children: [
              { path: 'services', name: 'K8sServices', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'Service', icon: 'Connection', order: 1, permissions: ['k8s:read'], k8sResource: 'services' } },
              { path: 'endpoints', name: 'K8sEndpoints', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'Endpoints', icon: 'Link', order: 2, permissions: ['k8s:read'], k8sResource: 'endpoints' } },
              { path: 'endpointslices', name: 'K8sEndpointSlices', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'EndpointSlice', icon: 'Link', order: 3, permissions: ['k8s:read'], k8sResource: 'endpointslices' } },
              { path: 'ingresses', name: 'K8sIngresses', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'Ingress', icon: 'Share', order: 4, permissions: ['k8s:read'], k8sResource: 'ingresses' } },
              { path: 'networkpolicies', name: 'K8sNetworkPolicies', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'NetworkPolicy', icon: 'Lock', order: 5, permissions: ['k8s:read'], k8sResource: 'networkpolicies' } }
            ]
          },
          {
            path: 'storage',
            meta: { title: '存储', icon: 'Coin', order: 7, permissions: ['k8s:read'] },
            children: [
              { path: 'persistentvolumes', name: 'K8sPVs', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'PV', icon: 'Coin', order: 1, permissions: ['k8s:read'], k8sResource: 'persistentvolumes' } },
              { path: 'persistentvolumeclaims', name: 'K8sPVCs', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'PVC', icon: 'Tickets', order: 2, permissions: ['k8s:read'], k8sResource: 'persistentvolumeclaims' } },
              { path: 'storageclasses', name: 'K8sStorageClasses', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'StorageClass', icon: 'SetUp', order: 3, permissions: ['k8s:read'], k8sResource: 'storageclasses' } }
            ]
          },
          {
            path: 'configuration',
            meta: { title: '配置中心', icon: 'SetUp', order: 8, permissions: ['k8s:read'] },
            children: [
              { path: 'configmaps', name: 'K8sConfigMaps', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'ConfigMap', icon: 'Document', order: 1, permissions: ['k8s:read'], k8sResource: 'configmaps' } },
              { path: 'secrets', name: 'K8sSecrets', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'Secret', icon: 'Key', order: 2, permissions: ['k8s:read'], k8sResource: 'secrets' } }
            ]
          },
          {
            path: 'helm',
            name: 'Helm',
            component: () => import('@/views/kubernetes/KubernetesHelm.vue'),
            meta: { title: 'Helm Releases', icon: 'Coin', order: 9, permissions: ['k8s:read'] }
          },
          {
            path: 'argocd',
            name: 'ArgoCD',
            component: () => import('@/views/kubernetes/KubernetesArgoCD.vue'),
            meta: { title: 'ArgoCD', icon: 'Compass', order: 10, permissions: ['k8s:read'] }
          },
          {
            path: 'events', name: 'K8sEvents', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'),
            meta: { title: 'Events', icon: 'Bell', order: 11, permissions: ['k8s:read'], k8sResource: 'events' }
          },
          {
            path: 'discovery', name: 'K8sDiscovery', component: () => import('@/views/kubernetes/KubernetesDiscovery.vue'),
            meta: { title: '资源发现与同步', icon: 'RefreshRight', order: 12, permissions: ['k8s:read'] }
          },
          {
            path: 'access-grants', name: 'K8sAccessGrants', component: () => import('@/views/kubernetes/KubernetesAccessGrants.vue'),
            meta: { title: '访问授权', icon: 'Key', order: 13, permissions: ['k8s:scope_manage'] }
          },
          {
            path: 'exec-audit', name: 'K8sExecAudit', component: () => import('@/views/kubernetes/KubernetesExecAudit.vue'),
            meta: { title: '终端审计', icon: 'View', order: 14, permissions: ['k8s:exec_audit'] }
          },
          { path: 'services', redirect: { name: 'K8sServices' }, meta: { hidden: true } },
          { path: 'ingress', redirect: { name: 'K8sIngresses' }, meta: { hidden: true } },
          { path: 'workloads-legacy', redirect: { name: 'K8sDeployments' }, meta: { hidden: true } }
        ]
      },
      // Monitoring center routes
      {
        path: 'monitoring',
        meta: {
          title: '监控与告警',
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
          title: '日志分析',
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
          { path: 'fulltext', name: 'LogFulltext', redirect: (to) => ({ name: 'LogSearch', query: to.query }), meta: { title: '全文搜索', hidden: true, permissions: ['log:view'] } },
          { path: 'analysis', name: 'LogAnalysis', component: () => import('@/views/log-center/Analysis.vue'), meta: { title: '日志分析', icon: 'TrendCharts', order: 9, permissions: ['log:view'] } },
          { path: 'archives', name: 'LogArchives', component: () => import('@/views/log-center/Archives.vue'), meta: { title: '日志归档', icon: 'FolderOpened', order: 10, permissions: ['log_archive:manage'] } },
          { path: 'settings', name: 'LogSettings', component: () => import('@/views/log-center/Settings.vue'), meta: { title: '日志配置', icon: 'Setting', order: 11, permissions: ['log_provider:manage'] } }
        ]
      },
      // Automation center routes
      {
        path: 'automation',
        meta: {
          title: '自动化',
          icon: 'Operation',
          order: 9
        },
        children: [
          { path: 'overview', name: 'AutomationOverview', component: () => import('@/views/automation/Overview.vue'), meta: { title: '自动化概览', icon: 'DataAnalysis', order: 1, permissions: ['automation:view'] } },
          { path: 'scripts', name: 'AutomationScripts', component: () => import('@/views/automation/Scripts.vue'), meta: { title: '脚本库', icon: 'Folder', order: 2, permissions: ['automation_script:view'] } },
          { path: 'jobs', name: 'AutomationJobs', component: () => import('@/views/automation/Jobs.vue'), meta: { title: '作业模板', icon: 'Grid', order: 3, permissions: ['automation_job:view'] } },
          { path: 'templates', name: 'AutomationTemplates', component: () => import('@/views/automation/Templates.vue'), meta: { title: '场景模板', icon: 'Tickets', order: 4, permissions: ['automation_template:view'] } },
          { path: 'schedules', name: 'AutomationSchedules', component: () => import('@/views/automation/Schedules.vue'), meta: { title: '调度计划', icon: 'Clock', order: 5, permissions: ['automation_schedule:view'] } },
          { path: 'executions', name: 'AutomationExecutions', component: () => import('@/views/automation/Executions.vue'), meta: { title: '执行中心', icon: 'SetUp', order: 6, permissions: ['automation_execution:view'] } },
          { path: 'approvals', name: 'AutomationApprovals', component: () => import('@/views/automation/Approvals.vue'), meta: { title: '执行审批', icon: 'CircleCheckFilled', order: 7, permissions: ['automation_approval:manage'] } },
          { path: 'playbooks', name: 'AutomationPlaybooks', redirect: { path: '/automation/scripts', query: { type: 'ansible' } }, meta: { hidden: true } },
          { path: 'shell', name: 'AutomationShell', redirect: { path: '/automation/scripts', query: { type: 'shell' } }, meta: { hidden: true } },
          { path: 'python', name: 'AutomationPython', redirect: { path: '/automation/scripts', query: { type: 'python' } }, meta: { hidden: true } },
          { path: 'powershell', name: 'AutomationPowerShell', redirect: { path: '/automation/scripts', query: { type: 'powershell' } }, meta: { hidden: true } },
          { path: 'repository', name: 'AutomationRepository', redirect: { name: 'AutomationScripts' }, meta: { hidden: true } },
          { path: 'batch', name: 'AutomationBatch', redirect: { path: '/automation/executions', query: { view: 'execute' } }, meta: { hidden: true } },
          { path: 'inspection', name: 'AutomationInspection', redirect: { path: '/automation/templates', query: { type: 'inspection' } }, meta: { hidden: true } },
          { path: 'healing', name: 'AutomationHealing', redirect: { path: '/automation/templates', query: { type: 'healing' } }, meta: { hidden: true } },
          { path: 'deploy', name: 'AutomationDeploy', redirect: { path: '/automation/templates', query: { type: 'deploy' } }, meta: { hidden: true } },
          { path: 'history', name: 'AutomationHistory', redirect: { path: '/automation/executions', query: { view: 'history' } }, meta: { hidden: true } },
          { path: 'logs', name: 'AutomationLogs', redirect: { path: '/automation/executions', query: { view: 'logs' } }, meta: { hidden: true } },
          { path: 'statistics', name: 'AutomationStatistics', redirect: { name: 'AutomationOverview' }, meta: { hidden: true } }
        ]
      },
      // Operations center routes
      {
        path: 'operations',
        meta: {
          title: '主机运维',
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
          title: '平台管理',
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

  // 未登录：保留原有跳 login 逻辑。
  if (requiresAuth && !token) {
    next({ path: '/login', query: to.fullPath !== '/login' ? { redirect: to.fullPath } : undefined })
    return
  }
  if (token && useAuthStore().user?.must_change_password && to.path !== '/change-password') {
    next('/change-password')
    return
  }
  if (to.path === '/login' && token) {
    next('/dashboard')
    return
  }

  // 已登录：按路由 meta 累积权限/角色要求并校验（与侧边栏菜单过滤同一套规则）。
  if (requiresAuth && token) {
    const { canAny, isAdmin } = usePermission()
    const requiredPermissions: string[] = []
    const requiredRoles: string[] = []
    for (const record of to.matched) {
      const meta = (record.meta || {}) as RouteMeta
      if (Array.isArray(meta.permissions)) requiredPermissions.push(...meta.permissions)
      if (Array.isArray(meta.roles)) requiredRoles.push(...meta.roles)
    }

    const auth = useAuthStore()
    const roleOk = isAdmin.value || requiredRoles.length === 0 || requiredRoles.includes(auth.user?.role)
    const permissionOk = requiredPermissions.length === 0 || canAny(requiredPermissions)

    if (!roleOk || !permissionOk) {
      // dashboard 作为安全落地页始终放行，避免无权限用户陷入重定向死循环。
      if (to.path !== '/dashboard') {
        ElMessage.warning('无权限访问该页面')
        next({ path: '/dashboard' })
      } else {
        next()
      }
      return
    }
  }

  next()
})

export default router
