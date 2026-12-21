<template>
  <ListWorkbench class="env-page" title="环境管理" description="在明确的应用上下文中管理开发、测试与生产环境。" icon="Management" :total="total" :count="environments.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="refreshView">
    <template #actions><el-button type="primary" :icon="Plus" :disabled="optionsLoading || !!optionsError" v-if="can('app:update')" @click="openCreate">新增环境</el-button></template>
    <template #filters>
      <el-alert v-if="optionsError" title="应用选项读取失败，环境列表仍可独立查看。" type="warning" show-icon :closable="false" class="options-error"><el-button link type="primary" @click="loadApplications">重试选项</el-button></el-alert>
        <el-select
          v-model="selectedAppId"
          placeholder="全部应用"
          aria-label="所属应用"
          :loading="optionsLoading"
          clearable
          filterable
         
          @change="onAppChange"
        >
          <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
        </el-select>
        <el-input
          v-model="query.keyword"
          placeholder="环境名称 / 描述"
          aria-label="搜索环境"
          :prefix-icon="Search"
          clearable
          class="list-filter-search"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select v-model="query.env_type" aria-label="环境类型" placeholder="环境类型" clearable @change="applyFilters">
          <el-option v-for="item in envTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select v-model="query.status" aria-label="环境状态" placeholder="状态" clearable @change="applyFilters">
          <el-option label="启用" value="active" />
          <el-option label="停用" value="inactive" />
          <el-option label="归档" value="archived" />
        </el-select>
        <div class="list-filter-actions"><el-button :icon="RefreshLeft" @click="resetFilters">重置</el-button>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button></div>
    </template>
      <el-table class="list-data-table" v-loading="loading" :data="environments" stripe :max-height="650">
        <el-table-column v-bind="listColumns.name" label="环境">
          <template #default="{ row }">
            <div class="env-name">{{ row.name }}</div>
            <div class="text-muted">{{ row.application_name || appName(row.application_id) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="120">
          <template #default="{ row }">
            <el-tag :type="envTypeTag(row.env_type)" effect="light">{{ envTypeLabel(row.env_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status" :label="envStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.quantity" prop="resource_count" label="绑定资源" />
        <el-table-column prop="description" label="描述" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">{{ row.description || '—' }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" label="更新时间">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="envActions(row)" />
          </template>
        </el-table-column>
        <template #empty>
          <ListEmptyState :loading="loading" :error="error" :filtered="hasFilters" title="暂无环境数据" description="创建环境后，可在这里维护环境状态与资源归属。" @retry="loadEnvironments" @reset="resetFilters" />
        </template>
      </el-table>

    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="onSizeChange" /></template>
    <template #overlays>
    <el-dialog v-model="formVisible" :title="editingId ? '编辑环境' : '新增环境'" width="620px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="96px">
        <el-form-item label="所属应用" prop="app_id">
          <el-select v-model="form.app_id" filterable :disabled="!!editingId" placeholder="选择应用">
            <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="环境名称" prop="name">
          <el-input v-model="form.name" maxlength="128" />
        </el-form-item>
        <el-row :gutter="16">
          <el-col :xs="24" :sm="12">
            <el-form-item label="环境类型" prop="env_type">
              <el-select v-model="form.env_type">
                <el-option v-for="item in envTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="状态" prop="status">
              <el-select v-model="form.status">
                <el-option label="启用" value="active" />
                <el-option label="停用" value="inactive" />
                <el-option label="归档" value="archived" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="排序">
          <el-input-number v-model="form.sort_order" :min="0" :max="9999" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="3" maxlength="2000" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveEnvironment">保存</el-button>
      </template>
    </el-dialog>
    </template>
  </ListWorkbench>
</template>

<script setup>
import { listColumns } from '@/components/common/listColumns'
import { usePermission } from '@/composables/usePermission'
const {can}=usePermission()
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, RefreshLeft, Search, Edit, Coin, Delete } from '@element-plus/icons-vue'

import * as appApi from '@/api/applications'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import { useListQuery } from '@/composables/useListQuery'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import { formatTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const envTypeOptions = [
  { label: '开发', value: 'dev' },
  { label: '测试', value: 'test' },
  { label: 'UAT', value: 'uat' },
  { label: '预发布', value: 'pre' },
  { label: '生产', value: 'prod' },
  { label: '灾备', value: 'dr' },
  { label: '自定义', value: 'custom' },
]

const saving = ref(false)
const selectedAppId = ref(null)
const formVisible = ref(false)
const editingId = ref(null)
const formRef = ref()

const {rows:applications,loading:optionsLoading,error:optionsError,loadData:loadApplications}=useListQuery(appApi.listAllApplications)
const {query,rows:environments,total,loading,error,observedAt,loadData:loadEnvironments,applyFilters,resetFilters:resetQuery,changePage,changePageSize:onSizeChange}=useListQuery(
  params=>appApi.listEnvironments({...params,application_id:selectedAppId.value || undefined}), {
  page: 1,
  page_size: 20,
  keyword: '',
  env_type: '',
  status: '',
})
const hasFilters=computed(()=>!!(selectedAppId.value || query.keyword || query.env_type || query.status))

const form = reactive({
  app_id: null,
  name: '',
  env_type: 'dev',
  status: 'active',
  sort_order: 0,
  description: '',
})

const rules = {
  app_id: [{ required: true, message: '请选择应用', trigger: 'change' }],
  name: [{ required: true, message: '环境名称不能为空', trigger: 'blur' }],
  env_type: [{ required: true, message: '请选择环境类型', trigger: 'change' }],
  status: [{ required: true, message: '请选择状态', trigger: 'change' }],
}

const envTypeLabel = (value) => envTypeOptions.find((item) => item.value === value)?.label || value || '-'
const envStatusLabel = (status) => ({ active: '启用', inactive: '停用', archived: '归档' }[status] || status || '未知')
const envTypeTag = (value) => ({
  dev: 'info',
  test: 'warning',
  uat: 'primary',
  pre: 'success',
  prod: 'danger',
  dr: 'danger',
  custom: 'info',
}[value] || 'info')

const appName = (id) => applications.value.find((item) => item.id === id)?.name || `应用 ${id}`

const resetFilters = () => {selectedAppId.value=null;return resetQuery()}
const refreshView = () => Promise.all([loadApplications(),loadEnvironments()])

const onAppChange = () => applyFilters()

const resetForm = () => {
  Object.assign(form, {
    app_id: selectedAppId.value || null,
    name: '',
    env_type: 'dev',
    status: 'active',
    sort_order: 0,
    description: '',
  })
}

const openCreate = () => {
  editingId.value = null
  resetForm()
  formVisible.value = true
}

const openEdit = (row) => {
  editingId.value = row.id
  Object.assign(form, {
    app_id: row.application_id,
    name: row.name,
    env_type: row.env_type || 'dev',
    status: row.status || 'active',
    sort_order: row.sort_order || 0,
    description: row.description || '',
  })
  formVisible.value = true
}

const saveEnvironment = async () => {
  await formRef.value?.validate()
  saving.value = true
  const payload = {
    name: form.name.trim(),
    env_type: form.env_type,
    status: form.status,
    sort_order: form.sort_order || 0,
    description: form.description.trim() || null,
  }
  try {
    if (editingId.value) {
      await appApi.updateEnvironment(form.app_id, editingId.value, payload)
      ElMessage.success('环境更新成功')
    } else {
      await appApi.createEnvironment(form.app_id, payload)
      ElMessage.success('环境创建成功')
    }
    formVisible.value = false
    loadEnvironments()
  } finally {
    saving.value = false
  }
}

const removeEnvironment = async (row) => {
  await ElMessageBox.confirm(`确定删除环境 "${row.name}" 吗？该环境的资源绑定会同步删除。`, '删除环境', {
    type: 'warning',
    confirmButtonText: '删除',
    cancelButtonText: '取消',
  })
  await appApi.deleteEnvironment(row.application_id, row.id)
  ElMessage.success('环境删除成功')
  loadEnvironments()
}

const goTopology = (row) => {
  router.push({ name: 'Topology', query: { app_id: row.application_id, env_id: row.id } })
}

const envActions = (row) => [
  { label: '编辑', show: can('app:update'), icon: Edit, type: 'primary', pinned: true, onClick: () => openEdit(row) },
  { label: '资源', icon: Coin, type: 'success', onClick: () => goTopology(row) },
  { label: '删除', show: can('app:update'), icon: Delete, type: 'danger', divided: true, onClick: () => removeEnvironment(row) },
]

watch(()=>route.query.app_id,()=>{const id=Number(route.query.app_id);selectedAppId.value=Number.isFinite(id)&&id>0?id:null;void applyFilters()})
onMounted(async () => {
  const appId = Number(route.query.app_id)
  selectedAppId.value = Number.isFinite(appId) && appId > 0 ? appId : null
  await refreshView()
})
</script>

<style scoped>
.options-error{flex-basis:100%}

.env-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.env-name {
  color: var(--txt-strong);
  font-weight: 600;
}
</style>
