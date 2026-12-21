<template>
  <div class="page-container ui-workbench">
    <PageHeader :title="&quot;用户管理&quot;" icon="Setting" accent="var(--color-primary)"><template #actions><el-button v-if="can('user:create')" type="primary" @click="handleCreate">新增用户</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard>


      <!-- 筛选 -->
      <ListFilterBar>
        <el-input class="list-filter-search"
            v-model="filters.username"
            placeholder="用户名"
            clearable
            @keyup.enter="handleSearch"
          />
        <el-input
            v-model="filters.email"
            placeholder="邮箱"
            clearable
            @keyup.enter="handleSearch"
          />
        <el-select v-model="filters.status" placeholder="状态" clearable>
            <el-option label="启用" value="active" />
            <el-option label="禁用" value="inactive" />
          </el-select>
        <div class="list-filter-actions">
          <el-button @click="handleReset">重置</el-button>
          <el-button type="primary" @click="handleSearch">查询</el-button>
        </div>
      </ListFilterBar>

      <!-- 用户列表 -->
      <el-table class="list-data-table" :data="users" stripe v-loading="(loading) || pageQueryState.loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column v-bind="listColumns.name" prop="username" label="用户名" />
        <el-table-column prop="email" label="邮箱" min-width="160" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.key" prop="full_name" label="姓名" />
        <el-table-column prop="role" label="角色" width="120">
          <template #default="{ row }">
            <el-tag>{{ roleLabel(row.role) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'warning'">
              {{ row.status === 'active' ? '启用' : '禁用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间" />
        <el-table-column v-if="canAny(['user:update', 'user:disable', 'user:delete']) || isAdmin" v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="pagination.current" :page-size="pagination.size" :total="pageQueryState.error ? null : (pagination.total)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { pagination.current = value; loadUsers() }" @size-change="value => { pagination.size = value; pagination.current = 1; loadUsers() }" />
      </template>

    </DataTableCard>

    <!-- 创建/编辑对话框 -->
    <el-dialog
      :close-on-click-modal="!saving" :close-on-press-escape="!saving" :show-close="!saving" v-model="showFormDialog"
      :title="editingId ? '编辑用户' : '新增用户'"
      width="600px"
    >
      <el-form class="grouped-form" :disabled="saving" ref="formRef" :model="formData" :rules="formRules" label-width="100px">
        <h3 class="form-section-title">用户资料</h3>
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
        <h3 v-if="!editingId || canAssignRole || canResetPassword" class="form-section-title">角色与登录安全</h3>
        <el-form-item v-if="!editingId || canAssignRole" label="角色" prop="role">
          <el-select v-model="formData.role" placeholder="请选择角色" style="width: 100%">
            <el-option
              v-for="role in assignableRoles"
              :key="role.id"
              :label="role.name"
              :value="role.code"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="!editingId" label="密码" prop="password">
          <el-input
            v-model="formData.password"
            placeholder="请输入密码"
            type="password"
            show-password
          />
        </el-form-item>
        <el-form-item v-if="!editingId" label="确认密码">
          <el-input
            v-model="formData.confirm_password"
            placeholder="请再次输入密码"
            type="password"
            show-password
          />
        </el-form-item>
        <el-form-item v-else-if="canResetPassword" label="密码重置">
          <div class="password-reset-action">
            <el-button type="warning" :loading="resettingPassword" @click="handleResetPassword">
              生成一次性临时密码
            </el-button>
            <span>重置会吊销现有会话，并要求用户下次登录后立即修改密码。</span>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="showFormDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="showTemporaryPasswordDialog"
      title="一次性临时密码"
      width="520px"
      :close-on-click-modal="false"
      @closed="temporaryPassword = ''"
    >
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        title="此密码仅在本次操作后显示。请通过受控渠道交给用户；用户首次登录必须修改。"
      />
      <el-input v-model="temporaryPassword" readonly class="temporary-password-input">
        <template #append>
          <el-button @click="copyTemporaryPassword">复制</el-button>
        </template>
      </el-input>
      <template #footer>
        <el-button type="primary" @click="showTemporaryPasswordDialog = false">完成</el-button>
      </template>
    </el-dialog>

    <!-- 分配角色对话框 -->
    <el-dialog :close-on-click-modal="!savingRole" :close-on-press-escape="!savingRole" :show-close="!savingRole" v-model="showRoleDialog" title="分配角色" width="480px">
      <el-form label-width="100px">
        <el-form-item label="用户">{{ roleTarget?.username }}</el-form-item>
        <el-form-item label="角色">
          <el-select :disabled="savingRole" v-model="selectedRole" placeholder="请选择角色" style="width: 100%">
            <el-option
              v-for="role in assignableRoles"
              :key="role.id"
              :label="role.name"
              :value="role.code"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="savingRole" @click="showRoleDialog = false">取消</el-button>
        <el-button type="primary" :loading="savingRole" @click="handleConfirmRole">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ref, reactive, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Edit, UserFilled, SwitchButton, Delete } from '@element-plus/icons-vue'
import type { FormInstance, FormRules } from 'element-plus'
import * as systemApi from '@/api/system'
import TableActions from '@/components/common/TableActions.vue'
import { usePermission } from '@/composables/usePermission'
import { useAuthStore } from '@/stores/auth'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const { can, canAny, isAdmin } = usePermission()
const auth = useAuthStore()
const canAssignRole = computed(() => isAdmin.value && can('user:assign_role') && editingId.value !== auth.user?.id)
const canResetPassword = computed(() => isAdmin.value && can('user:reset_password') && editingId.value !== auth.user?.id)
const levels: Record<string, number> = { admin: 80, operator: 50, viewer: 10 }
const canManage = (row: any) => (levels[row.role] || 10) <= (levels[auth.user?.role] || 10)

const loading = ref(false)
const saving = ref(false)
const resettingPassword = ref(false)
const savingRole = ref(false)
const users = ref<any[]>([])
const roles = ref<any[]>([])
const assignableRoles = computed(() => roles.value.filter((role) => (levels[role.code] || 10) <= (levels[auth.user?.role] || 10)))
const showFormDialog = ref(false)
const showRoleDialog = ref(false)
const showTemporaryPasswordDialog = ref(false)
const temporaryPassword = ref('')
const editingId = ref<number | null>(null)
// 编辑前的角色，用于判断是否真的需要调用管理员专用的改角色接口
const originalRole = ref('')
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

// 与后端 app/core/password_policy.py 保持一致：12-72 UTF-8 字节，且包含
// 小写/大写/数字/符号中的至少三类。这里只做即时反馈，后端仍会独立校验。
const validatePasswordStrength = (_rule: any, value: string, callback: any) => {
  if (!value) {
    callback(editingId.value ? undefined : new Error('请输入密码'))
    return
  }
  const bytes = new TextEncoder().encode(value).length
  if (bytes < 12 || bytes > 72) {
    callback(new Error('密码长度需为 12-72 字节'))
    return
  }
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(value)).length
  callback(classes < 3 ? new Error('密码需包含小写、大写、数字、符号中的至少三类') : undefined)
}

const formRules: FormRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
  password: [{ validator: validatePasswordStrength, trigger: 'blur' }],
}

const roleNameMap = computed<Record<string, string>>(() => {
  const map: Record<string, string> = {
    admin: '管理员',
    operator: '运维',
    developer: '开发',
    viewer: '只读',
    site_viewer: '全站只读',
  }
  for (const role of roles.value) map[role.code] = role.name
  return map
})

const roleLabel = (code: string) => roleNameMap.value[code] || code

const loadUsers = async () => {
  return pageQueryState.run("loadUsers", async (_isCurrentQuery) => {
  users.value=[];pagination.total=0


  loading.value = true
  try {
    const data = await systemApi.listUsers({
      skip: (pagination.current - 1) * pagination.size,
      limit: pagination.size,
      username: filters.username || undefined,
      email: filters.email || undefined,
      status: filters.status || undefined,
    })
 if (!_isCurrentQuery()) return;

    users.value = data?.items || []
    pagination.total = data?.total || 0
  } catch (queryCause) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadUsers", queryCause);

    // request.js already surfaced the error message.
  } finally {
    loading.value = false
  }

  })
}

