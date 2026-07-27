import { computed } from 'vue'
import { useRouter } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import type { RouteMeta } from '@/router'

export interface MenuItem {
  path: string
  title: string
  icon?: string
  order: number
  hidden?: boolean
  children?: MenuItem[]
  roles?: string[]
  permissions?: string[]
  menuGroup?: { key: string; title: string; icon?: string; order?: number }
}

/**
 * 从路由生成菜单配置
 */
export function useMenus() {
  const router = useRouter()

  /**
   * 提取路由并生成菜单树
   */
  const generateMenusFromRoutes = (routes: RouteRecordRaw[]): MenuItem[] => {
    const menus: MenuItem[] = []

    for (const route of routes) {
      if (route.path === '/login' || route.meta?.hidden) {
        continue
      }

      const meta = route.meta as RouteMeta | undefined

      if (route.children && !route.component) {
        const children = processChildren(route.children, route.path)
        if (children.length > 0) {
          menus.push({
            path: `/${route.path}`,
            title: meta?.title || route.path,
            icon: meta?.icon,
            order: meta?.order ?? 999,
            hidden: meta?.hidden,
            children,
            roles: meta?.roles,
            permissions: meta?.permissions
          })
        }
      } else if (route.component) {
        if (!meta?.hidden) {
          menus.push({
            path: `/${route.path}`,
            title: meta?.title || route.path,
            icon: meta?.icon,
            order: meta?.order ?? 999,
            hidden: meta?.hidden,
            roles: meta?.roles,
            permissions: meta?.permissions
          })
        }
      }
    }

    menus.sort((a, b) => a.order - b.order)
    return menus
  }

  /**
   * 处理子路由
   */
  const processChildren = (children: RouteRecordRaw[], parentPath: string): MenuItem[] => {
    const items: MenuItem[] = []

    for (const child of children) {
      const meta = child.meta as RouteMeta | undefined

      if (meta?.hidden) {
        continue
      }

      const childPath = child.path === '' ? parentPath : `${parentPath}/${child.path}`

      if (child.children && !child.component) {
        const subChildren = processChildren(child.children, childPath)
        if (subChildren.length > 0) {
          items.push({
            path: `/${childPath}`,
            title: meta?.title || child.path,
            icon: meta?.icon,
            order: meta?.order ?? 999,
            hidden: meta?.hidden,
            children: subChildren,
            roles: meta?.roles,
            permissions: meta?.permissions,
            menuGroup: meta?.menuGroup
          })
        }
      } else if (child.component) {
        items.push({
          path: `/${childPath}`,
          title: meta?.title || child.path,
          icon: meta?.icon,
          order: meta?.order ?? 999,
          hidden: meta?.hidden,
          roles: meta?.roles,
          permissions: meta?.permissions,
          menuGroup: meta?.menuGroup
        })
      }
    }

    const grouped = new Map<string, MenuItem>()
    const result: MenuItem[] = []
    for (const item of items) {
      if (!item.menuGroup) {
        result.push(item)
        continue
      }
      const config = item.menuGroup
      let group = grouped.get(config.key)
      if (!group) {
        group = {
          path: `/${parentPath}/__group_${config.key}`,
          title: config.title,
          icon: config.icon,
          order: config.order ?? 500,
          children: [],
        }
        grouped.set(config.key, group)
        result.push(group)
      }
      const child = { ...item }
      delete child.menuGroup
      group.children?.push(child)
    }
    for (const group of grouped.values()) group.children?.sort((a, b) => a.order - b.order)
    result.sort((a, b) => a.order - b.order)
    return result
  }

  /**
   * 获取所有菜单
   */
  const menus = computed(() => {
    const allRoutes = router.getRoutes()
    const rootRoute = allRoutes.find(r => r.path === '/')
    if (!rootRoute) {
      return []
    }

    const childRoutes = rootRoute.children || []

    const generatedMenus = generateMenusFromRoutes(childRoutes)

    return generatedMenus
  })

  /**
   * 通过路径查找活动菜单
   */
  const getActiveMenu = (path: string): MenuItem | null => {
    const findInMenus = (items: MenuItem[]): MenuItem | null => {
      for (const item of items) {
        if (item.path === path) {
          return item
        }
        if (item.children) {
          const found = findInMenus(item.children)
          if (found) return found
        }
      }
      return null
    }
    return findInMenus(menus.value)
  }

  /**
   * 递归收集所有菜单项（展平）
   */
  const flatMenus = computed(() => {
    const flat: MenuItem[] = []
    const flatten = (items: MenuItem[]) => {
      for (const item of items) {
        flat.push(item)
        if (item.children) {
          flatten(item.children)
        }
      }
    }
    flatten(menus.value)
    return flat
  })

  return {
    menus,
    flatMenus,
    getActiveMenu
  }
}
