/**
 * 权限判断 composable。
 *
 * 与侧边栏菜单过滤 (DefaultLayout) 使用同一套判定规则：
 *   - admin 角色拥有全部权限；
 *   - 其余角色按后端 `/auth/me` 返回的 `permissions` 数组 (形如
 *     `cloud_resource:lifecycle`) 精确匹配。
 *
 * 后端权限码由 `resource:action` 拼成 (见 init_default_data.py)，
 * 因此前端判断时必须传入完整的 `resource:action` 码。
 */
import { computed } from 'vue'
import { useAuthStore } from '@/stores/auth'

export function usePermission() {
  const auth = useAuthStore()

  const isAdmin = computed(() => (auth.user?.role || '') === 'admin')

  const permissionSet = computed(() => new Set(auth.user?.permissions || []))

  /** 是否拥有某个权限码 (admin 恒为 true)。 */
  function can(code: string): boolean {
    if (isAdmin.value) return true
    if (!code) return true
    return permissionSet.value.has(code)
  }

  /** 是否拥有任意一个权限码。 */
  function canAny(codes: string[]): boolean {
    if (isAdmin.value) return true
    return codes.some((c) => permissionSet.value.has(c))
  }

  return { can, canAny, isAdmin }
}
