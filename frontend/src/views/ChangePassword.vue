<template>
  <main class="password-page">
    <section class="password-panel" aria-labelledby="password-title">
      <AppearanceButton class="theme-button" />
      <h1 id="password-title">修改密码</h1>
      <p>管理员已重置你的密码。请设置自己的新密码后继续使用平台。</p>
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent="submit">
        <el-form-item label="当前密码" prop="old_password">
          <el-input v-model="form.old_password" type="password" show-password autocomplete="current-password" />
        </el-form-item>
        <el-form-item label="新密码" prop="new_password">
          <el-input v-model="form.new_password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <p class="policy">12–72 UTF-8 字节，包含大小写字母、数字、符号中的至少三类。</p>
        <el-form-item label="确认新密码" prop="confirmation">
          <el-input v-model="form.confirmation" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="saving">保存并重新登录</el-button>
        <el-button :disabled="saving" @click="logout">退出登录</el-button>
      </el-form>
    </section>
  </main>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { changePassword } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import AppearanceButton from '@/components/common/AppearanceButton.vue'

const router = useRouter()
const auth = useAuthStore()
const formRef = ref<FormInstance>()
const saving = ref(false)
const form = reactive({ old_password: '', new_password: '', confirmation: '' })
const rules: FormRules = {
  old_password: [{ required: true, message: '请输入当前密码', trigger: 'blur' }],
  new_password: [{ required: true, message: '请输入新密码', trigger: 'blur' }],
  confirmation: [{ validator: (_rule, value, callback) => {
    callback(value && value === form.new_password ? undefined : new Error('两次输入的新密码不一致'))
  }, trigger: 'blur' }],
}
async function submit() {
  if (saving.value || !await formRef.value?.validate().catch(() => false)) return
  saving.value = true
  try {
    await changePassword({ old_password: form.old_password, new_password: form.new_password })
    auth.clear()
    ElMessage.success('密码已修改，请使用新密码登录')
    await router.replace('/login')
  } catch {
    // The request interceptor displays validation and authentication failures.
  } finally {
    form.old_password = form.new_password = form.confirmation = ''
    saving.value = false
  }
}
async function logout() {
  await auth.logout()
  await router.replace('/login')
}
</script>

<style scoped>
.password-page { min-height: 100vh; display: grid; place-items: center; padding: 24px; background: var(--bg-page); }
.theme-button { float: right; }
.password-panel { min-width: 0; width: min(100%, 460px); padding: 24px; border: 1px solid var(--divider); border-radius: var(--radius-lg); background: var(--bg-container); }
@media (max-width: 440px) {
  .password-page { padding: 12px; grid-template-columns: minmax(0,1fr); }
  .password-panel { padding: 16px; }
  .el-form > .el-button { width: 100%; margin: 8px 0 0; }
}
h1 { margin: 0 0 16px; }
p { margin-bottom: 24px; line-height: 1.6; color: var(--text-secondary); }
.policy { font-size: 13px; }
</style>
