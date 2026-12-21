import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import type { RouteMeta } from '@/router'
import { usePermission } from '@/composables/usePermission'
import { useAuthStore } from '@/stores/auth'

export interface MenuItem {
  id: string
  path: string
  title: string
  icon?: string
  order: number
  children?: MenuItem[]
  roles?: string[]
  permissions?: string[]
  keywords?: string[]
}

function buildMenuTree(records: RouteRecordRaw[], parentPath = ''): MenuItem[] {
  const items: MenuItem[] = []
  const groups = new Map<string, MenuItem & { children: MenuItem[] }>()
  for (const record of records) {
    const meta = record.meta as RouteMeta | undefined
    if (meta?.hidden) continue

    const path = record.path ? `${parentPath}/${record.path}` : parentPath
    const children = record.children && !record.component
      ? buildMenuTree(record.children, path)
      : undefined
    if (children ? children.length === 0 : !record.component) continue

    const item: MenuItem = {
      id: children ? `group:${path}` : path,
      path,
      title: meta?.menuTitle ?? meta?.title ?? record.path,
      icon: meta?.icon,
      order: meta?.order ?? 999,
      children,
      roles: meta?.roles,
      permissions: meta?.permissions,
      keywords: [
        ...(meta?.menuKeywords ?? []),
        ...(meta?.menuTitle && meta.title && meta.menuTitle !== meta.title ? [meta.title] : []),
      ],
    }

    const config = meta?.menuGroup
    if (!config) {
      items.push(item)
      continue
    }

    let group = groups.get(config.key)
    if (!group) {
      group = {
        id: `group:${parentPath}/${config.key}`,
        path: '',
        title: config.title,
        icon: config.icon,
        order: config.order ?? 500,
        children: [],
      }
      groups.set(config.key, group)
      items.push(group)
    }
    group.children.push(item)
  }

  const byOrder = (a: MenuItem, b: MenuItem) => a.order - b.order
  for (const group of groups.values()) group.children.sort(byOrder)
  return items.sort(byOrder)
}

function findMenuTrail(menus: MenuItem[], path: string): MenuItem[] {
  for (const item of menus) {
    if (item.children) {
      const trail = findMenuTrail(item.children, path)
      if (trail.length) return [item, ...trail]
    } else if (item.path === path) {
      return [item]
    }
  }
  return []
}

export function useMenus() {
  const router = useRouter()
  const route = useRoute()
  const auth = useAuthStore()
  const { canAny, isAdmin } = usePermission()
  const root = router.getRoutes().find(record => record.path === '/')
  const menus = buildMenuTree(root?.children ?? [])

  function filterMenus(items: MenuItem[]): MenuItem[] {
    const role = auth.user?.role ?? ''
    const visible: MenuItem[] = []
    for (const item of items) {
      if (!isAdmin.value) {
        if (item.roles?.length && !item.roles.includes(role)) continue
        if (item.permissions?.length && !canAny(item.permissions)) continue
      }

      if (!item.children) {
        visible.push(item)
        continue
      }
      const children = filterMenus(item.children)
      if (children.length) visible.push({ ...item, children })
    }
    return visible
  }

  const visibleMenus = computed(() => filterMenus(menus))
  const activePath = computed(() => route.matched.at(-1)?.path ?? route.path)
  const activeTrail = computed(() => findMenuTrail(visibleMenus.value, activePath.value))

  return { visibleMenus, activeTrail }
}
