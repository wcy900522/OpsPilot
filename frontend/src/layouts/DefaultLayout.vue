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

      <!-- 菜单统计信息（仅开发环境显示） -->
      <div v-if="showMenuStats && !isCollapsed" class="menu-stats">
        <div class="stat-item">
          <span class="stat-label">菜单统计:</span>
          <span class="stat-value">{{ totalMenus }}</span>
        </div>
        <div class="stat-item">
          <span class="stat-label">分类:</span>
          <span class="stat-value">{{ categoryCount }}</span>
        </div>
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
            <el-breadcrumb-item href="/">首页</el-breadcrumb-item>
            <el-breadcrumb-item v-for="item in breadcrumbs" :key="item.path" :href="item.path">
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
        <router-view />
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowRight, ArrowLeft, Bell, Search } from '@element-plus/icons-vue'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { useMenus } from '@/composables/useMenus'
import MenuItemRenderer from '@/components/MenuItemRenderer.vue'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const { menus, flatMenus, menuCount, getMenuStats } = useMenus()

const isCollapsed = ref(false)
const showMenuStats = import.meta.env.DEV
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
  return menus.value.filter(m => !m.hidden)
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
  return last?.title || String(route.meta?.title || '资源总览')
})

const roleLabel = computed(() => {
  const role = auth.user?.role || 'admin'
  return ROLE_LABELS[role] || role
})

const userInitial = computed(() => {
  return String(auth.user?.username || 'A').slice(0, 1).toUpperCase()
})

/**
 * 菜单总数统计
 */
const totalMenus = computed(() => {
  return menuCount.value
})

/**
 * 菜单分类数（父菜单数）
 */
