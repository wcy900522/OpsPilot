<template>
  <div class="default-layout">
    <a class="skip-link" href="#workspace-content">跳至主要内容</a>
    <!-- 侧边栏 -->
    <aside class="sidebar" :class="{ collapsed: isCollapsed }">
      <div class="logo">
        <div class="logo-icon">ICH</div>
        <div v-if="!isCollapsed" class="logo-text">
          InfraControlHub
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
            <el-sub-menu v-if="menu.children && menu.children.length > 0" :index="menu.path" :aria-label="menu.title">
              <template #title>
                <el-icon v-if="menu.icon"><component :is="getIcon(menu.icon)" /></el-icon>
                <span>{{ menu.title }}</span>
              </template>
              <MenuItemRenderer :menus="menu.children" />
            </el-sub-menu>

            <!-- 单个菜单项 -->
            <el-menu-item v-else :index="menu.path" :aria-label="menu.title">
              <el-icon v-if="menu.icon"><component :is="getIcon(menu.icon)" /></el-icon>
              <template #title>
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
            :aria-label="isCollapsed ? '展开导航' : '折叠导航'"
            :aria-expanded="!isCollapsed"
          />
          <span class="workspace-location">运营工作台</span>
          <el-breadcrumb :separator-icon="ArrowRight" class="breadcrumb">
            <el-breadcrumb-item :to="{ path: '/dashboard' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item v-for="item in breadcrumbs" :key="item.path" :to="{ path: item.path }">
              {{ item.title }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>

        <div class="topbar-actions">
          <el-button class="quick-search" :icon="Search" aria-label="搜索菜单" @click="searchOpen = true">搜索菜单 <kbd>Ctrl K</kbd></el-button>
          <MotionControl v-if="route.path !== '/dashboard'" />
          <el-tooltip :content="alertTarget ? '查看告警' : '当前角色无告警查看权限'" placement="bottom">
            <el-button class="icon-action" :icon="Bell" circle aria-label="查看告警" :disabled="!alertTarget" @click="router.push(alertTarget)" />
          </el-tooltip>
          <el-dropdown>
            <button type="button" class="user-chip" aria-label="用户菜单">
              <el-avatar :size="30" class="user-avatar">{{ userInitial }}</el-avatar>
              <span class="user-meta">
                <span class="user-name">{{ auth.user?.username || 'Admin' }}</span>
                <span class="user-role">{{ roleLabel }}</span>
              </span>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item @click="handleLogout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <!-- 内容区域 -->
      <section id="workspace-content" tabindex="-1" class="content">
        <router-view v-slot="{ Component }">
          <transition name="route-fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </section>
    </main>
    <el-dialog v-model="searchOpen" title="菜单检索" width="560px" @opened="searchInput?.focus()" @closed="quickSearch = ''">
      <el-input ref="searchInput" v-model="quickSearch" :prefix-icon="Search" placeholder="输入菜单名称或路径" clearable aria-label="搜索可访问菜单" @keydown.down.prevent="moveResult(1)" @keydown.up.prevent="moveResult(-1)" @keydown.enter.prevent="openSearchResult(searchResults[resultIndex])" />
      <p class="search-help">仅显示当前角色可访问的菜单</p>
      <div class="menu-search-results" role="list" aria-label="菜单搜索结果">
        <button v-for="(item,index) in searchResults" :key="item.path" type="button" :class="{selected:index === resultIndex}" @click="openSearchResult(item)">
          <strong>{{ item.title }}</strong><span>{{ item.trail }}</span>
        </button>
        <el-empty v-if="!searchResults.length" description="没有匹配的可访问菜单" :image-size="60" />
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowRight, ArrowLeft, Bell, Search } from '@element-plus/icons-vue'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { useMenus } from '@/composables/useMenus'
import MenuItemRenderer from '@/components/MenuItemRenderer.vue'
import MotionControl from '@/components/common/MotionControl.vue'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const { menus, flatMenus } = useMenus()

