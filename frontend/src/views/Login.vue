<template>
  <div class="login-page">
    <LoginFlow />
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
            <span>资产管理</span>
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
          <AppearanceButton />
        </div>
      </section>

      <section class="login-card">
        <div class="login-brand">
          <span class="form-kicker">InfraControlHub · ICH</span>
          <h2>登录控制台</h2>
          <p class="subtitle">使用平台账号进入运维工作区</p>
        </div>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          @validate="setFieldError"
          size="large"
          @submit.prevent="onSubmit"
        >
          <el-form-item prop="username" label="用户名" for="login-username">
            <el-input
              id="login-username"
              ref="usernameInput"
              :aria-invalid="!!errors.username"
              :aria-describedby="errors.username ? 'login-username-error' : undefined"
              v-model="form.username"
              placeholder="用户名"
              :prefix-icon="User"
              autocomplete="username"
            />
            <template #error="{ error }"><span id="login-username-error" class="el-form-item__error">{{ error }}</span></template>
          </el-form-item>
          <el-form-item prop="password" label="密码" for="login-password">
            <el-input
              id="login-password"
              ref="passwordInput"
              :aria-invalid="!!errors.password"
              :aria-describedby="errors.password ? 'login-password-error' : undefined"
              v-model="form.password"
              type="password"
              placeholder="密码"
              :prefix-icon="Lock"
              show-password
              autocomplete="current-password"
            />
            <template #error="{ error }"><span id="login-password-error" class="el-form-item__error">{{ error }}</span></template>
          </el-form-item>
          <el-form-item v-if="needsOtp" prop="otp" label="管理员动态验证码" for="login-otp">
            <el-input
              id="login-otp"
              ref="otpInput"
              :aria-invalid="!!errors.otp"
              :aria-describedby="errors.otp ? 'login-otp-error' : undefined"
              v-model="form.otp"
              inputmode="numeric"
              maxlength="6"
              autocomplete="one-time-code"
              placeholder="管理员动态验证码"
              :prefix-icon="Lock"
            />
            <template #error="{ error }"><span id="login-otp-error" class="el-form-item__error">{{ error }}</span></template>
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
import { nextTick, reactive, ref, watch } from 'vue'
import AppearanceButton from '@/components/common/AppearanceButton.vue'
import LoginFlow from '@/components/login/LoginFlow.vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Connection, DataAnalysis, Lock, Monitor, User } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const formRef = ref()
const loading = ref(false)
const needsOtp = ref(false)
const usernameInput = ref(), passwordInput = ref(), otpInput = ref()
const errors = reactive({ username: false, password: false, otp: false })
const form = reactive({ username: '', password: '', otp: '' })
function setFieldError(field, valid) { errors[field] = !valid }
watch(() => form.username, () => {
  needsOtp.value = false
  errors.otp = false
  form.otp = ''
})

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  otp: [{ required: true, pattern: /^\d{6}$/, message: '请输入 6 位验证码', trigger: 'blur' }],
}

async function onSubmit() {
  if (loading.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) {
    await nextTick()
    const field = errors.username ? usernameInput : errors.password ? passwordInput : otpInput
    field.value?.focus()
    return
  }
  loading.value = true
  try {
    const credentials = { username: form.username, password: form.password }
    if (needsOtp.value) credentials.otp = form.otp
    await auth.login(credentials)
    ElMessage.success('登录成功')
    const redirect = route.query.redirect
    router.replace(typeof redirect === 'string' ? redirect : '/dashboard')
  } catch (error) {
    const response = error.response?.data
    if (response?.data?.reason === 'admin_mfa_required') {
      const retry = needsOtp.value
      needsOtp.value = true
      form.otp = ''
      await nextTick()
      otpInput.value?.focus()
      if (!retry) return
    }
    ElMessage.error(response?.message || '登录失败，请稍后重试')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  position: relative;
  isolation: isolate;
  min-height: 100dvh;
  padding: 64px 0;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background: var(--bg-page);
}

.login-shell {
  position: relative;
  z-index: 1;
  width: min(960px, calc(100vw - 48px));
  min-height: 560px;
  display: grid;
  grid-template-columns: 1.08fr 0.92fr;
  background: var(--bg-container);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-lg);
  overflow: hidden;
  box-shadow: var(--shadow-md);
  animation: fade-up var(--motion-slow) var(--ease-out) both;
}

.login-insight {
  position: relative;
  isolation: isolate;
  padding: 44px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: var(--menu-bg);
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

.signal-item:nth-child(2) { --signal: var(--data-accent); }
.signal-item:nth-child(3) { --signal: var(--support-blue); }
.signal-item .el-icon {
  color: var(--signal, var(--menu-indicator));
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
  align-items: center;
  gap: 8px;
}

.insight-footer > span {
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

@media (max-width: 900px) {
  .submit, :deep(.el-input__wrapper) { min-height: 44px; }

  .login-shell {
    width: min(440px, calc(100vw - 32px));
    grid-template-columns: 1fr;
    min-height: auto;
  }

  .login-insight {
    padding: 8px 20px;
    border-right: 0;
    border-bottom: 1px solid var(--divider);
  }

  .brand-lockup, .signal-grid {
    display: none;
  }

  .insight-footer .appearance-button { margin-left: auto; }

  .login-card {
    padding: 36px 28px 26px;
  }
}
@media (max-width: 420px) {
  .login-insight { padding-inline: 12px; }
  .insight-footer { gap: 4px; }
  .insight-footer > span { padding-inline: 5px; }
}
@media (max-width: 350px) {
  .insight-footer > span { padding-inline: 3px; border: 0; background: transparent; }
  .login-card { padding: 26px 20px 20px; }
}
</style>
