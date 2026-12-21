<template>
  <div class="default-layout">
    <a class="skip-link" href="#workspace-content">跳至主要内容</a>
    <!-- 侧边栏 -->
    <component :is="isNarrow ? 'dialog' : 'aside'" id="workspace-navigation" ref="navigation" class="sidebar" :class="{ collapsed: isCollapsed }" aria-label="工作台导航" @close="onNavigationClose" @click.self="onBackdrop">
      <div class="logo">
        <div class="logo-icon">ICH</div>
        <div v-if="!isCollapsed" class="logo-text">
          InfraControlHub
        </div>
        <el-button v-if="isNarrow" link :icon="Close" class="nav-close" aria-label="关闭导航" @click="closeNavigation" />
      </div>

      <!-- 菜单容器 -->
      <div ref="menuContainer" class="menu-container" aria-label="主导航">
        <el-menu
          ref="sidebarMenu"
          :default-active="activeMenu"
          :default-openeds="activeGroups"
          class="el-menu-vertical"
          router
          :collapse="isCollapsed"
          :collapse-transition="false"
          @open="onSidebarOpen"
          @select="closeNavigation"
        >
          <MenuItemRenderer :menus="visibleMenus" />
        </el-menu>
      </div>
      <div class="sidebar-footer">
        <AppearanceButton />
      </div>
    </component>

    <!-- 主容器 -->
    <main class="main-container" :data-module="route.path.split('/')[1]">
      <!-- 顶部栏 -->
      <header class="topbar">
        <div class="topbar-left">
          <el-button
            ref="navTrigger"
            link
            :icon="isNarrow ? Menu : isCollapsed ? ArrowRight : ArrowLeft"
            @click="toggleCollapse"
            class="collapse-btn"
            :aria-label="isNarrow ? '打开导航' : isCollapsed ? '展开导航' : '折叠导航'"
            aria-controls="workspace-navigation" :aria-haspopup="isNarrow ? 'dialog' : undefined"
            :aria-expanded="isNarrow ? navigationOpen : !isCollapsed"
          />
          <span class="workspace-location">{{ isNarrow ? activeTrail.at(-1)?.title || route.meta?.title || '运营工作台' : '运营工作台' }}</span>
          <el-breadcrumb :separator-icon="ArrowRight" class="breadcrumb">
            <el-breadcrumb-item :to="{ path: '/dashboard' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item v-for="item in breadcrumbs" :key="item.id" :to="item.to">
              {{ item.title }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>

        <div class="topbar-actions">
          <el-button class="quick-search" :icon="Search" aria-label="搜索菜单" @click="searchOpen = true">搜索菜单 <kbd>Ctrl K</kbd></el-button>
          <el-tooltip :content="alertTarget ? '查看告警' : '当前角色无告警查看权限'" placement="bottom">
            <el-button class="icon-action" :icon="Bell" circle aria-label="查看告警" :disabled="!alertTarget" @click="router.push(alertTarget)" />
          </el-tooltip>
          <el-dropdown trigger="click">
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
    <el-dialog v-model="searchOpen" title="菜单检索" width="min(560px, calc(100% - 24px))" @opened="searchInput?.focus()" @closed="quickSearch = ''">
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
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowRight, ArrowLeft, Bell, Search, Menu, Close } from '@element-plus/icons-vue'
import type { MenuInstance } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { useMenus } from '@/composables/useMenus'
import type { MenuItem } from '@/composables/useMenus'
import MenuItemRenderer from '@/components/MenuItemRenderer.vue'
import AppearanceButton from '@/components/common/AppearanceButton.vue'

import { DASHBOARD_TITLE } from '@/constants'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const { visibleMenus, activeTrail } = useMenus()
const activeMenu = computed(() => activeTrail.value.at(-1)?.id ?? route.path)
const activeGroups = computed(() => activeTrail.value.filter(item => item.children).map(item => item.id))

