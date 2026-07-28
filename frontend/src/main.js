import { createApp } from 'vue'
import { createPinia } from 'pinia'
// Self-hosted Inter (weights 400/500/600/700) — no external CDN, works air-gapped.
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import { ElMessage } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import axios from 'axios'

import App from './App.vue'
import router from './router'
import './styles/index.css'
import { useAuthStore } from './stores/auth'
import { redirectExpiredSession } from './utils/authSession'

const app = createApp(App)
const pinia = createPinia()

// Compatibility for legacy V3 pages that import raw axios directly.
// Keep the original Axios response shape because those pages read response.data.data.
const API_BASE = import.meta.env.VITE_API_BASE || '/api'
axios.defaults.timeout = 30000
axios.defaults.baseURL = API_BASE
axios.interceptors.request.use((config) => {
  // 兼容旧版页面：这些页面在 URL 里硬编码了 `/api` 前缀。剥离它，改由 baseURL
  // (VITE_API_BASE，默认 '/api') 统一拼接，避免出现 `/api/api/...` 双前缀。
  if (config.url && config.url.startsWith('/api/')) {
    config.url = config.url.slice(4)
  }
  const token = sessionStorage.getItem('opspilot_token') || localStorage.getItem('opspilot_token') || localStorage.getItem('token')
  if (token) {
    sessionStorage.setItem('opspilot_token', token)
    localStorage.removeItem('opspilot_token')
    localStorage.removeItem('token')
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})
axios.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      useAuthStore(pinia).clear()
      redirectExpiredSession(router)
    } else {
      // 非 401 错误此前被静默吞掉；统一读后端 { code, message } 并提示。
      const data = error.response?.data
      const message =
        (data && typeof data === 'object' ? data.message : '') || error.message || '请求失败'
      ElMessage.error(message)
    }
    return Promise.reject(error)
  },
)

// Register all Element Plus icons globally so templates can use <el-icon><Foo/></el-icon>.
for (const [name, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(name, component)
}

app.use(pinia)
app.use(router)
app.use(ElementPlus, { locale: zhCn })

app.mount('#app')
