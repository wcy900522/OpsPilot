<template>
  <div class="page-container ui-workbench">
    <PageHeader :title="&quot;角色管理&quot;" icon="Setting" accent="var(--color-primary)"><template #actions><el-button v-if="isAdmin" type="primary" @click="handleCreate">新增角色</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard>


      <el-table class="list-data-table" :data="roles" stripe style="margin-top: 20px" v-loading="(loading) || pageQueryState.loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column v-bind="listColumns.name" prop="name" label="角色名称" />
        <el-table-column v-bind="listColumns.key" prop="code" label="编码" />
        <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip />
        <el-table-column label="类型" width="100">
          <template #default="{ row }">
            <el-tag :type="row.is_builtin ? 'info' : 'success'">
              {{ row.is_builtin ? '内置' : '自定义' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间" />
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </DataTableCard>

    <!-- 创建/编辑对话框 -->
    <el-dialog
      :close-on-click-modal="!saving" :close-on-press-escape="!saving" :show-close="!saving" v-model="showFormDialog"
      :title="editingId ? '编辑角色' : '新增角色'"
      width="500px"
    >
      <el-form :disabled="saving" ref="formRef" :model="formData" :rules="formRules" label-width="100px">
        <el-form-item label="角色名称" prop="name">
          <el-input v-model="formData.name" placeholder="请输入角色名称" />
        </el-form-item>
        <el-form-item label="角色编码" prop="code">
          <el-input
            v-model="formData.code"
            :disabled="!!editingId"
            placeholder="唯一编码，如 auditor"
          />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="formData.description"
            placeholder="请输入角色描述"
            type="textarea"
            :rows="3"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="showFormDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>

    <!-- 分配权限对话框 -->
    <el-dialog :close-on-click-modal="!savingPerm" :close-on-press-escape="!savingPerm" :show-close="!savingPerm" v-model="showPermDialog" :title="`${permissionReadOnly ? '查看权限' : '分配权限'} · ${permissionRole?.name}`" width="600px">
      <el-tree
        ref="permTree"
        :data="permissionTree"
        :props="{ children: 'children', label: 'label' }"
        node-key="key"
        :show-checkbox="!permissionReadOnly"
        empty-text="该角色尚未分配权限"
        default-expand-all
        style="max-height: 460px; overflow: auto"
      />
      <template #footer>
        <el-button :disabled="savingPerm" @click="showPermDialog = false">{{ permissionReadOnly ? '关闭' : '取消' }}</el-button>
        <el-button v-if="!permissionReadOnly" type="primary" :loading="savingPerm" @click="handleConfirmPermissions">
          确定
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { ref, reactive, computed, onMounted, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Edit, Key, Delete } from '@element-plus/icons-vue'
import type { FormInstance, FormRules } from 'element-plus'
import * as systemApi from '@/api/system'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { usePermission } from '@/composables/usePermission'
const { isAdmin } = usePermission()
const permissionRole = ref<{ name: string; is_builtin: boolean }>()
const permissionReadOnly = computed(() => !isAdmin.value || permissionRole.value?.is_builtin !== false)
const grantedIds = ref(new Set<number>())
const pageQueryState = usePageQuery()


const loading = ref(false)
const saving = ref(false)
const savingPerm = ref(false)
const assigningPermissions = ref(false)
const roles = ref<any[]>([])
const permissions = ref<any[]>([])
const showFormDialog = ref(false)
const showPermDialog = ref(false)
const editingId = ref<number | null>(null)
const permTargetId = ref<number | null>(null)
const permTree = ref<any>()
const formRef = ref<FormInstance>()

const formData = reactive({ name: '', code: '', description: '' })
const formRules: FormRules = {
  name: [{ required: true, message: '请输入角色名称', trigger: 'blur' }],
  code: [{ required: true, message: '请输入角色编码', trigger: 'blur' }],
}

// Permission ids are the leaf node keys; group nodes are prefixed to avoid clashes.
const permissionTree = computed(() => {
  const groups: Record<string, any> = {}
  for (const perm of permissions.value) {
    if (permissionReadOnly.value && !grantedIds.value.has(perm.id)) continue
    const resource = perm.resource || 'other'
    if (!groups[resource]) {
      groups[resource] = { key: `group:${resource}`, label: resource, children: [] }
    }
    groups[resource].children.push({
      key: perm.id,
      label: `${perm.name}（${perm.code}）`,
    })
  }
  return Object.values(groups)
})

const loadRoles = async () => {
  return pageQueryState.run("loadRoles", async (_isCurrentQuery) => {
  roles.value=[]


  loading.value = true
  try {
    const _queriedValue0 = (await systemApi.listRoles()) || [];
 if (!_isCurrentQuery()) return;
 roles.value = _queriedValue0;
 if (!_isCurrentQuery()) return;

  } catch (queryCause) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadRoles", queryCause);

    /* handled by interceptor */
  } finally {
    loading.value = false
  }

  })
}

const loadPermissions = async () => {
  return pageQueryState.run("loadPermissions", async (_isCurrentQuery) => {
  permissions.value=[]


  try {
    const _queriedValue1 = (await systemApi.listPermissions()) || [];
 if (!_isCurrentQuery()) return;
 permissions.value = _queriedValue1;
 if (!_isCurrentQuery()) return;

  } catch (queryCause) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadPermissions", queryCause);

    /* handled by interceptor */
  }

  })
}

