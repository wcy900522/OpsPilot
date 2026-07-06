import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import type { RouteMeta } from '@/router'
import { MenuGenerator, type MenuStats } from '@/utils/menuGenerator'

export interface MenuItem {
  path: string
  title: string
  icon?: string
  order: number
  hidden?: boolean
  children?: MenuItem[]
  roles?: string[]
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
            roles: meta?.roles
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
            roles: meta?.roles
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
            roles: meta?.roles
          })
        }
      } else if (child.component) {
        items.push({
          path: `/${childPath}`,
          title: meta?.title || child.path,
          icon: meta?.icon,
          order: meta?.order ?? 999,
          hidden: meta?.hidden,
          roles: meta?.roles
        })
      }
    }

    items.sort((a, b) => a.order - b.order)
    return items
  }

  /**
   * 获取所有菜单
   */
  const menus = computed(() => {
    const allRoutes = router.getRoutes()
    if (import.meta.env.DEV) {
      console.log('[useMenus] router.getRoutes() total:', allRoutes.length)
    }

    const rootRoute = allRoutes.find(r => r.path === '/')
    if (!rootRoute) {
      if (import.meta.env.DEV) {
        console.log('[useMenus] root route not found')
      }
      return []
    }

    const childRoutes = rootRoute.children || []
    if (import.meta.env.DEV) {
      console.log('[useMenus] root children total:', childRoutes.length)
      childRoutes.forEach((r, i) => {
        console.log(`  ${i}. path=${r.path}, title=${r.meta?.title || '(无标题)'}`)
      })
    }

    const generatedMenus = generateMenusFromRoutes(childRoutes)
    if (import.meta.env.DEV) {
      console.log('[useMenus] generated menu total:', generatedMenus.length)
      generatedMenus.forEach((m, i) => {
        console.log(`  ${i}. ${m.title} (path=${m.path}, children=${m.children?.length || 0})`)
      })
    }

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

  /**
   * 获取菜单总数
   */
  const menuCount = computed(() => {
    return flatMenus.value.length
  })

  /**
   * 获取菜单统计信息
   */
  const getMenuStats = computed(() => {
    return MenuGenerator.calculateMenuStats(menus.value)
  })

  /**
   * 初始化时输出菜单统计
   */
  onMounted(() => {
    if (import.meta.env.DEV) {
      MenuGenerator.exportMenuTree(menus.value)
      const errors = MenuGenerator.validateMenus(menus.value)
      if (errors.length > 0) {
        console.error('菜单验证错误:', errors)
      } else {
        console.log('菜单配置验证通过')
      }
    }
  })

  return {
    menus,
    flatMenus,
    menuCount,
    getActiveMenu,
    getMenuStats
  }
}
