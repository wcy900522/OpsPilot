<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>权限管理</h2>
          <el-button type="primary" @click="showCreateDialog = true">
            新增权限
          </el-button>
        </div>
      </template>

      <el-alert
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 16px"
        title="权限为系统能力清单，按资源分组。角色的具体授权请在「角色管理 - 分配权限」中设置。"
      />

      <el-table
        :data="permissions"
        stripe
        row-key="id"
        default-expand-all
        v-loading="loading"
      >
        <el-table-column prop="name" label="权限名称" min-width="180" />
        <el-table-column prop="code" label="编码" width="160" />
        <el-table-column prop="resource" label="资源" width="140" />
        <el-table-column prop="action" label="动作" width="120" />
        <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip />
      </el-table>
    </el-card>

    <!-- 新增权限对话框 -->
    <el-dialog v-model="showCreateDialog" title="新增权限" width="520px">
      <el-form ref="formRef" :model="formData" :rules="formRules" label-width="90px">
        <el-form-item label="权限名称" prop="name">
          <el-input v-model="formData.name" placeholder="如 用户:创建" />
        </el-form-item>
        <el-form-item label="权限编码" prop="code">
          <el-input v-model="formData.code" placeholder="如 user:create" />
        </el-form-item>
        <el-form-item label="资源" prop="resource">
          <el-input v-model="formData.resource" placeholder="如 user" />
        </el-form-item>
        <el-form-item label="动作" prop="action">
          <el-input v-model="formData.action" placeholder="如 create / read / update" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="formData.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreateDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import * as systemApi from '@/api/system'

const loading = ref(false)
const saving = ref(false)
const permissions = ref<any[]>([])
const showCreateDialog = ref(false)
const formRef = ref<FormInstance>()

const formData = reactive({
  name: '',
  code: '',
  resource: '',
  action: '',
  description: '',
})

const formRules: FormRules = {
  name: [{ required: true, message: '请输入权限名称', trigger: 'blur' }],
  code: [{ required: true, message: '请输入权限编码', trigger: 'blur' }],
}

const loadPermissions = async () => {
  loading.value = true
  try {
    permissions.value = (await systemApi.listPermissions()) || []
  } catch {
    /* handled by interceptor */
  } finally {
    loading.value = false
  }
}

const handleSave = async () => {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    await systemApi.createPermission({ ...formData })
    ElMessage.success('权限创建成功')
    showCreateDialog.value = false
    Object.assign(formData, {
      name: '',
      code: '',
      resource: '',
      action: '',
      description: '',
    })
    loadPermissions()
  } catch {
    /* handled by interceptor */
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  loadPermissions()
})
</script>

<style scoped lang="less">
.page-container {
  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;

    h2 {
      margin: 0;
      font-size: 18px;
    }
  }
}
</style>