const narrowScreen = window.matchMedia('(max-width: 980px)')
const collapseKey = 'opspilot.sidebar.collapsed'
function readCollapsed() {
  try { return localStorage.getItem(collapseKey) === 'true' } catch { return false }
}
const desktopCollapsed = ref(readCollapsed())
watch(desktopCollapsed, collapsed => {
  try { localStorage.setItem(collapseKey, String(collapsed)) } catch { return }
})
const isNarrow = ref(narrowScreen.matches)
const isCollapsed = computed(() => !isNarrow.value && desktopCollapsed.value)
const navigation = ref<HTMLElement>()
const navTrigger = ref<{ $el: HTMLButtonElement }>()
const navigationOpen = ref(false)
function closeNavigation() {
  if (navigation.value instanceof HTMLDialogElement && navigation.value.open) navigation.value.close()
}
function onNavigationClose() {
  navigationOpen.value = false
  navTrigger.value?.$el.focus({preventScroll:true})
}
function onBackdrop(event: MouseEvent) {
  if (!(navigation.value instanceof HTMLDialogElement)) return
  const box = navigation.value.getBoundingClientRect()
  if (event.clientX < box.left || event.clientX >= box.right || event.clientY < box.top || event.clientY >= box.bottom) closeNavigation()
}
watch(() => route.fullPath, closeNavigation)
const sidebarMenu = ref<MenuInstance>()
// Only scroll the navigation viewport; never move the business page.
const menuContainer = ref<HTMLElement>()
let revealTimer: ReturnType<typeof setTimeout> | undefined
function revealActiveMenu() {
  clearTimeout(revealTimer)
  revealTimer = setTimeout(async () => {
    await nextTick()
    const container = menuContainer.value
    const active = container?.querySelector<HTMLElement>('.el-menu-item.is-active')
    if (!container || !active || !active.getClientRects().length) return
    const viewport = container.getBoundingClientRect()
    const item = active.getBoundingClientRect()
    if (item.top < viewport.top + 8) container.scrollTop += item.top - viewport.top - 8
    else if (item.bottom > viewport.bottom - 8) container.scrollTop += item.bottom - viewport.bottom + 8
  }, 220)
}
function onSidebarOpen(index: string) {
  if (activeGroups.value.includes(index)) revealActiveMenu()
}
watch([activeGroups, isCollapsed, visibleMenus], async () => {
  await nextTick()
  if (!isCollapsed.value) {
    const activeGroup = activeGroups.value.at(-1)
    const hasGroup = (items: MenuItem[]): boolean => items.some(item => item.id === activeGroup && !!item.children?.length || (item.children ? hasGroup(item.children) : false))
    if (activeGroup && hasGroup(visibleMenus.value)) sidebarMenu.value?.open(activeGroup)
  }
  revealActiveMenu()
}, { flush: 'post' })
onMounted(revealActiveMenu)
onBeforeUnmount(() => clearTimeout(revealTimer))
const quickSearch = ref('')
const searchOpen = ref(false)
const searchInput = ref()
const resultIndex = ref(0)
type SearchItem = MenuItem & { trail: string; terms: string }
const searchableMenus = computed(() => {
  const rows: SearchItem[] = []
  const collect = (items: MenuItem[], parents: MenuItem[] = []) => items.forEach(item => {
    if (item.children) {
      collect(item.children, [...parents, item])
      return
    }
    const trail = parents.map(parent => parent.title).join(' / ')
    const terms = [...parents, item].flatMap(menu => [menu.title, ...(menu.keywords ?? [])])
    rows.push({ ...item, trail, terms: [...terms, trail, item.path].join(' ').toLowerCase() })
  })
  collect(visibleMenus.value)
  return rows
})
const alertTarget = computed(() => searchableMenus.value.find(item => item.path === '/monitoring/alerts')?.path || '')
const searchResults = computed(() => {
  const query = quickSearch.value.trim().toLowerCase()
  return searchableMenus.value.filter(item => item.terms.includes(query)).slice(0, 30)
})
watch(quickSearch,() => {resultIndex.value = 0})
function moveResult(offset) {resultIndex.value = (resultIndex.value + offset + searchResults.value.length) % Math.max(searchResults.value.length,1)}
function openSearchResult(item?: SearchItem) {
  if (!item) return
  searchOpen.value = false
  void router.push(item.path)
}
function onShortcut(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {event.preventDefault();closeNavigation();searchOpen.value = !searchOpen.value}
}
function onScreenChange(event: MediaQueryListEvent) {closeNavigation();navigationOpen.value = false;isNarrow.value = event.matches}
onMounted(() => {document.addEventListener('keydown',onShortcut);narrowScreen.addEventListener('change',onScreenChange)})
onBeforeUnmount(() => {document.removeEventListener('keydown',onShortcut);narrowScreen.removeEventListener('change',onScreenChange)})

const ROLE_LABELS: Record<string, string> = {
  admin: '管理员',
  operator: '运维',
  developer: '开发',
  viewer: '只读',
  site_viewer: '全站只读',
}

