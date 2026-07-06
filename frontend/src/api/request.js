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

const service = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 30000,
})

// --- request: inject bearer token ------------------------------------------ #
service.interceptors.request.use((config) => {
  const auth = useAuthStore()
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
    const { response } = error
    if (response) {
      const { status, data } = response
      const message = data?.message || error.message || '网络错误'
      if (status === 401) {
        const auth = useAuthStore()
        auth.clear()
        if (router.currentRoute.value.name !== 'login') {
          ElMessage.error('登录已过期，请重新登录')
          router.replace({
            name: 'login',
            query: { redirect: router.currentRoute.value.fullPath },
          })
        }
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
