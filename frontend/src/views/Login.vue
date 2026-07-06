<template>
  <div class="login-page">
    <div class="login-shell">
      <section class="login-insight">
        <div class="brand-lockup">
          <span class="logo">OP</span>
          <div>
            <h1>OpsPilot</h1>
            <p>企业级多云资源与运维控制台</p>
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
    linear-gradient(rgba(137, 154, 178, 0.055) 1px, transparent 1px),
    linear-gradient(90deg, rgba(137, 154, 178, 0.055) 1px, transparent 1px),
    linear-gradient(135deg, #080c12 0%, #111923 52%, #0b1118 100%);
  background-size: 44px 44px, 44px 44px, auto;
}

.login-page::before {
  content: '';
  position: absolute;
  inset: 0 0 auto;
  height: 42%;
  background: linear-gradient(
    180deg,
    rgba(79, 140, 255, 0.16),
    rgba(45, 212, 191, 0.05),
    transparent
  );
  opacity: 0.72;
  z-index: -1;
}

.login-shell {
  position: relative;
  z-index: 1;
  width: min(960px, calc(100vw - 48px));
  min-height: 560px;
  display: grid;
  grid-template-columns: 1.08fr 0.92fr;
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.05), rgba(255, 255, 255, 0.014)),
    rgba(17, 25, 35, 0.9);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  overflow: hidden;
  box-shadow: var(--shadow-lg), inset 0 1px 0 rgba(255, 255, 255, 0.055);
  animation: fade-up 0.6s ease both;
}

.login-insight {
  padding: 44px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background:
    linear-gradient(135deg, rgba(79, 140, 255, 0.16), rgba(45, 212, 191, 0.06)),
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
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, var(--color-primary), var(--color-accent));
  color: #fff;
  font-size: 17px;
  font-weight: 800;
  box-shadow: 0 14px 30px rgba(79, 140, 255, 0.28);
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
  border-radius: 8px;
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
  border-radius: 6px;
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
