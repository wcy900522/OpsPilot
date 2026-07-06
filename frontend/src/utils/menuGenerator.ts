import type { RouteRecordRaw } from 'vue-router'
import type { RouteMeta } from '@/router'

export interface MenuInfo {
  path: string
  title: string
  icon?: string
  order: number
  hidden?: boolean
  children?: MenuInfo[]
  roles?: string[]
  component?: boolean
}

export interface MenuStats {
  total: number
  categories: number
  items: number
  details: string
}

export class MenuGenerator {
  /**
   * 从路由生成菜单信息
   */
  static generateMenusFromRoutes(routes: RouteRecordRaw[]): MenuInfo[] {
    const menus: MenuInfo[] = []

    for (const route of routes) {
      if (route.path === '/login' || route.meta?.hidden) {
        continue
      }

      const meta = route.meta as RouteMeta | undefined

      if (route.children && !route.component) {
        const children = this.processChildren(route.children, route.path)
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
            roles: meta?.roles,
            component: true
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
  private static processChildren(
    children: RouteRecordRaw[],
    parentPath: string
  ): MenuInfo[] {
    const items: MenuInfo[] = []

    for (const child of children) {
      const meta = child.meta as RouteMeta | undefined

      if (meta?.hidden) {
        continue
      }

      const childPath = child.path === '' ? parentPath : `${parentPath}/${child.path}`

      if (child.children && !child.component) {
        const subChildren = this.processChildren(child.children, childPath)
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
          roles: meta?.roles,
          component: true
        })
      }
    }

    items.sort((a, b) => a.order - b.order)
    return items
  }

  /**
   * 统计菜单信息
   */
  static calculateMenuStats(menus: MenuInfo[]): MenuStats {
    const flat: MenuInfo[] = []
    const categories: MenuInfo[] = []

    const flatten = (items: MenuInfo[]) => {
      for (const item of items) {
        flat.push(item)
        if (item.children && item.children.length > 0) {
          categories.push(item)
          flatten(item.children)
        }
      }
    }

    flatten(menus)

    const details = this.generateMenuDetails(menus)

    return {
      total: flat.length,
      categories: categories.length,
      items: flat.length - categories.length,
      details
    }
  }

  /**
   * 生成菜单详细信息
   */
  static generateMenuDetails(menus: MenuInfo[]): string {
    let details = '菜单统计：\n'

    const generateTree = (items: MenuInfo[], level = 0): string => {
      let tree = ''
      for (const item of items) {
        const indent = '  '.repeat(level)
        tree += `${indent}${item.title}\n`
        if (item.children && item.children.length > 0) {
          tree += generateTree(item.children, level + 1)
        }
      }
      return tree
    }

    details += generateTree(menus)
    return details
  }

  /**
   * 导出菜单树（用于日志）
   */
  static exportMenuTree(menus: MenuInfo[]): void {
    console.group('📊 菜单树结构')
    const printTree = (items: MenuInfo[], level = 0) => {
      for (const item of items) {
        const indent = '  '.repeat(level)
        const icon = item.icon ? `[${item.icon}] ` : ''
        const path = item.component ? ` (${item.path})` : ''
        console.log(`${indent}├─ ${icon}${item.title}${path}`)

        if (item.children && item.children.length > 0) {
          printTree(item.children, level + 1)
        }
      }
    }
    printTree(menus)
    console.groupEnd()
  }

  /**
   * 验证菜单完整性
   */
  static validateMenus(menus: MenuInfo[]): string[] {
    const errors: string[] = []
    const visited = new Set<string>()

    const validate = (items: MenuInfo[], level = 0) => {
      for (const item of items) {
        // 检查重复的路径
        if (visited.has(item.path)) {
          errors.push(`❌ 重复的菜单路径: ${item.path}`)
        }
        visited.add(item.path)

        // 检查必填字段
        if (!item.title) {
          errors.push(`❌ 菜单缺少标题: ${item.path}`)
        }

        // 检查顺序
        if (typeof item.order !== 'number') {
          errors.push(`⚠️ 菜单顺序不合法: ${item.path}`)
        }

        if (item.children && item.children.length > 0) {
          validate(item.children, level + 1)
        }
      }
    }

    validate(menus)
    return errors
  }
}