const categoryCount = computed(() => {
  return menus.value.length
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

/**
 * 初始化时输出菜单统计
 */
onMounted(() => {
  if (import.meta.env.DEV) {
    console.log('[DefaultLayout] mounted menu data:')
    console.log('  menus.value.length:', menus.value.length)
    console.log('  visibleMenus.length:', visibleMenus.value.length)
    menus.value.forEach((m, i) => {
      console.log(`    ${i}. ${m.title} (path=${m.path}, children=${m.children?.length || 0}, hidden=${m.hidden})`)
    })

    setTimeout(() => {
      if (window.__LOGS__) {
        window.__MENU_DEBUG__ = {
          timestamp: new Date().toISOString(),
          menus_count: menus.value.length,
          visible_menus_count: visibleMenus.value.length,
          logs: window.__LOGS__
        }
        console.log('菜单调试信息已保存到 window.__MENU_DEBUG__')
        console.log(JSON.stringify(window.__MENU_DEBUG__, null, 2))
      }
    }, 2000)

    const stats = getMenuStats.value
    console.log('菜单统计信息:', {
      总菜单数: stats.total,
      菜单分类: stats.categories,
      菜单项: stats.items,
      详情: stats.details
    })
  }
})
</script>

<style scoped lang="less">
.default-layout {
  display: flex;
  height: 100vh;
  background:
    linear-gradient(180deg, rgba(79, 140, 255, 0.035), transparent 280px),
    var(--bg-page);

  .sidebar {
    width: 236px;
    background:
      linear-gradient(180deg, rgba(255, 255, 255, 0.035), transparent 220px),
      var(--menu-bg);
    border-right: 1px solid var(--menu-border);
    display: flex;
    flex-direction: column;
    overflow-y: auto;
    box-shadow: 14px 0 38px rgba(0, 0, 0, 0.26);
    transition: width 0.3s ease;

    &.collapsed {
      width: 64px;

      .logo {
        padding: 15px 8px;

        .logo-text {
          display: none;
        }

        .logo-icon {
          font-size: 24px;
        }
      }

      .menu-stats {
        display: none;
      }
    }

    .logo {
      min-height: 74px;
      padding: 18px 16px;
      text-align: left;
      border-bottom: 1px solid var(--divider);
      cursor: pointer;
      transition: background 0.2s;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 12px;

      &:hover {
        background: rgba(79, 140, 255, 0.07);
      }

      .logo-icon {
        width: 36px;
        height: 36px;
        border-radius: 8px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        background: linear-gradient(135deg, var(--color-primary), var(--color-accent));
        color: #ffffff;
        font-size: 13px;
        font-weight: 800;
        letter-spacing: 0;
        box-shadow: 0 10px 24px rgba(79, 140, 255, 0.28);
        flex-shrink: 0;
      }

      .logo-text {
        font-size: 16px;
        font-weight: 700;
        color: var(--text-primary);
        letter-spacing: 0;

        .version {
          font-size: 12px;
          color: var(--text-tertiary);
          margin-left: 4px;
          font-weight: 600;
        }
      }
    }

    .menu-container {
      flex: 1;
      overflow-y: auto;

      :deep(.el-menu) {
        border: none;
        background: transparent;
        padding: 12px 10px 16px;
      }

      :deep(.el-menu-item),
      :deep(.el-sub-menu__title) {
        height: 40px;
        line-height: 40px;
        margin: 4px 0;
        border-radius: var(--radius);
        color: var(--menu-text);
        transition: background 0.2s ease, color 0.2s ease;
        font-weight: 560;
        letter-spacing: 0;
      }

      :deep(.el-menu-item .el-icon),
      :deep(.el-sub-menu__title .el-icon) {
        color: currentColor;
        margin-right: 10px;
      }

      :deep(.el-menu-item:hover),
      :deep(.el-sub-menu__title:hover) {
        background: var(--menu-bg-hover);
        color: var(--menu-text-hover);
      }

      :deep(.el-menu-item.is-active) {
        background: var(--menu-bg-active);
        color: var(--menu-text-active);
        box-shadow: inset 3px 0 0 var(--color-primary);
      }

      :deep(.el-sub-menu.is-active > .el-sub-menu__title) {
        color: var(--menu-text-active);
      }

      :deep(.el-menu--inline) {
        background: rgba(3, 7, 12, 0.18);
        border-radius: var(--radius);
        margin: 4px 0 8px;
        padding: 4px 6px;
      }
    }

    .menu-stats {
      padding: 12px 14px;
      border-top: 1px solid var(--divider);
      background: rgba(255, 255, 255, 0.025);
      font-size: 12px;
      color: var(--text-secondary);
      line-height: 1.8;

      .stat-item {
        display: flex;
        justify-content: space-between;
        align-items: center;

        .stat-label {
          color: var(--text-tertiary);
        }

        .stat-value {
          font-weight: 600;
          color: var(--text-primary);
          background: rgba(79, 140, 255, 0.12);
          border: 1px solid rgba(138, 180, 255, 0.24);
          padding: 2px 8px;
          border-radius: 999px;
        }
      }
    }
  }

  .main-container {
    flex: 1;
    display: flex;
    flex-direction: column;
    overflow: hidden;

    .topbar {
      min-height: 68px;
      background: rgba(16, 23, 32, 0.94);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--divider);
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0 22px;
      gap: 20px;
      box-shadow: 0 8px 26px rgba(0, 0, 0, 0.18);

      .topbar-left {
        display: flex;
        align-items: center;
        gap: 15px;
        flex: 1;
        min-width: 0;

        .collapse-btn {
          font-size: 18px;
          color: var(--text-secondary);
          width: 34px;
          height: 34px;
          border-radius: var(--radius);

          &:hover {
            color: var(--text-primary);
            background: rgba(79, 140, 255, 0.1);
          }
        }

        .workspace-copy {
          display: flex;
          flex-direction: column;
          gap: 3px;
          min-width: 128px;
          padding-right: 16px;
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
          width: 34px;
          height: 34px;
          background: rgba(255, 255, 255, 0.035);
          border-color: var(--border-color);
          color: var(--text-secondary);

          &:hover {
            color: var(--text-primary);
            border-color: rgba(138, 180, 255, 0.42);
            background: rgba(79, 140, 255, 0.1);
          }
        }

        .user-chip {
          display: inline-flex;
          align-items: center;
          gap: 9px;
          cursor: pointer;
          color: var(--text-primary);
          padding: 5px 8px 5px 5px;
          border-radius: var(--radius);
          border: 1px solid var(--border-color);
          background: rgba(255, 255, 255, 0.035);
          transition: all 0.2s;

          &:hover {
            border-color: rgba(138, 180, 255, 0.42);
            background: rgba(79, 140, 255, 0.08);
          }
        }

        .user-avatar {
          background: linear-gradient(135deg, var(--color-primary), var(--color-accent));
          color: #fff;
          font-size: 12px;
          font-weight: 800;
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
          font-weight: 700;
        }

        .user-role {
          color: var(--text-tertiary);
          font-size: 11px;
        }
      }
    }

    .content {
      flex: 1;
      overflow: auto;
      padding: 0;
      background:
        linear-gradient(180deg, rgba(79, 140, 255, 0.045), transparent 260px),
        var(--bg-page);
    }
  }
}

@media (max-width: 980px) {
  .default-layout {
    .main-container {
      .topbar {
        .topbar-actions {
          .quick-search {
            display: none;
          }
        }
      }
    }
  }
}
</style>
