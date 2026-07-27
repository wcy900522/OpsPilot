<template>
  <div class="default-layout">
    <!-- 侧边栏 -->
    <aside class="sidebar" :class="{ collapsed: isCollapsed }">
      <div class="logo">
        <div class="logo-icon">OP</div>
        <div v-if="!isCollapsed" class="logo-text">
          OpsPilot <span class="version">V3.0</span>
        </div>
      </div>

      <!-- 菜单容器 -->
      <div class="menu-container">
        <el-menu
          :default-active="activeMenu"
          class="el-menu-vertical"
          router
          :collapse="isCollapsed"
        >
          <template v-for="menu in visibleMenus" :key="menu.path">
            <!-- 有子菜单的组 -->
            <el-sub-menu v-if="menu.children && menu.children.length > 0" :index="menu.path">
              <template #title>
                <el-icon v-if="menu.icon"><component :is="getIcon(menu.icon)" /></el-icon>
                <span>{{ menu.title }}</span>
              </template>
              <MenuItemRenderer :menus="menu.children" />
            </el-sub-menu>

            <!-- 单个菜单项 -->
            <el-menu-item v-else :index="menu.path">
              <template #title>
                <el-icon v-if="menu.icon"><component :is="getIcon(menu.icon)" /></el-icon>
                <span>{{ menu.title }}</span>
              </template>
            </el-menu-item>
          </template>
        </el-menu>
      </div>

    </aside>

    <!-- 主容器 -->
    <main class="main-container">
      <!-- 顶部栏 -->
      <header class="topbar">
        <div class="topbar-left">
          <el-button
            link
            :icon="isCollapsed ? ArrowRight : ArrowLeft"
            @click="toggleCollapse"
            class="collapse-btn"
          />
          <div class="workspace-copy">
            <span class="workspace-kicker">OpsPilot Console</span>
            <strong class="workspace-title">{{ currentTitle }}</strong>
          </div>
          <el-breadcrumb :separator-icon="ArrowRight" class="breadcrumb">
            <el-breadcrumb-item :to="{ path: '/dashboard' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item v-for="item in breadcrumbs" :key="item.path" :to="{ path: item.path }">
              {{ item.title }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>

        <div class="topbar-actions">
          <el-input
            v-model="quickSearch"
            class="quick-search"
            :prefix-icon="Search"
            placeholder="搜索资源、菜单"
            clearable
          />
          <el-tooltip content="通知中心" placement="bottom">
            <el-button class="icon-action" :icon="Bell" circle />
          </el-tooltip>
          <el-dropdown>
            <span class="user-chip">
              <el-avatar :size="30" class="user-avatar">{{ userInitial }}</el-avatar>
              <span class="user-meta">
                <span class="user-name">{{ auth.user?.username || 'Admin' }}</span>
                <span class="user-role">{{ roleLabel }}</span>
              </span>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item @click="handleLogout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <!-- 内容区域 -->
      <section class="content">
        <router-view v-slot="{ Component }">
          <transition name="route-fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowRight, ArrowLeft, Bell, Search } from '@element-plus/icons-vue'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { useMenus } from '@/composables/useMenus'
import MenuItemRenderer from '@/components/MenuItemRenderer.vue'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const { menus, flatMenus } = useMenus()

const isCollapsed = ref(false)
const quickSearch = ref('')

const ROLE_LABELS: Record<string, string> = {
  admin: '管理员',
  operator: '运维',
  developer: '开发',
  viewer: '只读',
}

/**
 * 获取所有可见的菜单（过滤隐藏项）
 */
const visibleMenus = computed(() => {
  const permissions = new Set(auth.user?.permissions || [])
  const isAdmin = (auth.user?.role || '') === 'admin'

  const allowed = (item) => {
    if (item.hidden) return false
    if (isAdmin) return true
    if (item.permissions && item.permissions.length > 0) {
      return item.permissions.some((perm) => permissions.has(perm))
    }
    return true
  }

  const filterMenus = (items) =>
    items
      .filter((item) => allowed(item))
      .map((item) => item.children ? { ...item, children: filterMenus(item.children) } : item)
      .filter((item) => !item.children || item.children.length > 0 || !item.permissions?.length)

  return filterMenus(menus.value)
})

/**
 * 活动菜单路径
 */
const activeMenu = computed(() => {
  return route.path
})

/**
 * 面包屑导航
 */
const breadcrumbs = computed(() => {
  const pathSegments = route.path.split('/').filter(Boolean)
  const crumbs = []

  for (let i = 0; i < pathSegments.length; i++) {
    const path = '/' + pathSegments.slice(0, i + 1).join('/')
    const menu = flatMenus.value.find(m => m.path === path)
    if (menu && !menu.hidden) {
      crumbs.push({
        path,
        title: menu.title
      })
    }
  }

  return crumbs
})

const currentTitle = computed(() => {
  const last = breadcrumbs.value[breadcrumbs.value.length - 1]
  return last?.title || String(route.meta?.title || '运维驾驶舱')
})

const roleLabel = computed(() => {
  const role = auth.user?.role || 'admin'
  return ROLE_LABELS[role] || role
})

const userInitial = computed(() => {
  return String(auth.user?.username || 'A').slice(0, 1).toUpperCase()
})

/**
 * 切换菜单折叠状态
 */
const toggleCollapse = () => {
  isCollapsed.value = !isCollapsed.value
}

/**
 * 根据icon名称获取Element Plus icon组件
 */
const getIcon = (iconName: string) => {
  return (ElementPlusIconsVue as Record<string, any>)[iconName] || null
}

/**
 * 退出登录
 */
const handleLogout = async () => {
  await auth.logout()
  router.push('/login')
}

</script>

<style scoped lang="less">
.default-layout {
  display: flex;
  height: 100dvh;
  gap: 0;
  padding: 0;
  background: var(--bg-page);

  /* ── 浮岛 Sidebar ───────────────────────────────────────────── */
  .sidebar {
    width: var(--sidebar-w);
    flex-shrink: 0;
    background: var(--menu-bg);
    border: 0;
    border-right: 1px solid var(--menu-border);
    border-radius: 0;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    box-shadow: none;
    transition: width var(--motion-slow) var(--ease-out);

    &.collapsed {
      width: var(--sidebar-w-collapsed);

      .logo {
        padding: 0 8px;
        justify-content: center;

        .logo-text {
          display: none;
        }
      }
    }

    .logo {
      min-height: var(--header-h);
      padding: 0 20px;
      border-bottom: 1px solid var(--divider);
      cursor: pointer;
      transition: background var(--motion-fast) var(--ease-out);
      display: flex;
      align-items: center;
      gap: 12px;

      &:hover {
        background: var(--menu-bg-hover);
      }

      .logo-icon {
        width: 34px;
        height: 34px;
        border-radius: 6px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        background: var(--color-primary-soft);
        border: 1px solid rgba(77, 203, 255, 0.32);
        color: var(--color-primary-light);
        font-size: 14px;
        font-weight: 800;
        letter-spacing: 0.02em;
        box-shadow: 0 0 0 1px rgba(77, 203, 255, 0.05), 0 0 20px rgba(77, 203, 255, 0.14);
        flex-shrink: 0;
      }

      .logo-text {
        font-size: 16px;
        font-weight: 700;
        color: var(--text-primary);
        letter-spacing: 0;
        white-space: nowrap;

        .version {
          font-size: 11px;
          color: var(--text-tertiary);
          margin-left: 6px;
          font-weight: 600;
        }
      }
    }

    .menu-container {
      flex: 1;
      overflow-y: auto;
      overflow-x: hidden;

      :deep(.el-menu) {
        border: none;
        background: transparent;
        padding: 12px 12px 16px;
      }

      :deep(.el-menu-item),
      :deep(.el-sub-menu__title) {
        height: 44px;
        line-height: 44px;
        margin: 3px 0;
        border-radius: var(--radius);
        color: var(--menu-text);
        transition: background var(--motion-fast) var(--ease-out),
                    color var(--motion-fast) var(--ease-out);
        font-weight: 500;
        letter-spacing: 0;
      }

      :deep(.el-menu-item .el-icon),
      :deep(.el-sub-menu__title .el-icon) {
        color: currentColor;
        margin-right: 10px;
        transition: transform var(--motion) var(--ease-out);
      }

      :deep(.el-menu-item:hover),
      :deep(.el-sub-menu__title:hover) {
        background: var(--menu-bg-hover);
        color: var(--menu-text-hover);
      }

      :deep(.el-menu-item:hover .el-icon),
      :deep(.el-sub-menu__title:hover .el-icon) {
        transform: scale(1.08);
      }

      :deep(.el-menu-item.is-active) {
        background: var(--menu-bg-active);
        color: var(--menu-text-active);
        font-weight: 600;
        box-shadow: inset 2px 0 0 var(--color-primary), inset 18px 0 28px -24px rgba(77, 203, 255, 0.62);
      }

      :deep(.el-menu-item.is-active .el-icon) {
        color: var(--color-primary-light);
        filter: drop-shadow(0 0 6px rgba(77, 203, 255, 0.38));
      }

      :deep(.el-sub-menu.is-active > .el-sub-menu__title) {
        color: var(--menu-text-active);
      }

      :deep(.el-menu--inline) {
        background: rgba(0, 0, 0, 0.16);
        border-radius: var(--radius);
        margin: 3px 0 6px;
        padding: 4px 6px;
      }
    }
  }

  /* ── 主区（Header + Content） ───────────────────────────────── */
  .main-container {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 0;
    overflow: hidden;
    min-width: 0;

    /* Integrated command header. */
    .topbar {
      position: relative;
      height: var(--header-h);
      flex-shrink: 0;
      background: rgba(11, 14, 20, 0.92);
      backdrop-filter: blur(var(--glass-blur));
      -webkit-backdrop-filter: blur(var(--glass-blur));
      border: 0;
      border-bottom: 1px solid var(--menu-border);
      border-radius: 0;
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0 24px;
      gap: 20px;
      box-shadow: none;

      &::after {
        content: '';
        position: absolute;
        left: 24px;
        bottom: -1px;
        width: 72px;
        height: 1px;
        background: var(--color-accent);
        box-shadow: 0 0 10px rgba(77, 203, 255, 0.50);
        pointer-events: none;
      }

      .topbar-left {
        display: flex;
        align-items: center;
        gap: 16px;
        flex: 1;
        min-width: 0;

        .collapse-btn {
          font-size: 18px;
          color: var(--text-secondary);
          width: 36px;
          height: 36px;
          border-radius: var(--radius);

          &:hover {
            color: var(--text-primary);
            background: var(--menu-bg-hover);
          }
        }

        .workspace-copy {
          display: flex;
          flex-direction: column;
          gap: 3px;
          min-width: 128px;
          padding-right: 20px;
          border-right: 1px solid var(--divider);
        }

        .workspace-kicker {
          color: var(--text-tertiary);
          font-size: 11px;
          font-weight: 700;
          letter-spacing: 0;
          text-transform: uppercase;
          line-height: 1;
        }

        .workspace-title {
          color: var(--text-primary);
          font-size: 16px;
          font-weight: 600;
          line-height: 1.2;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }

        .breadcrumb {
          flex: 1;
          min-width: 0;

          :deep(.el-breadcrumb__inner) {
            color: var(--text-tertiary);
            font-weight: 500;
          }

          :deep(.el-breadcrumb__item:last-child .el-breadcrumb__inner) {
            color: var(--text-secondary);
          }
        }
      }

      .topbar-actions {
        display: flex;
        align-items: center;
        gap: 12px;
        flex-shrink: 0;

        .quick-search {
          width: 240px;
        }

        .icon-action {
          width: 36px;
          height: 36px;
          background: var(--surface-muted);
          border-color: var(--border-color);
          color: var(--text-secondary);

          &:hover {
            color: var(--text-primary);
            border-color: var(--border-light);
            background: var(--menu-bg-hover);
          }
        }

        .user-chip {
          display: inline-flex;
          align-items: center;
          gap: 9px;
          cursor: pointer;
          color: var(--text-primary);
          padding: 5px 10px 5px 5px;
          border-radius: var(--radius);
          border: 1px solid var(--border-color);
          background: var(--surface-muted);
          transition: border-color var(--motion-fast) var(--ease-out),
                      background var(--motion-fast) var(--ease-out);

          &:hover {
            border-color: var(--border-light);
            background: var(--menu-bg-hover);
          }
        }

        .user-avatar {
          background: var(--color-primary);
          color: #fff;
          font-size: 12px;
          font-weight: 700;
        }

        .user-meta {
          display: flex;
          flex-direction: column;
          gap: 1px;
          line-height: 1.1;
        }

        .user-name {
          color: var(--text-primary);
          font-size: 13px;
          font-weight: 600;
        }

        .user-role {
          color: var(--text-tertiary);
          font-size: 11px;
        }
      }
    }

    /* 内容滚动区：卡片浮于页面背景，padding 由 .page-container 提供 */
    .content {
      flex: 1;
      overflow: auto;
      border-radius: 0;
      background: var(--bg-page);
    }
  }
}

@media (max-width: 1280px) {
  .default-layout .main-container .topbar .topbar-actions .quick-search {
    width: 180px;
  }
}

@media (max-width: 980px) {
  .default-layout {
    padding: 0;
    gap: 0;

    .sidebar {
      width: var(--sidebar-w-collapsed);

      .logo {
        justify-content: center;
        padding: 0 8px;
      }

      .logo-text,
      :deep(.el-menu-item span),
      :deep(.el-sub-menu__title span),
      :deep(.el-sub-menu__icon-arrow) {
        display: none;
      }

      .menu-container :deep(.el-menu) { padding: 10px 8px; }
      .menu-container :deep(.el-menu-item),
      .menu-container :deep(.el-sub-menu__title) { justify-content: center; padding: 0 !important; }
      .menu-container :deep(.el-icon) { margin: 0; }
    }

    .main-container .topbar {
      padding: 0 16px;

      .topbar-actions .quick-search { display: none; }
      .breadcrumb { display: none; }
    }
  }
}

@media (max-width: 640px) {
  .default-layout .main-container .topbar {
    .workspace-copy { border-right: 0; padding-right: 0; }
    .workspace-kicker { display: none; }
    .topbar-actions .user-meta { display: none; }
    .topbar-actions { gap: 6px; }
  }
}
</style>
