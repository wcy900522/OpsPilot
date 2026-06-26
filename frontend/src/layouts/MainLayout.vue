<template>
  <el-container class="layout">
    <el-aside :width="collapsed ? '64px' : '220px'" class="sidebar">
      <div class="brand">
        <span class="logo">☁️</span>
        <span v-show="!collapsed" class="brand-text">OpsPilot</span>
      </div>
      <el-menu
        :default-active="activeMenu"
        :collapse="collapsed"
        :collapse-transition="false"
        background-color="transparent"
        text-color="rgba(194,208,232,0.8)"
        active-text-color="#fff"
        router
      >
        <el-menu-item
          v-for="item in menuItems"
          :key="item.name"
          :index="item.path"
        >
          <el-icon><component :is="item.icon" /></el-icon>
          <template #title>{{ item.title }}</template>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="header">
        <el-icon class="collapse-btn" @click="collapsed = !collapsed">
          <Fold v-if="!collapsed" />
          <Expand v-else />
        </el-icon>
        <el-breadcrumb separator="/" class="grow">
          <el-breadcrumb-item>多云资源管理平台</el-breadcrumb-item>
          <el-breadcrumb-item>{{ currentTitle }}</el-breadcrumb-item>
        </el-breadcrumb>

        <el-dropdown @command="onCommand">
          <span class="user">
            <el-avatar :size="28" class="avatar">
              {{ (user?.username || 'U').charAt(0).toUpperCase() }}
            </el-avatar>
            <span class="username">{{ user?.username || '用户' }}</span>
            <el-tag v-if="user?.role" size="small" effect="plain">{{ roleLabel }}</el-tag>
            <el-icon><ArrowDown /></el-icon>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="profile" disabled>
                {{ user?.username }}（{{ roleLabel }}）
              </el-dropdown-item>
              <el-dropdown-item command="logout" divided>
                <el-icon><SwitchButton /></el-icon> 退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </el-header>

      <el-main class="main">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const collapsed = ref(false)
const user = computed(() => auth.user)

const ROLE_LABELS = { admin: '管理员', operator: '运维', viewer: '只读' }
const roleLabel = computed(() => ROLE_LABELS[user.value?.role] || user.value?.role || '')

const menuItems = [
  { name: 'dashboard', path: '/dashboard', title: '资源总览', icon: 'DataBoard' },
  { name: 'resources', path: '/resources', title: '资产中心', icon: 'Coin' },
  { name: 'accounts', path: '/accounts', title: '云账号', icon: 'Key' },
  { name: 'sync-tasks', path: '/sync-tasks', title: '同步日志', icon: 'Refresh' },
]

const activeMenu = computed(() => route.path)
const currentTitle = computed(() => route.meta.title || '')

async function onCommand(command) {
  if (command === 'logout') {
    await ElMessageBox.confirm('确定要退出登录吗？', '提示', {
      type: 'warning',
      confirmButtonText: '退出',
      cancelButtonText: '取消',
    }).catch(() => 'cancel')
      .then(async (action) => {
        if (action === 'cancel') return
        await auth.logout()
        router.replace({ name: 'login' })
      })
  }
}
</script>

<style scoped>
.layout {
  height: 100vh;
}
.sidebar {
  position: relative;
  background: linear-gradient(180deg, rgba(13, 20, 38, 0.96), rgba(8, 12, 24, 0.96));
  border-right: 1px solid var(--panel-border);
  transition: width 0.2s;
  overflow-x: hidden;
}
/* glowing right edge */
.sidebar::after {
  content: '';
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: 1px;
  background: linear-gradient(180deg, transparent, rgba(0, 212, 255, 0.5), transparent);
}
.sidebar :deep(.el-menu) {
  border-right: none;
  background: transparent;
}
.sidebar :deep(.el-menu-item) {
  color: var(--txt-muted);
  margin: 4px 10px;
  border-radius: 10px;
  height: 46px;
  transition: all 0.2s ease;
}
.sidebar :deep(.el-menu-item:hover) {
  color: var(--txt-strong);
  background: rgba(0, 212, 255, 0.08);
}
.sidebar :deep(.el-menu-item.is-active) {
  color: #fff;
  background: linear-gradient(90deg, rgba(0, 212, 255, 0.22), rgba(47, 123, 255, 0.1));
  box-shadow: inset 0 0 0 1px rgba(0, 212, 255, 0.35), 0 0 18px rgba(0, 212, 255, 0.18);
}
/* neon active indicator bar */
.sidebar :deep(.el-menu-item.is-active)::before {
  content: '';
  position: absolute;
  left: 2px;
  top: 50%;
  transform: translateY(-50%);
  width: 3px;
  height: 22px;
  border-radius: 2px;
  background: linear-gradient(180deg, var(--tech-cyan), var(--tech-blue));
  box-shadow: var(--glow-cyan);
}
.brand {
  height: 56px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 18px;
  color: var(--txt-strong);
  font-weight: 700;
  font-size: 18px;
  letter-spacing: 1px;
  white-space: nowrap;
  border-bottom: 1px solid var(--panel-border);
}
.brand-text {
  background: linear-gradient(90deg, #eaf2ff, #00d4ff);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
}
.logo {
  font-size: 24px;
  filter: drop-shadow(0 0 8px rgba(0, 212, 255, 0.6));
  animation: pulse-glow 3.5s ease-in-out infinite;
}
.header {
  display: flex;
  align-items: center;
  gap: 16px;
  background: rgba(13, 20, 38, 0.7);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--panel-border);
  box-shadow: 0 1px 0 rgba(0, 212, 255, 0.15);
}
.collapse-btn {
  font-size: 20px;
  cursor: pointer;
  color: var(--txt-muted);
  transition: color 0.2s;
}
.collapse-btn:hover {
  color: var(--tech-cyan);
}
.grow {
  flex: 1;
}
.header :deep(.el-breadcrumb__inner) {
  color: var(--txt-muted);
}
.header :deep(.el-breadcrumb__item:last-child .el-breadcrumb__inner) {
  color: var(--txt-strong);
}
.user {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  outline: none;
  color: var(--txt);
}
.avatar {
  background: linear-gradient(135deg, var(--tech-blue), var(--tech-cyan));
  color: #fff;
  box-shadow: 0 0 14px rgba(0, 212, 255, 0.4);
}
.username {
  font-size: 14px;
}
.main {
  background: transparent;
  padding: 0;
  overflow-y: auto;
}
/* route transition: fade + slight rise */
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.22s ease, transform 0.22s ease;
}
.fade-enter-from {
  opacity: 0;
  transform: translateY(10px);
}
.fade-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
</style>