const narrowScreen = window.matchMedia('(max-width: 980px)')
const isCollapsed = ref(narrowScreen.matches)
const quickSearch = ref('')
const searchOpen = ref(false)
const searchInput = ref()
const resultIndex = ref(0)
const searchableMenus = computed(() => {
  const rows = []
  const collect = (items, trail = '') => items.forEach(item => {
    if (item.children?.length) collect(item.children, trail ? `${trail} / ${item.title}` : item.title)
    else rows.push({...item,trail})
  })
  collect(visibleMenus.value)
  return rows
})
const alertTarget = computed(() => searchableMenus.value.find(item => item.path === '/monitoring/alerts')?.path || '')
const searchResults = computed(() => {
  const query = quickSearch.value.trim().toLowerCase()
  return searchableMenus.value.filter(item => `${item.title} ${item.trail} ${item.path}`.toLowerCase().includes(query)).slice(0,30)
})
watch(quickSearch,() => {resultIndex.value = 0})
function moveResult(offset) {resultIndex.value = (resultIndex.value + offset + searchResults.value.length) % Math.max(searchResults.value.length,1)}
function openSearchResult(item) {if(!item)return;searchOpen.value = false;void router.push(item.path)}
function onShortcut(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {event.preventDefault();searchOpen.value = !searchOpen.value}
}
function onScreenChange(event: MediaQueryListEvent) {isCollapsed.value = event.matches}
onMounted(() => {document.addEventListener('keydown',onShortcut);narrowScreen.addEventListener('change',onScreenChange)})
onBeforeUnmount(() => {document.removeEventListener('keydown',onShortcut);narrowScreen.removeEventListener('change',onScreenChange)})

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
    if (item.roles?.length && !item.roles.includes(auth.user?.role)) return false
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
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 0;
        box-shadow: 0 0 0 1px rgba(77, 203, 255, 0.05), 0 0 20px rgba(77, 203, 255, 0.14);
        flex-shrink: 0;
      }

      .logo-text {
        font-size: 14px;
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

      :deep(.el-menu--collapse > .el-menu-item .el-menu-tooltip__trigger),
      :deep(.el-menu--collapse > .el-sub-menu > .el-sub-menu__title) {
        padding: 0 !important;
        justify-content: center;
      }

      :deep(.el-menu--collapse > .el-menu-item .el-icon),
      :deep(.el-menu--collapse > .el-sub-menu > .el-sub-menu__title .el-icon) {
        margin: 0;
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
      background: var(--menu-bg);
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
          color: var(--color-on-primary);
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

    .main-container .topbar {
      padding: 0 16px;

      .topbar-actions .quick-search { width:36px;padding:0;font-size:0; }
      .topbar-actions .quick-search :deep(.el-icon) {font-size:16px;margin:0;}
      .topbar-actions .quick-search kbd {display:none;}
      .topbar-actions :deep(.motion-control),.topbar-actions :deep(.motion-system-note) {display:none;}
      .breadcrumb { display: none; }
    }
  }
}

@media (max-width: 640px) {
  .default-layout .main-container .topbar {
    padding:0 8px;gap:8px;
    .topbar-left {gap:4px;}
    .workspace-location {font-size:13px;}
    .workspace-kicker { display: none; }
    .topbar-actions .user-meta { display: none; }
    .topbar-actions { gap: 6px; }
  }
}

.skip-link{position:fixed;left:12px;top:-80px;z-index:4000;padding:12px;background:var(--color-primary);color:var(--color-on-primary)}
.skip-link:focus{top:12px}.workspace-location{color:var(--text-secondary);font-size:13px;white-space:nowrap}
.quick-search{justify-content:space-between!important;color:var(--text-secondary)!important}kbd{margin-left:24px;font:11px var(--font-mono);color:var(--text-tertiary)}
.menu-search-results{display:grid;max-height:360px;overflow:auto;margin-top:12px}
.menu-search-results button{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:13px 12px;border:0;border-bottom:1px solid var(--divider);background:transparent;color:var(--text-primary);text-align:left;cursor:pointer}
.menu-search-results button.selected,.menu-search-results button:hover{background:var(--bg-elevated)}.menu-search-results span,.search-help{color:var(--text-secondary);font-size:13px}.search-help{margin-top:10px}.user-chip{font-family:inherit}
@media(max-width:640px){.breadcrumb{display:none}.default-layout .main-container .topbar .topbar-actions .quick-search{width:32px}.default-layout .main-container .topbar .topbar-left{gap:4px}.menu-search-results button{align-items:flex-start;flex-direction:column;gap:5px}}
</style>
