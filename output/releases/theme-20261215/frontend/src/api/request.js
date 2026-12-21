/**
 * Axios instance + interceptors.
 *
 * The backend wraps every response as `{ code, message, data }` where
 * `code === 0` means success. This module unwraps that envelope so callers get
 * `data` directly, surfaces a unified ElMessage on failure, attaches the JWT
 * bearer token, and bounces to /login on 401.
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '@/router'
import { useAuthStore } from '@/stores/auth'
import { redirectExpiredSession } from '@/utils/authSession'

const service = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 30000,
})

// --- request: inject bearer token ------------------------------------------ #
service.interceptors.request.use(async (config) => {
  const auth = useAuthStore()
  // Access tokens are short-lived; renew one that is about to expire before
  // spending it. `skipAuthRefresh` breaks the recursion on the refresh call.
  if (!config.skipAuthRefresh) {
    await auth.ensureFreshToken()
  }
  if (auth.token) {
    config.headers.Authorization = `Bearer ${auth.token}`
  }
  return config
})

// --- response: unwrap envelope + centralised error handling ---------------- #
service.interceptors.response.use(
  (response) => {
    const body = response.data
    // Non-enveloped responses (blobs, etc.) pass through untouched.
    if (body == null || typeof body !== 'object' || !('code' in body)) {
      return body
    }
    if (body.code === 0) {
      return body.data
    }
    ElMessage.error(body.message || '请求失败')
    return Promise.reject(new Error(body.message || '请求失败'))
  },
  (error) => {
    if (error.config?.url === '/auth/login') return Promise.reject(error)
    const { response } = error
    if (response) {
      const { status, data } = response
      const message = data?.message || error.message || '网络错误'
      if (status === 403 && data?.data?.reason === 'password_change_required') {
        const auth = useAuthStore()
        auth.setUser({ ...auth.user, must_change_password: true, permissions: [] })
        router.replace('/change-password')
      } else if (status === 401) {
        const auth = useAuthStore()
        auth.clear()
        redirectExpiredSession(router)
      } else {
        ElMessage.error(message)
      }
    } else {
      ElMessage.error('无法连接到服务器，请检查网络')
    }
    return Promise.reject(error)
  },
)

export default service
