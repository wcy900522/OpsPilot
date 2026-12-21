import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { usePermission } from '@/composables/usePermission'
import { DASHBOARD_TITLE } from '@/constants'
import '@/styles/knowledge.css'

// Views
import Login from '@/views/Login.vue'
const Dashboard = () => import('@/views/Dashboard.vue')

// Placeholder layout for now
const DefaultLayout = () => import('@/layouts/DefaultLayout.vue')

const cloudMenuGroups = {
  data: { key: 'data', title: '数据服务', icon: 'Coin', order: 3 },
  network: { key: 'network', title: '网络与安全', icon: 'Connection', order: 4 },
  storage: { key: 'storage', title: '存储', icon: 'FolderOpened', order: 5 },
  governance: { key: 'governance', title: '资源治理', icon: 'PriceTag', order: 7 },
  operations: { key: 'operations', title: '任务与变更', icon: 'Clock', order: 8 },
}

const monitoringObjectMenuGroup = { key: 'objects', title: '监控对象', icon: 'Monitor', order: 5 }
const hostSessionMenuGroup = { key: 'sessions_audit', title: '会话与审计', icon: 'Connection', order: 3 }

export interface RouteMeta extends Record<string, any> {
  menuTitle?: string
  menuKeywords?: string[]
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
    redirect: { name: 'Dashboard' },
    meta: { requiresAuth: true },
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: Dashboard,
        meta: {
          title: DASHBOARD_TITLE,
          icon: 'Monitor',
          order: 1,
          permissions: ['dashboard:view']
        }
      },
      // CMDB routes
      {
        path: 'cmdb',
        meta: {
          menuKeywords: ['CMDB 资产'],
          title: '资产管理',
          icon: 'DataAnalysis',
          order: 2
        },
        children: [
          {
            path: 'assets',
            name: 'Assets',
            component: () => import('@/views/cmdb/Assets.vue'),
            meta: {
              menuTitle: '资产台账',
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
              menuTitle: '云账号',
              title: '云账号管理',
              icon: 'User',
              order: 2,
              roles: ['admin', 'site_viewer'],
              permissions: ['cloud_resource:view']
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
              menuTitle: '资产同步记录',
              title: '同步日志',
              icon: 'DocumentCopy',
              order: 3,
              roles: ['admin', 'site_viewer'],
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
          menuTitle: '多云资源',
          title: '云资源',
          icon: 'Cloudy',
          order: 3
        },
        children: [
          { path: 'overview', name: 'CloudResourceOverview', component: () => import('@/views/cloud-resource-center/Overview.vue'), meta: { title: '云资源概览', icon: 'DataAnalysis', order: 1, permissions: ['cloud_resource:view'] } },
          { path: 'product-catalog', name: 'CloudProductCatalog', component: () => import('@/views/cloud-resource-center/ProductCatalog.vue'), meta: { title: '产品目录', icon: 'Collection', order: 1.5, permissions: ['cloud_resource:view'] } },
          { path: 'resources', name: 'CloudResources', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '全部云资源', icon: 'Search', order: 1.25, permissions: ['cloud_resource:view'] } },
          { path: 'ecs', name: 'CloudEcs', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { menuTitle: '云主机', title: 'ECS / CVM', icon: 'Monitor', order: 2, permissions: ['cloud_resource:view'], resourceType: 'ECS' } },
          { path: 'rds', name: 'CloudRds', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { menuTitle: '云数据库（RDS）', title: 'RDS', icon: 'Coin', order: 1, permissions: ['cloud_resource:view'], resourceType: 'RDS', menuGroup: cloudMenuGroups.data } },
          { path: 'redis', name: 'CloudRedis', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: 'Redis', icon: 'Connection', order: 2, permissions: ['cloud_resource:view'], resourceType: 'REDIS', menuGroup: cloudMenuGroups.data } },
          { path: 'oss', name: 'CloudOss', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { menuTitle: '对象存储', title: 'OSS / COS', icon: 'FolderOpened', order: 1, permissions: ['cloud_resource:view'], resourceType: 'OSS', menuGroup: cloudMenuGroups.storage } },
          { path: 'lb', name: 'CloudLb', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { menuTitle: '负载均衡', title: 'SLB / CLB', icon: 'Share', order: 4, permissions: ['cloud_resource:view'], resourceType: 'LB', menuGroup: cloudMenuGroups.network } },
          { path: 'vpc', name: 'CloudVpc', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { menuTitle: '虚拟私有云（VPC）', title: 'VPC', icon: 'Connection', order: 1, permissions: ['cloud_resource:view'], resourceType: 'VPC', menuGroup: cloudMenuGroups.network } },
          { path: 'eip', name: 'CloudEip', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { menuTitle: '弹性公网 IP', title: 'EIP', icon: 'Link', order: 2, permissions: ['cloud_resource:view'], resourceType: 'EIP', menuGroup: cloudMenuGroups.network } },
          { path: 'dns', name: 'CloudDns', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { menuTitle: 'DNS 解析', title: 'DNS', icon: 'Guide', order: 5, permissions: ['cloud_resource:view'], resourceType: 'DNS', menuGroup: cloudMenuGroups.network } },
          { path: 'kubernetes', name: 'CloudKubernetes', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { menuTitle: '托管 Kubernetes 资产', title: 'K8s 集群资产', icon: 'Platform', order: 6, permissions: ['cloud_resource:view'], resourceType: 'K8S' } },
          { path: 'domains', name: 'CloudDomains', component: () => import('@/views/cloud-resource-center/Domains.vue'), meta: { menuGroup: cloudMenuGroups.network, menuTitle: '注册域名', title: '域名列表', icon: 'Link', order: 6, permissions: ['cloud_resource:view'] } },
          { path: 'security-groups', name: 'CloudSecurityGroups', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '安全组', icon: 'Lock', order: 3, permissions: ['cloud_resource:view'], resourceType: 'SECURITY_GROUP', menuGroup: cloudMenuGroups.network } },
          { path: 'disks', name: 'CloudDisks', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '云盘', icon: 'Coin', order: 2, permissions: ['cloud_resource:view'], resourceType: 'DISK', menuGroup: cloudMenuGroups.storage } },
          { path: 'snapshots', name: 'CloudSnapshots', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '快照', icon: 'Camera', order: 3, permissions: ['cloud_resource:view'], resourceType: 'SNAPSHOT', menuGroup: cloudMenuGroups.storage } },
          { path: 'images', name: 'CloudImages', component: () => import('@/views/cloud-resource-center/Resources.vue'), meta: { title: '镜像', icon: 'Picture', order: 4, permissions: ['cloud_resource:view'], resourceType: 'IMAGE', menuGroup: cloudMenuGroups.storage } },
          { path: 'tags', name: 'CloudTags', component: () => import('@/views/cloud-resource-center/Tags.vue'), meta: { menuTitle: '资源标签', title: '标签管理', icon: 'PriceTag', order: 1, permissions: ['cloud_resource:tag'], menuGroup: cloudMenuGroups.governance } },
          { path: 'monitoring', name: 'CloudMonitoring', redirect: '/monitoring/overview', meta: { title: '云监控', hidden: true, permissions: ['monitor:view'] } },
          { path: 'batch', name: 'CloudBatch', redirect: (to) => ({ name: 'CloudEcs', query: { ...to.query, mode: 'batch' } }), meta: { title: '批量操作', hidden: true, permissions: ['cloud_resource:batch'] } },
          { path: 'lifecycle', name: 'CloudLifecycle', redirect: (to) => ({ name: 'CloudTasks', query: { ...to.query, view: 'lifecycle' } }), meta: { title: '资源生命周期', hidden: true, permissions: ['cloud_task:manage'] } },
          { path: 'operations', name: 'CloudOperations', component: () => import('@/views/cloud-resource-center/Operations.vue'), meta: { menuTitle: '云资源操作记录', title: '操作记录', icon: 'DocumentCopy', order: 1, permissions: ['cloud_resource:view'], menuGroup: cloudMenuGroups.operations } },
          { path: 'tasks', name: 'CloudTasks', component: () => import('@/views/cloud-resource-center/Tasks.vue'), meta: { menuTitle: '云资源任务', title: '异步任务', icon: 'Clock', order: 2, permissions: ['cloud_task:manage'], menuGroup: cloudMenuGroups.operations } },
          { path: 'costs', name: 'CloudCosts', redirect: (to) => ({ name: 'FinOpsCostAnalysis', query: to.query }), meta: { title: '成本分析', hidden: true, permissions: ['finops:cost_read'] } },
          { path: 'providers', name: 'CloudProviders', component: () => import('@/views/cloud-resource-center/Providers.vue'), meta: { menuTitle: '云厂商适配器', title: '云适配器', icon: 'Setting', order: 9, permissions: ['cloud_provider:manage'] } },
          { path: 'topology', name: 'CloudTopology', component: () => import('@/views/cloud-resource-center/Topology.vue'), meta: { menuTitle: '云资源归属拓扑', title: '资源关系拓扑', icon: 'Share', order: 2, permissions: ['cloud_resource:view'], menuGroup: cloudMenuGroups.governance } },
          { path: 'history', name: 'CloudHistory', component: () => import('@/views/cloud-resource-center/History.vue'), meta: { menuTitle: '资源变更记录', title: '资源变更历史', icon: 'Clock', order: 3, permissions: ['cloud_resource:view'], menuGroup: cloudMenuGroups.operations } },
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
              menuTitle: '应用列表',
              permissions: ['app:read'],
              title: '应用管理',
              icon: 'List',
              order: 2
            }
          },
          {
            path: 'environments',
            name: 'Environments',
            component: () => import('@/views/applications/Environments.vue'),
            meta: {
              menuTitle: '应用环境',
              permissions: ['app:read'],
              title: '环境管理',
              icon: 'Management',
              order: 3
            }
          },
          {
            path: 'topology',
            name: 'Topology',
            component: () => import('@/views/applications/Topology.vue'),
            meta: {
              permissions: ['app:read'],
              title: '应用拓扑',
              icon: 'Share',
              order: 4
            }
          },
          { path: 'business-systems', name: 'BusinessSystems', component: () => import('@/views/applications/BusinessSystems.vue'), meta: { title: '业务系统', icon: 'Management', order: 1, permissions: ['app:read'] } },
          {
            path: 'architecture',
            name: 'ApplicationArchitecture',
            component: () => import('@/views/applications/Architecture.vue'),
            meta: {
              title: '资源架构与归属',
              icon: 'Connection',
              order: 5,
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
          menuTitle: '云成本治理',
          title: 'FinOps 云成本',
          icon: 'Money',
          order: 4.5
        },
        children: [
          { path: 'overview', name: 'FinOpsOverview', component: () => import('@/views/finops/Overview.vue'), meta: { title: '成本总览', icon: 'DataAnalysis', order: 1, permissions: ['finops:overview'] } },
          { path: 'cost-analysis', name: 'FinOpsCostAnalysis', component: () => import('@/views/finops/CostAnalysis.vue'), meta: { title: '费用分析', icon: 'TrendCharts', order: 2, permissions: ['finops:cost_read'] } },
          { path: 'business-costs', name: 'FinOpsBusinessCosts', component: () => import('@/views/finops/BusinessCosts.vue'), meta: { title: '业务系统成本', icon: 'PieChart', order: 4, permissions: ['finops:cost_read'] } },
          { path: 'billing', name: 'FinOpsBilling', component: () => import('@/views/finops/Billing.vue'), meta: { title: '账单与分摊', icon: 'Tickets', order: 3, permissions: ['finops:cost_read'] } },
          { path: 'efficiency', name: 'FinOpsEfficiency', component: () => import('@/views/finops/Efficiency.vue'), meta: { title: '资源效率', icon: 'TrendCharts', order: 5, permissions: ['finops:recommendation_read'] } },
          { path: 'optimization', name: 'FinOpsOptimization', component: () => import('@/views/finops/Optimization.vue'), meta: { menuTitle: '优化闭环', title: '优化执行', icon: 'CircleCheck', order: 6, permissions: ['finops:recommendation_read'] } },
          { path: 'governance', name: 'FinOpsGovernance', component: () => import('@/views/finops/Governance.vue'), meta: { title: '预算与治理配置', icon: 'SetUp', order: 7, permissions: ['finops:governance_manage'] } },
        ]
      },
      // CI/CD routes
      {
        path: 'cicd',
        meta: {
          menuTitle: '持续交付',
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
              menuTitle: 'CI/CD 平台接入',
              roles: ['admin', 'operator'],
              title: 'CI平台管理',
              icon: 'Setting',
              order: 6
            }
          },
          {
            path: 'pipelines',
            name: 'Pipelines',
            component: () => import('@/views/cicd/Pipelines.vue'),
            meta: {
              menuTitle: '流水线',
              requiresAuth: true,
              title: '流水线管理',
              icon: 'Connection',
              order: 1
            }
          },
          {
            path: 'releases',
            name: 'Releases',
            component: () => import('@/views/cicd/Releases.vue'),
            meta: {
              requiresAuth: true,
              title: '发布工作台',
              icon: 'Upload',
              order: 2
            }
          },
          {
            path: 'approvals',
            name: 'Approvals',
            component: () => import('@/views/cicd/Approvals.vue'),
            meta: {
              menuTitle: '发布审批',
              requiresAuth: true,
              title: '审批管理',
              icon: 'CircleCheckFilled',
              order: 3
            }
          },
          {
            path: 'history',
            name: 'History',
            redirect: (to) => ({ name: 'Releases', query: { ...to.query, view: to.query.view || (to.query.status ? 'all' : 'finished') }, hash: to.hash }),
            meta: {
              title: '发布历史',
              hidden: true,
              icon: 'Clock',
              order: 5
            }
          },
          {
            path: 'rollback',
            name: 'Rollback',
            component: () => import('@/views/cicd/Rollback.vue'),
            meta: {
              menuTitle: '发布回滚',
              requiresAuth: true,
              title: '回滚管理',
              icon: 'RefreshLeft',
              order: 4
            }
          },
          {
            path: 'statistics',
            name: 'Statistics',
            component: () => import('@/views/cicd/Statistics.vue'),
            meta: {
              requiresAuth: true,
              title: '发布统计',
              icon: 'DataAnalysis',
              order: 5
            }
          }
        ]
      },
      // Kubernetes routes
      {
        path: 'kubernetes',
        meta: {
          menuKeywords: ['K8s'],
          title: '容器平台',
          icon: 'Platform',
          order: 6
        },
        children: [
          {
            path: 'overview',
            name: 'K8sOverview',
            component: () => import('@/views/kubernetes/KubernetesOverview.vue'),
            meta: { menuTitle: 'Kubernetes 概览', title: 'Kubernetes概览', icon: 'DataAnalysis', order: 1, permissions: ['k8s:read'] }
          },
          {
            path: 'clusters',
            name: 'Clusters',
            component: () => import('@/views/kubernetes/Clusters.vue'),
            meta: { menuTitle: '集群', title: '集群管理', icon: 'Monitor', order: 2, permissions: ['k8s:read'] }
          },
          {
            path: 'nodes',
            name: 'K8sNodes',
            component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'),
            meta: { menuTitle: '节点', title: '节点管理', icon: 'Cpu', order: 3, permissions: ['k8s:read'], k8sResource: 'nodes' }
          },
          {
            path: 'namespaces',
            name: 'Namespaces',
            component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'),
            meta: { menuTitle: '命名空间', title: 'Namespace管理', icon: 'FolderOpened', order: 4, permissions: ['k8s:read'], k8sResource: 'namespaces' }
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
            meta: { menuTitle: '配置与密钥', title: '配置中心', icon: 'SetUp', order: 8, permissions: ['k8s:read'] },
            children: [
              { path: 'configmaps', name: 'K8sConfigMaps', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'ConfigMap', icon: 'Document', order: 1, permissions: ['k8s:read'], k8sResource: 'configmaps' } },
              { path: 'secrets', name: 'K8sSecrets', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'), meta: { title: 'Secret', icon: 'Key', order: 2, permissions: ['k8s:read'], k8sResource: 'secrets' } }
            ]
          },
          {
            path: 'helm',
            name: 'Helm',
            component: () => import('@/views/kubernetes/KubernetesHelm.vue'),
            meta: { menuTitle: 'Helm 发布', title: 'Helm Releases', icon: 'Coin', order: 9, permissions: ['k8s:read'] }
          },
          {
            path: 'argocd',
            name: 'ArgoCD',
            component: () => import('@/views/kubernetes/KubernetesArgoCD.vue'),
            meta: { menuTitle: 'Argo CD', title: 'ArgoCD', icon: 'Compass', order: 10, permissions: ['k8s:read'] }
          },
          {
            path: 'events', name: 'K8sEvents', component: () => import('@/views/kubernetes/KubernetesResourceExplorer.vue'),
            meta: { menuTitle: '集群事件', title: 'Events', icon: 'Bell', order: 11, permissions: ['k8s:read'], k8sResource: 'events' }
          },
          {
            path: 'discovery', name: 'K8sDiscovery', component: () => import('@/views/kubernetes/KubernetesDiscovery.vue'),
            meta: { title: '资源发现与同步', icon: 'RefreshRight', order: 12, permissions: ['k8s:read'] }
          },
          {
            path: 'access-grants', name: 'K8sAccessGrants', component: () => import('@/views/kubernetes/KubernetesAccessGrants.vue'),
            meta: { menuTitle: '集群访问授权', title: '访问授权', icon: 'Key', order: 13, permissions: ['k8s:scope_manage'] }
          },
          {
            path: 'exec-audit', name: 'K8sExecAudit', component: () => import('@/views/kubernetes/KubernetesExecAudit.vue'),
            meta: { menuTitle: '容器终端审计', title: '终端审计', icon: 'View', order: 14, permissions: ['k8s:exec_audit'] }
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
          menuTitle: '监控告警',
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
            meta: { menuGroup: monitoringObjectMenuGroup, title: '主机监控', icon: 'Monitor', order: 1, permissions: ['monitor:view'], monitorObjectType: 'hosts' }
          },
          {
            path: 'kubernetes',
            name: 'MonitoringKubernetes',
            component: () => import('@/views/monitoring/Objects.vue'),
            meta: { menuGroup: monitoringObjectMenuGroup, menuTitle: 'Kubernetes 监控', title: 'Kubernetes监控', icon: 'Platform', order: 2, permissions: ['monitor:view'], monitorObjectType: 'kubernetes' }
          },
          {
            path: 'applications',
            name: 'MonitoringApplications',
            component: () => import('@/views/monitoring/Objects.vue'),
            meta: { menuGroup: monitoringObjectMenuGroup, title: '应用监控', icon: 'Box', order: 3, permissions: ['monitor:view'], monitorObjectType: 'applications' }
          },
          {
            path: 'databases',
            name: 'MonitoringDatabases',
            component: () => import('@/views/monitoring/Targets.vue'),
            meta: { menuGroup: monitoringObjectMenuGroup, title: '数据库监控', icon: 'Coin', order: 4, permissions: ['monitor:view'], targetType: 'database' }
          },
          {
            path: 'middleware',
            name: 'MonitoringMiddleware',
            component: () => import('@/views/monitoring/Targets.vue'),
            meta: { menuGroup: monitoringObjectMenuGroup, title: '中间件监控', icon: 'Connection', order: 5, permissions: ['monitor:view'], targetType: 'middleware' }
          },
          {
            path: 'custom',
            name: 'MonitoringCustom',
            component: () => import('@/views/monitoring/Targets.vue'),
            meta: { menuGroup: monitoringObjectMenuGroup, title: '自定义监控', icon: 'Operation', order: 6, permissions: ['monitor:view'], targetType: 'custom' }
          },
          {
            path: 'certificates',
            name: 'MonitoringCertificates',
            component: () => import('@/views/monitoring/Certificates.vue'),
            meta: { title: '域名 SSL 证书', icon: 'Lock', order: 6, permissions: ['monitor:view'] }
          },
          {
            path: 'dashboards',
            name: 'MonitoringDashboards',
            component: () => import('@/views/monitoring/Dashboards.vue'),
            meta: { menuTitle: '监控看板', title: 'Dashboard', icon: 'Grid', order: 7, permissions: ['dashboard:view'] }
          },
          {
            path: 'alerts',
            name: 'MonitoringAlerts',
            component: () => import('@/views/monitoring/Alerts.vue'),
            meta: { menuTitle: '告警事件', title: '告警中心', icon: 'Bell', order: 2, permissions: ['alert:view'] }
          },
          {
            path: 'alert-rules',
            name: 'MonitoringAlertRules',
            component: () => import('@/views/monitoring/AlertRules.vue'),
            meta: { title: '告警规则', icon: 'SetUp', order: 3, permissions: ['alert:view'] }
          },
          {
            path: 'notifications',
            name: 'MonitoringNotifications',
            component: () => import('@/views/monitoring/Notifications.vue'),
            meta: { title: '通知渠道', icon: 'Message', order: 4, permissions: ['notification:manage'] }
          },
          {
            path: 'sla',
            name: 'MonitoringSla',
            component: () => import('@/views/monitoring/Sla.vue'),
            meta: { menuTitle: 'SLA 统计', title: 'SLA统计', icon: 'Histogram', order: 8, permissions: ['sla:view'] }
          },
          {
            path: 'settings',
            name: 'MonitoringSettings',
            component: () => import('@/views/monitoring/Settings.vue'),
            meta: { menuTitle: '监控数据源', title: '监控设置', icon: 'Setting', order: 9, permissions: ['monitor:edit'] }
          }
        ]
      },
      // Log center routes
      {
        path: 'log-center',
        meta: {
          menuTitle: '日志审计',
          title: '日志与审计',
          icon: 'Document',
          order: 8
        },
        children: [
          { path: 'overview', name: 'LogOverview', component: () => import('@/views/log-center/Overview.vue'), meta: { title: '日志概览', icon: 'DataAnalysis', order: 1, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'search', name: 'LogSearch', component: () => import('@/views/log-center/Search.vue'), meta: { title: '日志检索', icon: 'Search', order: 2, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'sources', name: 'LogSources', component: () => import('@/views/log-center/Sources.vue'), meta: { menuTitle: '日志源', title: '日志源管理', icon: 'Connection', order: 3, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'linux', name: 'LinuxLogs', redirect: to => ({ name: 'LogSources', query: { ...to.query, source_type: 'linux' }, hash: to.hash }), meta: { title: 'Linux日志源', hidden: true, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'windows', name: 'WindowsLogs', redirect: to => ({ name: 'LogSources', query: { ...to.query, source_type: 'windows' }, hash: to.hash }), meta: { title: 'Windows日志源', hidden: true, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'kubernetes', name: 'KubernetesLogs', redirect: to => ({ name: 'LogSources', query: { ...to.query, source_type: 'kubernetes' }, hash: to.hash }), meta: { title: 'Kubernetes日志源', hidden: true, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'applications', name: 'ApplicationLogs', redirect: to => ({ name: 'LogSources', query: { ...to.query, source_type: 'application' }, hash: to.hash }), meta: { title: '应用日志源', hidden: true, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'audit', name: 'UnifiedAuditLogs', component: () => import('@/views/log-center/Audit.vue'), meta: { menuTitle: '统一审计', title: '审计日志', icon: 'DocumentCopy', order: 4, permissions: ['audit:read', 'ops:audit:read', 'ops:audit_read'] } },
          { path: 'fulltext', name: 'LogFulltext', redirect: (to) => ({ name: 'LogSearch', query: to.query }), meta: { title: '全文搜索', hidden: true, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'analysis', name: 'LogAnalysis', redirect: to => ({ name: 'LogSearch', query: to.query, hash: to.hash }), meta: { title: '日志分析', hidden: true, roles: ['admin'], permissions: ['log:view'] } },
          { path: 'archives', name: 'LogArchives', component: () => import('@/views/log-center/Archives.vue'), meta: { title: '日志归档', icon: 'FolderOpened', order: 5, permissions: ['log_archive:manage'] } },
          { path: 'settings', name: 'LogSettings', component: () => import('@/views/log-center/Settings.vue'), meta: { menuTitle: '日志接入配置', title: '日志配置', icon: 'Setting', order: 6, roles: ['admin'], permissions: ['log_provider:manage'] } }
        ]
      },
      // Automation center routes
      {
        path: 'automation',
        meta: {
          menuTitle: '自动化运维',
          title: '自动化',
          icon: 'Operation',
          order: 9
        },
        children: [
          { path: 'overview', name: 'AutomationOverview', component: () => import('@/views/automation/Overview.vue'), meta: { title: '自动化概览', icon: 'DataAnalysis', order: 1, permissions: ['automation:view'] } },
          { path: 'scripts', name: 'AutomationScripts', component: () => import('@/views/automation/Scripts.vue'), meta: { title: '脚本库', icon: 'Folder', order: 2, permissions: ['automation_script:view'] } },
          { path: 'jobs', name: 'AutomationJobs', component: () => import('@/views/automation/Jobs.vue'), meta: { menuTitle: '运维作业', title: '作业工作台', icon: 'Grid', order: 4, permissions: ['automation_job:view'] } },
          { path: 'templates', name: 'AutomationTemplates', component: () => import('@/views/automation/Templates.vue'), meta: { title: '场景模板', icon: 'Tickets', order: 3, permissions: ['automation_template:view'] } },
          { path: 'schedules', name: 'AutomationSchedules', component: () => import('@/views/automation/Schedules.vue'), meta: { title: '调度计划', icon: 'Clock', order: 5, permissions: ['automation_schedule:view'] } },
          { path: 'executions', name: 'AutomationExecutions', component: () => import('@/views/automation/Executions.vue'), meta: { menuTitle: '作业执行', title: '执行中心', icon: 'SetUp', order: 7, permissions: ['automation_execution:view'] } },
          { path: 'approvals', name: 'AutomationApprovals', component: () => import('@/views/automation/Approvals.vue'), meta: { title: '执行审批', icon: 'CircleCheckFilled', order: 6, permissions: ['automation_approval:manage'] } },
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
              permissions: ['ops:read'],
              title: '主机工作台',
              icon: 'Monitor',
              order: 1
            }
          },
          {
            path: 'management',
            name: 'ServerManagement',
            redirect: to => ({ name: 'OpsResources', query: to.query, hash: to.hash }),
            meta: {
              hidden: true,
              permissions: ['ops:read'],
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
              permissions: ['ops:file_manage'],
              title: '文件管理',
              icon: 'Folder',
              order: 2
            }
          },
          {
            path: 'rdp/:resourceId',
            name: 'OpsRdpDesktop',
            component: () => import('@/views/operations/RdpDesktop.vue'),
            meta: { title: 'Windows 远程桌面', hidden: true, permissions: ['ops:windows_manage'] }
          },
          {
            path: 'ssh-terminal',
            name: 'OpsSshTerminal',
            component: () => import('@/views/operations/SshTerminal.vue'),
            meta: {
              permissions: ['ops:terminal_connect'],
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
              menuGroup: hostSessionMenuGroup,
              permissions: ['ops:audit_read'],
              title: '命令审计',
              icon: 'DocumentCopy',
              order: 2
            }
          },
          {
            path: 'login-audit',
            name: 'OpsLoginAudit',
            component: () => import('@/views/operations/LoginAudit.vue'),
            meta: {
              menuGroup: hostSessionMenuGroup,
              permissions: ['ops:audit_read'],
              title: '登录审计',
              icon: 'DocumentCopy',
              order: 3
            }
          },
          {
            path: 'sessions',
            name: 'OpsSessions',
            component: () => import('@/views/operations/SessionManagement.vue'),
            meta: {
              menuGroup: hostSessionMenuGroup,
              menuTitle: '在线会话',
              permissions: ['ops:session_manage'],
              title: '会话管理',
              icon: 'Connection',
              order: 1
            }
          },
          {
            path: 'replay',
            name: 'OpsReplay',
            component: () => import('@/views/operations/SessionReplay.vue'),
            meta: {
              menuGroup: hostSessionMenuGroup,
              permissions: ['ops:audit_read'],
              title: '会话回放',
              icon: 'VideoPlay',
              order: 4
            }
          },
          {
            path: 'permissions',
            name: 'OpsPermissions',
            component: () => import('@/views/operations/PermissionGrant.vue'),
            meta: {
              menuTitle: '主机访问授权',
              roles: ['admin'],
              title: '权限授权',
              icon: 'Lock',
              order: 5
            }
          },
          {
            path: 'statistics',
            name: 'OpsStatistics',
            component: () => import('@/views/operations/Statistics.vue'),
            meta: {
              menuTitle: '主机运维统计',
              permissions: ['ops:read'],
              title: '运维统计',
              icon: 'DataAnalysis',
              order: 4
            }
          },
          {
            path: 'windows-commands',
            name: 'OpsWindowsCommands',
            component: () => import('@/views/operations/WindowsCommandAudit.vue'),
            meta: {
              permissions: ['ops:audit_read'],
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
              permissions: ['ops:windows_manage'],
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
              permissions: ['ops:audit_read'],
              title: 'Windows文件审计',
              icon: 'DocumentCopy',
              order: 12,
              hidden: true
            }
          }
        ]
      },
      // Knowledge Center shares the platform shell and permission metadata.
      {
        path: 'knowledge',
        redirect: '/knowledge/overview',
        meta: { menuTitle: '文档与知识库', title: 'Knowledge Center', icon: 'Reading', order: 10.5, permissions: ['knowledge:read'], menuKeywords: ['knowledge', '知识', '文档'] },
        children: [
          { path: 'overview', name: 'KnowledgeHome', component: () => import('@/views/knowledge/KnowledgeHome.vue'), meta: { title: '知识首页', icon: 'Reading', order: 1, permissions: ['knowledge:read'] } },
          { path: 'spaces', name: 'KnowledgeSpaces', component: () => import('@/views/knowledge/KnowledgeSpaces.vue'), meta: { title: '知识空间', icon: 'Collection', order: 2, permissions: ['knowledge:read'] } },
          { path: 'spaces/:id', name: 'KnowledgeSpace', component: () => import('@/views/knowledge/KnowledgeSpace.vue'), meta: { title: '知识空间详情', hidden: true, permissions: ['knowledge:read'] } },
          { path: 'documents', name: 'KnowledgeDocuments', component: () => import('@/views/knowledge/KnowledgeDocuments.vue'), meta: { title: '全部文档', icon: 'Document', order: 3, knowledgeMode: 'all', permissions: ['knowledge:read'] } },
          { path: 'mine', name: 'KnowledgeMine', component: () => import('@/views/knowledge/KnowledgeDocuments.vue'), meta: { title: '我的文档', icon: 'Edit', order: 4, knowledgeMode: 'mine', permissions: ['knowledge:read'] } },
          { path: 'favorites', name: 'KnowledgeFavorites', component: () => import('@/views/knowledge/KnowledgeDocuments.vue'), meta: { title: '我的收藏', icon: 'Star', order: 5, knowledgeMode: 'favorites', permissions: ['knowledge:read'] } },
          { path: 'templates', name: 'KnowledgeTemplates', component: () => import('@/views/knowledge/KnowledgeTemplates.vue'), meta: { title: '文档模板', icon: 'DocumentCopy', order: 6, permissions: ['knowledge:read'] } },
          { path: 'governance', name: 'KnowledgeGovernance', component: () => import('@/views/knowledge/KnowledgeDocuments.vue'), meta: { title: '知识治理', icon: 'Checked', order: 7, knowledgeMode: 'review', permissions: ['knowledge:read'] } },
          { path: 'trash', name: 'KnowledgeTrash', component: () => import('@/views/knowledge/KnowledgeDocuments.vue'), meta: { title: '回收站', hidden: true, knowledgeMode: 'trash', permissions: ['knowledge:publish'] } },
          { path: 'search', name: 'KnowledgeSearch', component: () => import('@/views/knowledge/KnowledgeDocuments.vue'), meta: { title: '知识搜索', hidden: true, knowledgeMode: 'search', permissions: ['knowledge:read'] } },
          { path: 'documents/new', name: 'KnowledgeNew', component: () => import('@/views/knowledge/KnowledgeDocuments.vue'), meta: { title: '新建文档', hidden: true, knowledgeMode: 'new', permissions: ['knowledge:write'] } },
          { path: 'documents/:id', name: 'KnowledgeDocument', component: () => import('@/views/knowledge/KnowledgeDocument.vue'), meta: { title: '文档阅读', hidden: true, permissions: ['knowledge:read'] } },
          { path: 'documents/:id/edit', name: 'KnowledgeEdit', component: () => import('@/views/knowledge/KnowledgeDocument.vue'), meta: { title: '文档编辑', hidden: true, knowledgeMode: 'edit', permissions: ['knowledge:write'] } },
          { path: 'documents/:id/review', name: 'KnowledgeReview', component: () => import('@/views/knowledge/KnowledgeDocument.vue'), meta: { title: '复核文档', hidden: true, knowledgeMode: 'review', permissions: ['knowledge:publish'] } },
          { path: 'documents/:id/versions', name: 'KnowledgeVersions', component: () => import('@/views/knowledge/KnowledgeDocument.vue'), meta: { title: '版本历史', hidden: true, knowledgeMode: 'versions', permissions: ['knowledge:read'] } },
        ]
      },
      // System routes
      {
        path: 'system',
        meta: {
          menuTitle: '系统管理',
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
              menuTitle: '用户',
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
              menuTitle: '角色',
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
              menuTitle: '权限',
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
              hidden: true,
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