const loadRoles = async () => {
  return pageQueryState.run("loadRoles", async (_isCurrentQuery) => {
  roles.value=[]


  try {
    const _queriedValue0 = (await systemApi.listRoles()) || [];
 if (!_isCurrentQuery()) return;
 roles.value = _queriedValue0;
 if (!_isCurrentQuery()) return;

  } catch (queryCause) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadRoles", queryCause);

    /* handled by interceptor */
  }

  })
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
  originalRole.value = ''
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
  originalRole.value = user.role || 'viewer'
  formData.password = ''
  formData.confirm_password = ''
  formRef.value?.clearValidate()
  showFormDialog.value = true
}

const handleSave = async () => {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid || saving.value) return
  if (formData.password && formData.password !== formData.confirm_password) {
    ElMessage.error('两次输入的密码不一致')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      // 后端已把"改资料 / 换角色 / 重置密码"拆成三个接口：角色和密码属于提权
      // 操作，只有管理员能调用，因此这里按需分别提交，而不是一次 PUT 全带上。
      await systemApi.updateUser(editingId.value, {
        full_name: formData.full_name,
        email: formData.email,
      })
      if (canAssignRole.value && formData.role !== originalRole.value) {
        await systemApi.setUserRole(editingId.value, formData.role)
      }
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

const handleResetPassword = async () => {
  if (!editingId.value || !canResetPassword.value) return
  try {
    await ElMessageBox.confirm(
      `确定为用户 ${formData.username} 生成一次性临时密码吗？现有会话将立即失效。`,
      '重置用户密码',
      { confirmButtonText: '生成临时密码', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }

  resettingPassword.value = true
  try {
    const result = await systemApi.resetUserPassword(editingId.value)
    if (!result?.temporary_password) {
      throw new Error('服务器未返回一次性临时密码')
    }
    temporaryPassword.value = result.temporary_password
    showTemporaryPasswordDialog.value = true
    ElMessage.success('密码已重置，用户现有会话已吊销')
  } catch {
    /* request.js already surfaced the error message */
  } finally {
    resettingPassword.value = false
  }
}

const copyTemporaryPassword = async () => {
  try {
    await navigator.clipboard.writeText(temporaryPassword.value)
    ElMessage.success('临时密码已复制')
  } catch {
    ElMessage.info('复制不可用，请手动选择并复制临时密码')
  }
}

const handleToggleStatus = async (user: any) => {
  const newStatus = user.status === 'active' ? 'inactive' : 'active'
  try {
    await systemApi.setUserStatus(user.id, newStatus)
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
  if(savingRole.value || pageQueryState.panel('loadRoles').loading || pageQueryState.panel('loadRoles').error)return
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
  { label: '编辑', icon: Edit, type: 'primary', pinned: true, show: can('user:update') && canManage(row), onClick: () => handleEdit(row) },
  { label: '分配角色', icon: UserFilled, type: 'info', show: isAdmin.value && can('user:assign_role') && row.id !== auth.user?.id, onClick: () => handleAssignRole(row) },
  {
    label: row.status === 'active' ? '禁用' : '启用',
    icon: SwitchButton,
    type: row.status === 'active' ? 'danger' : 'success',
    show: can('user:disable') && canManage(row) && row.id !== auth.user?.id,
    onClick: () => handleToggleStatus(row),
  },
  { label: '删除', icon: Delete, type: 'danger', divided: true, show: can('user:delete') && canManage(row) && row.id !== auth.user?.id, onClick: () => handleDelete(row) },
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