const breadcrumbs = computed(() => {
  if (route.name === 'Dashboard') {
    return [{ id: '/dashboard', title: DASHBOARD_TITLE, to: '/dashboard' }]
  }
  const trail = activeTrail.value.length ? activeTrail.value : visibleMenus.value.filter(item =>
    item.children && route.matched.some(record => record.path === item.path)
  )
  const allowedPaths = new Set(searchableMenus.value.map(item => item.path))
  return trail.map(item => {
    if (!item.path || allowedPaths.has(item.path)) {
      return { id: item.id, title: item.title, to: item.path || undefined }
    }
    const redirect = router.resolve(item.path).matched.at(-1)?.redirect
    const target = redirect && typeof redirect !== 'function' ? router.resolve(redirect).path : undefined
    return { id: item.id, title: item.title, to: target && allowedPaths.has(target) ? item.path : undefined }
  })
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
  if (!isNarrow.value) { desktopCollapsed.value = !desktopCollapsed.value; return }
  if (navigation.value instanceof HTMLDialogElement && !navigation.value.open) {
    navigation.value.showModal()
    navigationOpen.value = true
    revealActiveMenu()
  }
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
        background: var(--color-primary);
        border: 1px solid var(--color-primary-light);
        color: var(--color-on-primary);
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 0;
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

    // Shared hierarchy rules: all navigation groups use the same dimensions.
    --nav-row: 42px;
    --nav-child-row: 36px;
    --nav-deep-row: 34px;
    --nav-font: 14px;
    --nav-child-font: 13px;
    --nav-icon: 18px;
    --nav-child-icon: 16px;
    --nav-icon-slot: 18px;
    --nav-icon-gap: 8px;
    --nav-padding: 12px;
    --nav-indent: 22px;
    --nav-gap: 2px;
    --nav-motion: 200ms;

    .logo { flex-shrink: 0; }

    .sidebar-footer {
      display: flex;
      flex-shrink: 0;
      padding: 8px 8px calc(8px + env(safe-area-inset-bottom));
      padding-inline-start: 12px;
      border-top: 1px solid var(--menu-border);
    }

    &.collapsed .sidebar-footer { justify-content: center; padding-inline: 0; }

    .menu-container {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      overflow-x: hidden;
      overscroll-behavior: contain;
      scrollbar-gutter: stable;
      scrollbar-width: thin;
      scrollbar-color: var(--border-light) transparent;

      &::-webkit-scrollbar { width: 6px; }
      &::-webkit-scrollbar-thumb { background: var(--border-light); border-radius: 3px; }
      &::-webkit-scrollbar-track { background: transparent; }

      :deep(.el-menu) {
        --el-menu-item-height: var(--nav-row);
        --el-menu-sub-item-height: var(--nav-child-row);
        --el-menu-item-font-size: var(--nav-font);
        --el-menu-base-level-padding: var(--nav-padding);
        --el-menu-level-padding: var(--nav-indent);
        --el-menu-icon-width: var(--nav-icon-slot);
        --el-transition-duration: var(--nav-motion);
        border: 0;
        background: transparent;
        padding: 0;
      }
      :deep(.el-menu-vertical) { padding: 8px 6px 12px 8px; }
      :deep(.el-menu--inline) {
        --el-menu-item-height: var(--nav-child-row);
        --el-menu-item-font-size: var(--nav-child-font);
        margin: 0;
        padding: 0;
      }
      :deep(.el-menu--inline .el-menu--inline) {
        --el-menu-item-height: var(--nav-deep-row);
        --el-menu-sub-item-height: var(--nav-deep-row);
      }
      :deep(.el-menu-item), :deep(.el-sub-menu__title) {
        height: var(--el-menu-item-height);
        line-height: var(--el-menu-item-height);
        padding-left: calc(var(--nav-padding) + min(var(--el-menu-level, 0), 2) * var(--nav-indent));
        padding-right: var(--nav-padding);
        margin: var(--nav-gap) 0;
        border-radius: var(--radius-sm);
        font-size: var(--el-menu-item-font-size);
        font-weight: 500;
        color: var(--menu-text);
        letter-spacing: 0;
        transition: background-color var(--nav-motion) var(--ease-out), color var(--nav-motion) var(--ease-out);
      }
      :deep(.el-menu-vertical > .el-sub-menu),
      :deep(.el-menu-vertical > .el-menu-item) { margin-bottom: 3px; }
      :deep(.el-menu--inline .el-menu-item),
      :deep(.el-menu--inline .el-sub-menu__title) { font-weight: 400; }
      :deep(.el-sub-menu__title) { padding-right: 30px; }
      :deep(.el-menu-item > .el-icon),
      :deep(.el-sub-menu__title > .el-icon:not(.el-sub-menu__icon-arrow)) {
        width: var(--nav-icon-slot);
        height: var(--nav-icon-slot);
        font-size: var(--nav-icon);
        flex-shrink: 0;
        margin-right: var(--nav-icon-gap);
        color: currentColor;
      }
      :deep(.el-menu--inline .el-menu-item > .el-icon),
      :deep(.el-menu--inline .el-sub-menu__title > .el-icon:not(.el-sub-menu__icon-arrow)) {
        font-size: var(--nav-child-icon);
      }
      :deep(.el-sub-menu__title > .el-sub-menu__icon-arrow) {
        width: 12px;
        height: 12px;
        font-size: 12px;
        right: var(--nav-padding);
        margin-right: 0;
        transition: transform var(--nav-motion) var(--ease-out);
      }
      :deep(.el-menu-item:hover), :deep(.el-sub-menu__title:hover) {
        background: var(--menu-bg-hover);
        color: var(--menu-text-hover);
      }
      :deep(.el-sub-menu.is-opened > .el-sub-menu__title) {
        color: var(--text-primary);
        background: var(--surface-muted);
      }
      :deep(.el-sub-menu.is-opened > .el-sub-menu__title:hover) { background: var(--menu-bg-hover); }
      :deep(.el-menu-vertical > .el-sub-menu > .el-sub-menu__title .el-icon:not(.el-sub-menu__icon-arrow)),
      :deep(.el-menu-vertical > .el-menu-item .el-icon) { color: var(--module-color); }
      :deep(.el-sub-menu.is-active > .el-sub-menu__title) { color: var(--module-color); }
      :deep(.el-menu-item.is-active), :deep(.el-menu-item.is-active:hover) {
        background: color-mix(in srgb, var(--module-color) 13%, var(--menu-bg));
        color: color-mix(in srgb, var(--module-color) 70%, white);
        font-weight: 600;
        box-shadow: inset 0 0 0 1px var(--divider);
      }
      :deep(.el-menu-item.is-active::before) {
        content: '';
        position: absolute;
        inset: 20% auto 20% 0;
        width: 3px;
        background: var(--module-color);
        border-radius: var(--radius-sm);
      }
      :deep(.el-menu-item:focus-visible), :deep(.el-sub-menu__title:focus-visible) {
        outline: 2px solid var(--menu-indicator);
        outline-offset: -2px;
      }
      :deep(.el-menu--collapse) { width: 100%; }
      :deep(.el-menu--collapse > .el-menu-item .el-menu-tooltip__trigger),
      :deep(.el-menu--collapse > .el-sub-menu > .el-sub-menu__title) {
        padding: 0;
        justify-content: center;
      }
      :deep(.el-menu--collapse > .el-menu-item .el-icon),
      :deep(.el-menu--collapse > .el-sub-menu > .el-sub-menu__title > .el-icon) { margin: 0; }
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
      background: var(--bg-container);
      border: 0;
      border-bottom: 1px solid var(--border-color);
      border-radius: 0;
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0 var(--content-pad-x);
      gap: 20px;
      box-shadow: none;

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
            color: var(--text-primary);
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
          background: var(--bg-page);
          border-color: var(--border-color);
          &:hover, &:focus-visible { border-color: var(--accent-border); color: var(--text-primary); }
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
    dialog.sidebar {
      position:fixed; inset:0 auto 0 0; margin:0; padding:0; box-sizing:border-box;
      width:min(320px, calc(100% - 48px)); height:100dvh; max-height:100dvh;
      --nav-row:44px; --nav-child-row:44px; --nav-deep-row:44px;
      &:not([open]) { display:none; }
      &::backdrop { background:rgb(0 0 0 / 55%); }
      .nav-close { margin-inline-start:auto; min-width:44px; min-height:44px; }
    }
    .main-container .topbar .topbar-left .collapse-btn { width:44px; height:44px; flex-shrink:0; }
    padding: 0;
    gap: 0;

    .main-container .topbar {
      padding: 0 16px;

      .topbar-actions .quick-search { width:36px;padding:0;font-size:0; }
      .topbar-actions .quick-search :deep(.el-icon) {font-size:16px;margin:0;}
      .topbar-actions .quick-search kbd {display:none;}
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
@media(max-width:980px){
  .workspace-location{overflow:hidden;text-overflow:ellipsis;min-width:0}
  .default-layout .main-container .topbar .topbar-actions .quick-search{min-width:44px;min-height:44px;justify-content:center!important}
}
</style>
