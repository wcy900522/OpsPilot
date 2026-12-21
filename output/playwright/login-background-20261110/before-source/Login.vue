<template>
  <div class="login-page">
    <div class="login-shell">
      <section class="login-insight">
        <div class="brand-lockup">
          <span class="logo">ICH</span>
          <div>
            <h1>InfraControlHub</h1>
            <p>企业级云与 IT 基础设施统一运营平台</p>
          </div>
        </div>

        <div class="signal-grid">
          <div class="signal-item">
            <el-icon><Monitor /></el-icon>
            <span>CMDB</span>
            <strong>Unified</strong>
          </div>
          <div class="signal-item">
            <el-icon><Connection /></el-icon>
            <span>Ops</span>
            <strong>Live</strong>
          </div>
          <div class="signal-item">
            <el-icon><DataAnalysis /></el-icon>
            <span>Audit</span>
            <strong>Traceable</strong>
          </div>
        </div>

        <div class="insight-footer">
          <span>API</span>
          <span>Assets</span>
          <span>Terminal</span>
          <span>RBAC</span>
        </div>
      </section>

      <section class="login-card">
        <div class="login-brand">
          <span class="form-kicker">Secure Access</span>
          <h2>登录控制台</h2>
          <p class="subtitle">使用平台账号进入运维工作区</p>
        </div>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          size="large"
          @submit.prevent="onSubmit"
        >
          <el-form-item prop="username">
            <el-input
              v-model="form.username"
              placeholder="用户名"
              :prefix-icon="User"
              autocomplete="username"
            />
          </el-form-item>
          <el-form-item prop="password">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="密码"
              :prefix-icon="Lock"
              show-password
              autocomplete="current-password"
              @keyup.enter="onSubmit"
            />
          </el-form-item>
          <el-form-item>
            <el-button
              type="primary"
              class="submit"
              :loading="loading"
              native-type="submit"
            >
              登录
            </el-button>
          </el-form-item>
        </el-form>

        <p class="hint text-muted">请输入由管理员分配的账号</p>
      </section>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Connection, DataAnalysis, Lock, Monitor, User } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const formRef = ref()
const loading = ref(false)
const form = reactive({ username: 'admin', password: '' })

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function onSubmit() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  loading.value = true
  try {
    await auth.login({ username: form.username, password: form.password })
    ElMessage.success('登录成功')
    const redirect = route.query.redirect
    router.replace(typeof redirect === 'string' ? redirect : '/dashboard')
  } catch {
    // request.js already surfaced the error message.
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  position: relative;
  isolation: isolate;
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background:
    radial-gradient(1000px 500px at 20% -10%, rgba(59, 130, 246, 0.12), transparent 60%),
    radial-gradient(900px 500px at 90% 110%, rgba(34, 211, 238, 0.06), transparent 55%),
    var(--bg-page);
}

.login-shell {
  position: relative;
  z-index: 1;
  width: min(960px, calc(100vw - 48px));
  min-height: 560px;
  display: grid;
  grid-template-columns: 1.08fr 0.92fr;
  background: var(--glass-bg-strong);
  backdrop-filter: blur(var(--glass-blur));
  -webkit-backdrop-filter: blur(var(--glass-blur));
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-lg);
  overflow: hidden;
  box-shadow: var(--glass-shadow);
  animation: fade-up 0.6s var(--ease-out) both;
}

.login-insight {
  padding: 44px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background:
    linear-gradient(150deg, rgba(59, 130, 246, 0.12), rgba(34, 211, 238, 0.04)),
    rgba(255, 255, 255, 0.02);
  border-right: 1px solid var(--divider);
}

.brand-lockup {
  display: flex;
  align-items: center;
  gap: 14px;
}

.brand-lockup .logo,
.login-brand .logo {
  width: 48px;
  height: 48px;
  border-radius: var(--radius);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--color-primary);
  color: var(--color-on-primary);
  font-size: 13px;
  font-weight: 800;
  box-shadow: 0 10px 24px rgba(59, 130, 246, 0.32);
}

.brand-lockup h1 {
  margin: 0;
  font-size: 30px;
  font-weight: 800;
  line-height: 1.1;
  color: var(--text-primary);
}

.brand-lockup p {
  margin: 6px 0 0;
  color: var(--text-secondary);
  font-size: 14px;
}

.signal-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
}

.signal-item {
  min-height: 118px;
  padding: 16px;
  border: 1px solid rgba(161, 176, 197, 0.24);
  border-radius: var(--radius);
  background: rgba(8, 12, 18, 0.24);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}

.signal-item .el-icon {
  color: var(--color-primary-light);
  font-size: 22px;
}

.signal-item span {
  color: var(--text-tertiary);
  font-size: 12px;
  font-weight: 700;
}

.signal-item strong {
  color: var(--text-primary);
  font-size: 18px;
  line-height: 1;
}

.insight-footer {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.insight-footer span {
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  background: rgba(255, 255, 255, 0.055);
  border: 1px solid rgba(161, 176, 197, 0.22);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 600;
}

.login-card {
  padding: 48px 42px 34px;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.login-brand {
  margin-bottom: 28px;
}

.form-kicker {
  display: block;
  margin-bottom: 8px;
  color: var(--color-accent);
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0;
  text-transform: uppercase;
}

.login-brand h2 {
  margin: 0 0 8px;
  font-size: 28px;
  font-weight: 800;
  letter-spacing: 0;
  color: var(--text-primary);
  line-height: 1.15;
}
.subtitle {
  margin: 0;
  color: var(--text-tertiary);
  font-size: 13px;
  letter-spacing: 0;
}
.submit {
  width: 100%;
  letter-spacing: 0;
  font-weight: 700;
}
.hint {
  font-size: 12px;
  margin: 10px 0 0;
}

@media (max-width: 820px) {
  .login-shell {
    width: min(440px, calc(100vw - 32px));
    grid-template-columns: 1fr;
    min-height: auto;
  }

  .login-insight {
    display: none;
  }

  .login-card {
    padding: 36px 28px 26px;
  }
}
</style>
