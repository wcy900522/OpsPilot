import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/Login.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'dashboard',
        component: () => import('@/views/Dashboard.vue'),
        meta: { title: '资源总览', icon: 'DataBoard' },
      },
      {
        path: 'resources',
        name: 'resources',
        component: () => import('@/views/Resources.vue'),
        meta: { title: '资产中心', icon: 'Coin' },
      },
      {
        path: 'accounts',
        name: 'accounts',
        component: () => import('@/views/Accounts.vue'),
        meta: { title: '云账号', icon: 'Key' },
      },
      {
        path: 'sync-tasks',
        name: 'sync-tasks',
        component: () => import('@/views/SyncTasks.vue'),
        meta: { title: '同步日志', icon: 'Refresh' },
      },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (!to.meta.public && !auth.token) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.name === 'login' && auth.token) {
    return { name: 'dashboard' }
  }
  return true
})

router.afterEach((to) => {
  const base = 'OpsPilot'
  document.title = to.meta.title ? `${to.meta.title} · ${base}` : base
})

export default router