const resetForm = () => {
  formData.name = ''
  formData.code = ''
  formData.description = ''
  formRef.value?.clearValidate()
}

const handleCreate = () => {
  editingId.value = null
  resetForm()
  showFormDialog.value = true
}

const handleEdit = (role: any) => {
  editingId.value = role.id
  formData.name = role.name
  formData.code = role.code
  formData.description = role.description || ''
  formRef.value?.clearValidate()
  showFormDialog.value = true
}

const handleSave = async () => {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid || saving.value) return
  saving.value = true
  try {
    if (editingId.value) {
      await systemApi.updateRole(editingId.value, {
        name: formData.name,
        description: formData.description,
      })
      ElMessage.success('角色更新成功')
    } else {
      await systemApi.createRole({
        name: formData.name,
        code: formData.code,
        description: formData.description,
      })
      ElMessage.success('角色创建成功')
    }
    showFormDialog.value = false
    editingId.value = null
    loadRoles()
  } catch {
    /* handled by interceptor */
  } finally {
    saving.value = false
  }
}

const handleDelete = async (role: any) => {
  try {
    await ElMessageBox.confirm(`确定删除角色 "${role.name}" 吗?`, '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await systemApi.deleteRole(role.id)
    ElMessage.success('角色删除成功')
    loadRoles()
  } catch {
    /* handled by interceptor */
  }
}

const handleAssignPermissions = async (role: any) => {
  if(assigningPermissions.value || pageQueryState.panel('loadPermissions').error || pageQueryState.panel('loadPermissions').loading)return
  assigningPermissions.value=true
  permTargetId.value = role.id
  let assigned: number[] = []
  try {
    assigned = (await systemApi.getRolePermissions(role.id)) || []
  } catch {
    return
  } finally { assigningPermissions.value=false }
  permissionRole.value = role
  grantedIds.value = new Set(assigned)
  showPermDialog.value = true
  await nextTick()
  if (permissionReadOnly.value) return
  // Only set leaf keys; parent groups auto-resolve their checked state.
  permTree.value?.setCheckedKeys(assigned, false)
}

const handleConfirmPermissions = async () => {
  if (permissionReadOnly.value) return
  if (permTargetId.value == null || savingPerm.value || pageQueryState.panel('loadPermissions').error) return
  // leafOnly=true returns only fully-checked leaf nodes (permission ids).
  const checked = permTree.value
    .getCheckedKeys(true)
    .filter((k: any) => typeof k === 'number')
  savingPerm.value = true
  try {
    await systemApi.setRolePermissions(permTargetId.value, checked)
    ElMessage.success('权限分配成功')
    showPermDialog.value = false
  } catch {
    /* handled by interceptor */
  } finally {
    savingPerm.value = false
  }
}

const rowActions = (row: any) => [
  { label: '编辑', icon: Edit, type: 'primary', pinned: true, show: isAdmin.value && !row.is_builtin, onClick: () => handleEdit(row) },
  { label: isAdmin.value && !row.is_builtin ? '分配权限' : '查看权限', icon: Key, type: 'info', disabled: assigningPermissions.value || pageQueryState.panel('loadPermissions').loading || !!pageQueryState.panel('loadPermissions').error, onClick: () => handleAssignPermissions(row) },
  { label: '删除', icon: Delete, type: 'danger', show: isAdmin.value && !row.is_builtin, divided: true, onClick: () => handleDelete(row) },
]

onMounted(() => {
  loadRoles()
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
