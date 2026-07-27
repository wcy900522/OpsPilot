import { ElMessage } from 'element-plus'

const TOKEN_KEY = 'opspilot_token'
const USER_KEY = 'opspilot_user'

let redirectPromise = null

export function clearAuthStorage() {
  sessionStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(USER_KEY)
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
  localStorage.removeItem('token')
}

export function redirectExpiredSession(router) {
  clearAuthStorage()
  if (router.currentRoute.value.path === '/login') return Promise.resolve()
  if (redirectPromise) return redirectPromise

  const redirect = router.currentRoute.value.fullPath
  ElMessage.error('登录已过期，请重新登录')
  redirectPromise = Promise.resolve(router.replace({
    path: '/login',
    query: redirect && redirect !== '/login' ? { redirect } : undefined,
  })).finally(() => {
    redirectPromise = null
  })
  return redirectPromise
}
