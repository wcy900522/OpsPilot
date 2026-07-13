<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>用户管理</h2>
          <el-button type="primary" @click="handleCreate">新增用户</el-button>
        </div>
      </template>

      <!-- 筛选 -->
      <el-row :gutter="20" class="filter-row">
        <el-col :span="6">
          <el-input
            v-model="filters.username"
            placeholder="用户名"
            clearable
            @keyup.enter="handleSearch"
          />
        </el-col>
        <el-col :span="6">
          <el-input
            v-model="filters.email"
            placeholder="邮箱"
            clearable
            @keyup.enter="handleSearch"
          />
        </el-col>
        <el-col :span="6">
          <el-select v-model="filters.status" placeholder="状态" clearable>
            <el-option label="启用" value="active" />
            <el-option label="禁用" value="inactive" />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-button type="primary" @click="handleSearch">查询</el-button>
          <el-button @click="handleReset">重置</el-button>
        </el-col>
      </el-row>

      <!-- 用户列表 -->
      <el-table :data="users" stripe style="margin-top: 20px" v-loading="loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="username" label="用户名" min-width="180" />
        <el-table-column prop="email" label="邮箱" min-width="160" show-overflow-tooltip />
        <el-table-column prop="full_name" label="姓名" width="120" />
        <el-table-column prop="role" label="角色" width="120">
          <template #default="{ row }">
            <el-tag>{{ roleLabel(row.role) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'warning'">
              {{ row.status === 'active' ? '启用' : '禁用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="170" />
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>

      <!-- 分页 -->
      <el-pagination
        v-model:current-page="pagination.current"
        v-model:page-size="pagination.size"
        :page-sizes="[10, 20, 50, 100]"
        :total="pagination.total"
        layout="total, sizes, prev, pager, next, jumper"
        style="margin-top: 20px; justify-content: flex-end"
        @size-change="loadUsers"
        @current-change="loadUsers"
      />
    </el-card>

    <!-- 创建/编辑对话框 -->
    <el-dialog
      v-model="showFormDialog"
      :title="editingId ? '编辑用户' : '新增用户'"
      width="600px"
    >
      <el-form ref="formRef" :model="formData" :rules="formRules" label-width="100px">
        <el-form-item label="用户名" prop="username">
          <el-input
            v-model="formData.username"
            :disabled="!!editingId"
            placeholder="请输入用户名"
          />
        </el-form-item>
        <el-form-item label="姓名">
          <el-input v-model="formData.full_name" placeholder="请输入姓名" />
        </el-form-item>
        <el-form-item label="邮箱">
          <el-input v-model="formData.email" placeholder="请输入邮箱" />
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-select v-model="formData.role" placeholder="请选择角色" style="width: 100%">
            <el-option
              v-for="role in roles"
              :key="role.id"
              :label="role.name"
              :value="role.code"
            />
          </el-select>
        </el-form-item>
        <el-form-item :label="editingId ? '重置密码' : '密码'" :prop="editingId ? '' : 'password'">
          <el-input
            v-model="formData.password"
            :placeholder="editingId ? '留空则不修改密码' : '请输入密码'"
            type="password"
            show-password
          />
        </el-form-item>
        <el-form-item label="确认密码">
          <el-input
            v-model="formData.confirm_password"
            placeholder="请再次输入密码"
            type="password"
            show-password
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showFormDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>

    <!-- 分配角色对话框 -->
    <el-dialog v-model="showRoleDialog" title="分配角色" width="480px">
      <el-form label-width="100px">
        <el-form-item label="用户">{{ roleTarget?.username }}</el-form-item>
        <el-form-item label="角色">
          <el-select v-model="selectedRole" placeholder="请选择角色" style="width: 100%">
            <el-option
              v-for="role in roles"
              :key="role.id"
              :label="role.name"
              :value="role.code"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showRoleDialog = false">取消</el-button>
        <el-button type="primary" :loading="savingRole" @click="handleConfirmRole">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Edit, UserFilled, SwitchButton, Delete } from '@element-plus/icons-vue'
import type { FormInstance, FormRules } from 'element-plus'
import * as systemApi from '@/api/system'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const saving = ref(false)
const savingRole = ref(false)
const users = ref<any[]>([])
const roles = ref<any[]>([])
const showFormDialog = ref(false)
const showRoleDialog = ref(false)
const editingId = ref<number | null>(null)
const roleTarget = ref<any>(null)
const selectedRole = ref('')
const formRef = ref<FormInstance>()

const pagination = reactive({ current: 1, size: 20, total: 0 })
const filters = reactive({ username: '', email: '', status: '' })

const formData = reactive({
  username: '',
  full_name: '',
  email: '',
  role: 'viewer',
  password: '',
  confirm_password: '',
})

const formRules: FormRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

const roleNameMap = computed<Record<string, string>>(() => {
  const map: Record<string, string> = {
    admin: '管理员',
    operator: '运维',
    developer: '开发',
    viewer: '只读',
  }
  for (const role of roles.value) map[role.code] = role.name
  return map
})

const roleLabel = (code: string) => roleNameMap.value[code] || code

const loadUsers = async () => {
  loading.value = true
  try {
    const data = await systemApi.listUsers({
      skip: (pagination.current - 1) * pagination.size,
      limit: pagination.size,
      username: filters.username || undefined,
      email: filters.email || undefined,
      status: filters.status || undefined,
    })
    users.value = data?.items || []
    pagination.total = data?.total || 0
  } catch {
    // request.js already surfaced the error message.
  } finally {
    loading.value = false
  }
}

const loadRoles = async () => {
  try {
    roles.value = (await systemApi.listRoles()) || []
  } catch {
    /* handled by interceptor */
  }
}

const handleSearch = () => {
  pagination.current = 1
  loadUsers()
}

const handleReset = () => {
  filters.username = ''
  filters.email = ''
  filters.status = ''
  pagination.current = 1
  loadUsers()
}

const resetForm = () => {
  formData.username = ''
  formData.full_name = ''
  formData.email = ''
  formData.role = 'viewer'
  formData.password = ''
  formData.confirm_password = ''
  formRef.value?.clearValidate()
}

const handleCreate = () => {
  editingId.value = null
  resetForm()
  showFormDialog.value = true
}

const handleEdit = (user: any) => {
  editingId.value = user.id
  formData.username = user.username
  formData.full_name = user.full_name || ''
  formData.email = user.email || ''
  formData.role = user.role || 'viewer'
  formData.password = ''
  formData.confirm_password = ''
  formRef.value?.clearValidate()
  showFormDialog.value = true
}

const handleSave = async () => {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  if (formData.password && formData.password !== formData.confirm_password) {
    ElMessage.error('两次输入的密码不一致')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      const payload: Record<string, any> = {
        full_name: formData.full_name,
        email: formData.email,
        role: formData.role,
      }
      if (formData.password) payload.password = formData.password
      await systemApi.updateUser(editingId.value, payload)
      ElMessage.success('用户更新成功')
    } else {
      await systemApi.createUser({
        username: formData.username,
        full_name: formData.full_name,
        email: formData.email,
        role: formData.role,
        password: formData.password,
      })
      ElMessage.success('用户创建成功')
    }
    showFormDialog.value = false
    editingId.value = null
    loadUsers()
  } catch {
    /* handled by interceptor */
  } finally {
    saving.value = false
  }
}

const handleToggleStatus = async (user: any) => {
  const newStatus = user.status === 'active' ? 'inactive' : 'active'
  try {
    await systemApi.updateUser(user.id, { status: newStatus })
    user.status = newStatus
    ElMessage.success('状态更新成功')
  } catch {
    /* handled by interceptor */
  }
}

const handleDelete = async (user: any) => {
  try {
    await ElMessageBox.confirm(`确定删除用户 "${user.username}" 吗?`, '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await systemApi.deleteUser(user.id)
    ElMessage.success('用户删除成功')
    loadUsers()
  } catch {
    /* handled by interceptor */
  }
}

const handleAssignRole = (user: any) => {
  roleTarget.value = user
  selectedRole.value = user.role
  showRoleDialog.value = true
}

const handleConfirmRole = async () => {
  if (!roleTarget.value) return
  if (!selectedRole.value) {
    ElMessage.error('请选择角色')
    return
  }
  savingRole.value = true
  try {
    await systemApi.setUserRole(roleTarget.value.id, selectedRole.value)
    ElMessage.success('角色分配成功')
    showRoleDialog.value = false
    loadUsers()
  } catch {
    /* handled by interceptor */
  } finally {
    savingRole.value = false
  }
}

const rowActions = (row: any) => [
  { label: '编辑', icon: Edit, type: 'primary', pinned: true, onClick: () => handleEdit(row) },
  { label: '分配角色', icon: UserFilled, type: 'info', onClick: () => handleAssignRole(row) },
  {
    label: row.status === 'active' ? '禁用' : '启用',
    icon: SwitchButton,
    type: row.status === 'active' ? 'danger' : 'success',
    onClick: () => handleToggleStatus(row),
  },
  { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => handleDelete(row) },
]

onMounted(() => {
  loadUsers()
  loadRoles()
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

  .filter-row {
    margin-bottom: 20px;
  }
}
</style>
