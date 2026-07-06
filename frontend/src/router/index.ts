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
      // Application routes
      {
        path: 'applications',
        meta: {
          title: '应用中心',
          icon: 'Box',
          order: 3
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
          order: 4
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
          order: 5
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
      // Operations center routes
      {
        path: 'operations',
        meta: {
          title: '运维中心',
          icon: 'Tools',
          order: 6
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
          order: 7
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
