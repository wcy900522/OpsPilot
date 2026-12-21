<template>
  <el-container class="layout">
    <!-- 顶部导航栏 -->
    <el-header class="top-header">
      <div class="header-left">
        <div class="logo-brand">
          <span class="logo-icon">ICH</span>
          <span class="logo-text">InfraControlHub</span>
        </div>
        <div class="breadcrumb-wrap">
          <el-breadcrumb separator-class="el-icon-arrow-right" class="breadcrumb">
            <el-breadcrumb-item>多云资源管理</el-breadcrumb-item>
            <el-breadcrumb-item>{{ currentTitle }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>
      </div>
      <div class="header-right">
        <div class="search-wrap">
          <el-input
            v-model="searchInput"
            placeholder="搜索资源、账号..."
            prefix-icon="Search"
            clearable
            class="search-input"
          />
        </div>
        <el-dropdown @command="onCommand" class="user-dropdown">
          <div class="user-info">
            <el-avatar :size="32" class="avatar">
              {{ (user?.username || 'U').charAt(0).toUpperCase() }}
            </el-avatar>
            <span class="username">{{ user?.username || '用户' }}</span>
            <el-icon class="dropdown-icon"><ArrowDown /></el-icon>
          </div>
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
      </div>
    </el-header>

    <el-container class="main-container">
      <!-- 左侧菜单 -->
      <el-aside class="sidebar" :width="collapsed ? '70px' : '220px'">
        <div class="sidebar-header">
          <el-icon class="collapse-btn" @click="collapsed = !collapsed">
            <Component :is="collapsed ? 'Expand' : 'Fold'" />
          </el-icon>
          <span v-if="!collapsed" class="sidebar-title">导航</span>
        </div>
        <el-menu
          :default-active="activeMenu"
          :collapse="collapsed"
          :collapse-transition="false"
          background-color="transparent"
          text-color="var(--menu-text)"
          active-text-color="var(--menu-text-active)"
          router
          class="sidebar-menu"
        >
          <el-menu-item
            v-for="item in menuItems"
            :key="item.name"
            :index="item.path"
            class="menu-item"
          >
            <el-icon class="menu-icon"><component :is="item.icon" /></el-icon>
            <template #title>{{ item.title }}</template>
          </el-menu-item>
        </el-menu>
      </el-aside>

      <!-- 内容区 -->
      <el-main class="main-content">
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
import { ArrowDown, SwitchButton } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const collapsed = ref(false)
const searchInput = ref('')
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
        router.replace({ path: '/login' })
      })
  }
}
</script>

<style scoped>
.layout {
  height: 100vh;
  background-color: var(--bg-page);
  display: flex;
  flex-direction: column;
}

/* 顶部导航栏 */
.top-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 60px;
  background-color: rgba(21, 28, 38, 0.96);
  border-bottom: 1px solid var(--divider);
  padding: 0 24px;
  z-index: 1000;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.16);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 24px;
  flex: 1;
}

.logo-brand {
  display: flex;
  align-items: center;
  gap: 8px;
  white-space: nowrap;
  padding-right: 24px;
  border-right: 1px solid var(--divider);
}

.logo-icon {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, var(--color-primary), var(--color-accent));
  color: #fff;
  font-size: 10px;
  font-weight: 800;
  box-shadow: 0 10px 24px rgba(47, 125, 246, 0.28);
}

.logo-text {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
}

.breadcrumb-wrap {
  flex: 1;
  min-width: 0;
}

.breadcrumb {
  color: var(--text-tertiary);
}

.breadcrumb :deep(.is-last) {
  color: var(--text-secondary);
}

.header-right {
  display: flex;
  align-items: center;
  gap: 20px;
}

.search-wrap {
  width: 240px;
}

.user-dropdown {
  cursor: pointer;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-primary);
}

.avatar {
  background: linear-gradient(135deg, var(--color-primary), var(--color-accent));
  color: #fff;
}

.username {
  font-size: 13px;
}

.dropdown-icon {
  color: var(--text-tertiary);
  font-size: 12px;
  margin-left: 4px;
}

/* 左侧菜单 */
.sidebar {
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.025), transparent 180px),
    var(--menu-bg);
  border-right: 1px solid var(--menu-border);
  transition: width 0.3s;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.sidebar-header {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 60px;
  border-bottom: 1px solid var(--divider);
  padding: 0 12px;
  gap: 8px;
}

.collapse-btn {
  font-size: 18px;
  cursor: pointer;
  color: var(--text-tertiary);
  transition: color 0.2s;
  padding: 6px;
}

.collapse-btn:hover {
  color: var(--text-primary);
  background: rgba(47, 125, 246, 0.1);
  border-radius: var(--radius);
}

.sidebar-title {
  font-size: 12px;
  color: var(--text-tertiary);
  text-transform: uppercase;
  font-weight: 600;
  letter-spacing: 0.5px;
}

.sidebar-menu {
  flex: 1;
  border: none;
  background: transparent;
  padding: 8px 4px;
  overflow-y: auto;
}

.menu-item {
  height: 44px;
  line-height: 44px;
  margin: 0;
  padding: 0 12px !important;
  border-radius: 6px;
  margin-bottom: 4px;
  transition: all 0.2s;
  color: var(--menu-text);
}

.menu-item:hover {
  background-color: var(--menu-bg-hover);
  color: var(--menu-text-hover);
}

.menu-item.is-active {
  background: var(--menu-bg-active);
  color: var(--menu-text-active);
  border-left: 3px solid var(--color-primary);
  padding-left: 9px !important;
}

.menu-icon {
  margin-right: 12px;
  font-size: 16px;
}

/* 主内容区 */
.main-content {
  flex: 1;
  background:
    linear-gradient(180deg, rgba(47, 125, 246, 0.045), transparent 260px),
    var(--bg-page);
  overflow-y: auto;
  padding: 0;
}

/* 过渡动画 */
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

/* 响应式 */
@media (max-width: 768px) {
  .breadcrumb-wrap {
    display: none;
  }

  .search-wrap {
    width: 160px;
  }

  .sidebar {
    position: absolute;
    left: 0;
    top: 60px;
    height: calc(100vh - 60px);
    z-index: 100;
    box-shadow: 2px 0 8px rgba(0, 0, 0, 0.5);
  }

  .menu-item {
    padding: 0 12px !important;
  }
}
</style>
