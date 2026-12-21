<template>
  <div class="page-container env-page">
    <PageHeader title="环境管理" icon="Management" accent="#4f8cff">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="loadEnvironments">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新增环境</el-button>
      </template>
    </PageHeader>

    <div class="search-panel">
      <div class="search-row">
        <el-select
          v-model="selectedAppId"
          placeholder="应用"
          clearable
          filterable
          class="search-select-lg"
          @change="onAppChange"
        >
          <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
        </el-select>
        <el-input
          v-model="query.keyword"
          placeholder="环境名称 / 描述"
          :prefix-icon="Search"
          clearable
          class="search-keyword"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select v-model="query.env_type" placeholder="环境类型" clearable class="search-select" @change="applyFilters">
          <el-option v-for="item in envTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select v-model="query.status" placeholder="状态" clearable class="search-select-xs" @change="applyFilters">
          <el-option label="启用" value="active" />
          <el-option label="停用" value="inactive" />
          <el-option label="归档" value="archived" />
        </el-select>
        <div class="grow"></div>
        <el-button :icon="RefreshLeft" @click="resetFilters">重置</el-button>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button>
      </div>
    </div>

    <el-card shadow="never">
      <el-table v-loading="loading" :data="environments" stripe :max-height="650">
        <el-table-column label="环境" min-width="220">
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
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status" :label="envStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column prop="resource_count" label="绑定资源" width="100" />
        <el-table-column prop="description" label="描述" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">{{ row.description || '—' }}</template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="envActions(row)" />
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无环境数据" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          :page-sizes="[20, 50, 100, 200]"
          :total="total"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="loadEnvironments"
          @size-change="onSizeChange"
        />
      </div>
    </el-card>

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
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, RefreshLeft, Search, Edit, Coin, Delete } from '@element-plus/icons-vue'

import * as appApi from '@/api/applications'
import PageHeader from '@/components/common/PageHeader.vue'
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

const loading = ref(false)
const saving = ref(false)
const applications = ref([])
const environments = ref([])
const total = ref(0)
const selectedAppId = ref(null)
const formVisible = ref(false)
const editingId = ref(null)
const formRef = ref()

const query = reactive({
  page: 1,
  page_size: 20,
  keyword: '',
  env_type: '',
  status: '',
})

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

const loadApplications = async () => {
  const data = await appApi.listAllApplications()
  applications.value = data.items || []
}

const buildParams = () => ({
  page: query.page,
  page_size: query.page_size,
  application_id: selectedAppId.value || undefined,
  keyword: query.keyword || undefined,
  env_type: query.env_type || undefined,
  status: query.status || undefined,
})

const loadEnvironments = async () => {
  loading.value = true
  try {
    const data = await appApi.listEnvironments(buildParams())
    environments.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }
}

const applyFilters = () => {
  query.page = 1
  loadEnvironments()
}

const resetFilters = () => {
  selectedAppId.value = null
  query.keyword = ''
  query.env_type = ''
  query.status = ''
  query.page = 1
  loadEnvironments()
}

const onAppChange = () => applyFilters()

const onSizeChange = () => {
  query.page = 1
  loadEnvironments()
}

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
  { label: '编辑', icon: Edit, type: 'primary', pinned: true, onClick: () => openEdit(row) },
  { label: '资源', icon: Coin, type: 'success', onClick: () => goTopology(row) },
  { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => removeEnvironment(row) },
]

onMounted(async () => {
  const appId = Number(route.query.app_id)
  selectedAppId.value = Number.isFinite(appId) && appId > 0 ? appId : null
  await loadApplications()
  await loadEnvironments()
})
</script>

<style scoped>
.env-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.search-panel {
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.search-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.search-select-lg {
  width: 280px;
}
.search-keyword {
  width: 260px;
}
.search-select {
  width: 140px;
}
.search-select-xs {
  width: 120px;
}
.grow {
  flex: 1;
}
.env-name {
  color: var(--txt-strong);
  font-weight: 600;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
@media (max-width: 980px) {
  .search-select-lg,
  .search-keyword,
  .search-select,
  .search-select-xs {
    width: 100%;
  }
}
</style>
