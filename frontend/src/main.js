import { createApp } from 'vue'
import { createPinia } from 'pinia'
// Self-hosted Inter (weights 400/500/600/700) — no external CDN, works air-gapped.
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'

import App from './App.vue'
import router from './router'
import './styles/index.css'

const app = createApp(App)
const pinia = createPinia()

// Compatibility for legacy V3 pages that import raw axios directly.
// Keep the original Axios response shape because those pages read response.data.data.
axios.defaults.timeout = 30000
axios.interceptors.request.use((config) => {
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
      sessionStorage.removeItem('opspilot_token')
      sessionStorage.removeItem('opspilot_user')
      localStorage.removeItem('opspilot_token')
      localStorage.removeItem('opspilot_user')
      localStorage.removeItem('token')
      if (router.currentRoute.value.path !== '/login') {
        ElMessage.error('登录已过期，请重新登录')
        router.replace({
          path: '/login',
          query: { redirect: router.currentRoute.value.fullPath },
        })
      }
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
