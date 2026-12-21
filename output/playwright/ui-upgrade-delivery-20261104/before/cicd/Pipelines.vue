<template>
  <div class="page-container cicd-page ui-workbench">
    <PageHeader title="流水线管理" icon="Connection" accent="var(--color-primary)">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="loadPipelines">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openDialog()">新增流水线</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="search-panel">
      <el-input v-model="query.keyword" placeholder="流水线 / 项目 / Key" clearable class="search-keyword" @keyup.enter="applyFilters" />
      <el-select v-model="query.application_id" placeholder="应用" clearable filterable class="search-select" @change="applyFilters">
        <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
      </el-select>
      <el-select v-model="query.ci_platform_id" placeholder="CI平台" clearable filterable class="search-select" @change="applyFilters">
        <el-option v-for="platform in platforms" :key="platform.id" :label="platform.name" :value="platform.id" />
      </el-select>
      <el-select v-model="query.status" placeholder="状态" clearable class="search-select-xs" @change="applyFilters">
        <el-option label="启用" value="active" />
        <el-option label="禁用" value="disabled" />
      </el-select>
      <el-button @click="applyFilters">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
    </div>

    <div class="table-panel">
      <el-table :data="pipelines" stripe v-loading="(loading) || pageQueryState.loading">
        <el-table-column label="流水线" min-width="220">
          <template #default="{ row }">
            <div class="strong">{{ row.name }}</div>
            <div class="muted">{{ row.project_key || '-' }} / {{ row.pipeline_key }}</div>
          </template>
        </el-table-column>
        <el-table-column label="应用环境" width="200">
          <template #default="{ row }">
            <div>{{ row.application_name || '-' }}</div>
            <div class="muted">{{ row.environment_name || '-' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="平台" width="150">
          <template #default="{ row }">
            <div>{{ row.platform_name || '-' }}</div>
            <div class="muted">{{ platformLabel(row.platform_type) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="最近构建" width="150">
          <template #default="{ row }">
            <StatusTag v-if="row.last_build_status" :status="row.last_build_status" />
            <span v-else>-</span>
            <div class="muted">{{ row.last_build_number || '' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-switch
              :model-value="row.status"
              active-value="active"
              inactive-value="disabled"
              @change="(value) => updateStatus(row, value)"
            />
          </template>
        </el-table-column>
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="pipelineActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <div class="pager">
        <ListPagination :page="query.page" :page-size="query.page_size" :total="pageQueryState.error ? null : (total)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { query.page = value; loadPipelines() }" @size-change="value => { query.page_size = value; query.page = 1; loadPipelines() }" />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑流水线' : '新增流水线'" width="720px" destroy-on-close>
      <el-form :model="form" label-width="110px">
        <el-form-item label="CI平台" required>
          <el-select v-model="form.ci_platform_id" filterable class="w-full">
            <el-option v-for="platform in platforms" :key="platform.id" :label="platform.name" :value="platform.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="流水线名称" required>
          <el-input v-model="form.name" maxlength="128" />
        </el-form-item>
        <el-form-item label="项目Key">
          <el-input v-model="form.project_key" maxlength="255" placeholder="GitLab项目ID / owner/repo / Jenkins Job" />
        </el-form-item>
        <el-form-item label="流水线Key" required>
          <el-input v-model="form.pipeline_key" maxlength="255" placeholder="Job / workflow / app name" />
        </el-form-item>
        <el-form-item label="默认分支">
          <el-input v-model="form.default_branch" maxlength="128" />
        </el-form-item>
        <el-form-item label="所属应用">
          <el-select v-model="form.application_id" clearable filterable class="w-full" @change="onFormAppChange">
            <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="环境">
          <el-select v-model="form.environment_id" clearable filterable class="w-full" :disabled="!form.application_id">
            <el-option v-for="env in formEnvironments" :key="env.id" :label="`${env.name} (${envTypeLabel(env.env_type)})`" :value="env.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="savePipeline">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="triggerVisible" title="触发流水线" width="560px" destroy-on-close>
      <el-form label-width="100px">
        <el-form-item label="流水线">
          <span>{{ selectedPipeline?.name }}</span>
        </el-form-item>
        <el-form-item label="分支">
          <el-input v-model="triggerForm.branch" :placeholder="selectedPipeline?.default_branch || 'main'" />
        </el-form-item>
        <el-form-item label="参数JSON">
          <el-input v-model="triggerForm.parameters" type="textarea" :rows="4" placeholder="{&quot;KEY&quot;:&quot;VALUE&quot;}" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="triggerVisible = false">取消</el-button>
        <el-button type="primary" :loading="triggering" @click="confirmTrigger">触发</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="buildDrawerVisible" :title="selectedPipeline ? `${selectedPipeline.name} 构建记录` : '构建记录'" size="720px">
      <el-table :data="builds" stripe v-loading="(buildLoading) || pageQueryState.loading">
        <el-table-column prop="build_number" label="构建号" width="120" />
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column prop="branch" label="分支" width="130" />
        <el-table-column prop="triggered_by" label="触发人" width="120" />
        <el-table-column prop="duration_seconds" label="耗时" width="90">
          <template #default="{ row }">{{ row.duration_seconds ? `${row.duration_seconds}s` : '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="buildActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <div class="pager">
        <ListPagination :page="buildQuery.page" :page-size="buildQuery.page_size" :total="pageQueryState.error ? null : (buildTotal)" :page-sizes="[10, 20, 50]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { buildQuery.page = value; loadBuilds() }" @size-change="value => { buildQuery.page_size = value; buildQuery.page = 1; loadBuilds() }" />
      </div>
    </el-drawer>

    <el-dialog v-model="logVisible" title="构建日志" width="860px">
      <pre class="log-box">{{ buildLog }}</pre>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, VideoPlay, Document, RefreshRight, Edit, Delete, Connection, View } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as appApi from '@/api/applications'
import * as cicdApi from '@/api/cicd'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const saving = ref(false)
const triggering = ref(false)
const buildLoading = ref(false)
const pipelines = ref([])
const platforms = ref([])
const applications = ref([])
const formEnvironments = ref([])
const total = ref(0)
const dialogVisible = ref(false)
const triggerVisible = ref(false)
const buildDrawerVisible = ref(false)
const logVisible = ref(false)
const editingId = ref(null)
const selectedPipeline = ref(null)
const builds = ref([])
const buildTotal = ref(0)
const buildLog = ref('')

const query = reactive({
  page: 1,
  page_size: 20,
  keyword: '',
  application_id: null,
  ci_platform_id: null,
  status: '',
})

const buildQuery = reactive({
  page: 1,
  page_size: 20,
})

const form = reactive({
  ci_platform_id: null,
  application_id: null,
  environment_id: null,
  name: '',
  project_key: '',
  pipeline_key: '',
  default_branch: 'main',
})

const triggerForm = reactive({
  branch: '',
  parameters: '',
})

const cleanPayload = (payload) => Object.fromEntries(Object.entries(payload).filter(([, value]) => value !== '' && value !== null && value !== undefined))

const platformLabel = (value) => ({
  jenkins: 'Jenkins',
  gitlab: 'GitLab',
  gitlab_ci: 'GitLab CI',
  github: 'GitHub',
  github_actions: 'GitHub Actions',
  argocd: 'ArgoCD',
}[value] || value || '-')

const envTypeLabel = (value) => ({
  dev: '开发',
  test: '测试',
  uat: 'UAT',
  pre: '预发布',
  prod: '生产',
  dr: '灾备',
  custom: '自定义',
}[value] || value || '-')

const isRunning = (status) => ['running', 'building', 'queued'].includes(status)

const loadPlatforms = async () => {
  return pageQueryState.run("loadPlatforms", async (_isCurrentQuery) => {

  const _queriedValue0 = await cicdApi.listPlatforms();
 if (!_isCurrentQuery()) return;
 platforms.value = _queriedValue0;
 if (!_isCurrentQuery()) return;


  })
}

const loadApplications = async () => {
  return pageQueryState.run("loadApplications", async (_isCurrentQuery) => {

  const data = await appApi.listAllApplications()
 if (!_isCurrentQuery()) return;

  applications.value = data.items || []

  })
}

const loadFormEnvironments = async () => {
  return pageQueryState.run("loadFormEnvironments", async (_isCurrentQuery) => {

  if (!form.application_id) {
    formEnvironments.value = []
    form.environment_id = null
    return
  }
  const data = await appApi.listApplicationEnvironments(form.application_id, { page: 1, page_size: 200 })
 if (!_isCurrentQuery()) return;

  formEnvironments.value = data.items || []

  })
}

const loadPipelines = async () => {
  return pageQueryState.run("loadPipelines", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const data = await cicdApi.listPipelines(cleanPayload({ ...query }))
 if (!_isCurrentQuery()) return;

    pipelines.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }

  })
}

const applyFilters = () => {
  query.page = 1
  loadPipelines()
}

const resetFilters = () => {
  query.keyword = ''
  query.application_id = null
  query.ci_platform_id = null
  query.status = ''
  query.page = 1
  loadPipelines()
}

const resetForm = () => {
  form.ci_platform_id = null
  form.application_id = null
  form.environment_id = null
  form.name = ''
  form.project_key = ''
  form.pipeline_key = ''
  form.default_branch = 'main'
  formEnvironments.value = []
}

const openDialog = async (pipeline = null) => {
  editingId.value = pipeline?.id || null
  if (pipeline) {
    form.ci_platform_id = pipeline.ci_platform_id
    form.application_id = pipeline.application_id
    form.environment_id = pipeline.environment_id
    form.name = pipeline.name
    form.project_key = pipeline.project_key || ''
    form.pipeline_key = pipeline.pipeline_key || ''
    form.default_branch = pipeline.default_branch || 'main'
    await loadFormEnvironments()
  } else {
    resetForm()
  }
  dialogVisible.value = true
}

const onFormAppChange = () => {
  form.environment_id = null
  loadFormEnvironments()
}

const savePipeline = async () => {
  if (!form.ci_platform_id || !form.name || !form.pipeline_key) {
    ElMessage.warning('请填写CI平台、流水线名称和流水线Key')
    return
  }
  saving.value = true
  try {
    const payload = cleanPayload({ ...form })
    if (editingId.value) {
      await cicdApi.updatePipeline(editingId.value, payload)
      ElMessage.success('流水线已更新')
    } else {
      await cicdApi.createPipeline(payload)
      ElMessage.success('流水线已创建')
    }
    dialogVisible.value = false
    await loadPipelines()
  } finally {
    saving.value = false
  }
}

const updateStatus = async (pipeline, status) => {
  await cicdApi.updatePipeline(pipeline.id, { status })
  ElMessage.success('状态已更新')
  await loadPipelines()
}

const removePipeline = async (pipeline) => {
  await ElMessageBox.confirm(`确定删除流水线 "${pipeline.name}" 吗？`, '删除流水线', {
    type: 'warning',
    confirmButtonText: '删除',
    cancelButtonText: '取消',
  })
  await cicdApi.deletePipeline(pipeline.id)
  ElMessage.success('流水线已删除')
  await loadPipelines()
}

const openTrigger = (pipeline) => {
  selectedPipeline.value = pipeline
  triggerForm.branch = pipeline.default_branch || 'main'
  triggerForm.parameters = ''
  triggerVisible.value = true
}

const confirmTrigger = async () => {
  triggering.value = true
  try {
    let parameters = {}
    if (triggerForm.parameters.trim()) {
      parameters = JSON.parse(triggerForm.parameters)
    }
    await cicdApi.triggerPipeline(selectedPipeline.value.id, {
      branch: triggerForm.branch || selectedPipeline.value.default_branch,
      parameters,
    })
    ElMessage.success('流水线已触发')
    triggerVisible.value = false
    await loadPipelines()
  } finally {
    triggering.value = false
  }
}

const openBuilds = async (pipeline) => {
  selectedPipeline.value = pipeline
  buildQuery.page = 1
  buildDrawerVisible.value = true
  await loadBuilds()
}

const loadBuilds = async () => {
  return pageQueryState.run("loadBuilds", async (_isCurrentQuery) => {

  if (!selectedPipeline.value) return
  buildLoading.value = true
  try {
    const data = await cicdApi.listPipelineBuilds(selectedPipeline.value.id, { ...buildQuery })
 if (!_isCurrentQuery()) return;

    builds.value = data.items || []
    buildTotal.value = data.total || 0
  } finally {
    buildLoading.value = false
  }

  })
}

const syncBuild = async (build) => {
  await cicdApi.syncBuild(selectedPipeline.value.id, build.id)
  ElMessage.success('构建状态已同步')
  await loadBuilds()
  await loadPipelines()
}

const syncLatest = async (pipeline) => {
  await cicdApi.syncLatestBuild(pipeline.id)
  ElMessage.success('最近构建已同步')
  await loadPipelines()
}

const cancelBuild = async (build) => {
  await ElMessageBox.confirm(`确定取消构建 #${build.build_number} 吗？`, '取消构建', {
    type: 'warning',
    confirmButtonText: '取消构建',
    cancelButtonText: '关闭',
  })
  await cicdApi.cancelBuild(selectedPipeline.value.id, build.id)
  ElMessage.success('构建已取消')
  await loadBuilds()
  await loadPipelines()
}

const openLogs = async (build) => {
  const data = await cicdApi.getBuildLogs(selectedPipeline.value.id, build.id)
  buildLog.value = data.log || ''
  logVisible.value = true
}

const pipelineActions = (row) => [
  { label: '触发', icon: VideoPlay, type: 'primary', pinned: true, disabled: row.status === 'disabled', onClick: () => openTrigger(row) },
  { label: '构建', icon: Connection, onClick: () => openBuilds(row) },
  { label: '同步', icon: RefreshRight, disabled: !row.last_build_number, onClick: () => syncLatest(row) },
  { label: '编辑', icon: Edit, type: 'warning', onClick: () => openDialog(row) },
  { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => removePipeline(row) },
]

const buildActions = (row) => [
  { label: '日志', icon: View, type: 'primary', pinned: true, onClick: () => openLogs(row) },
  { label: '同步', icon: RefreshRight, onClick: () => syncBuild(row) },
  { label: '取消', icon: Delete, type: 'danger', disabled: !isRunning(row.status), divided: true, onClick: () => cancelBuild(row) },
]

onMounted(async () => {
  await Promise.all([loadApplications(), loadPlatforms()])
  await loadPipelines()
})
</script>

<style scoped>
.cicd-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.search-panel,
.table-panel {
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.search-panel {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.search-keyword {
  width: 260px;
}
.search-select {
  width: 210px;
}
.search-select-xs {
  width: 140px;
}
.strong {
  color: var(--txt-strong);
  font-weight: 600;
}
.muted {
  color: var(--text-secondary);
  font-size: 12px;
}
.w-full {
  width: 100%;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}
.log-box {
  max-height: 560px;
  overflow: auto;
  padding: 12px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-sm);
  background: #0f172a;
  color: #dbeafe;
  white-space: pre-wrap;
  word-break: break-word;
}
@media (max-width: 980px) {
  .search-keyword,
  .search-select,
  .search-select-xs {
    width: 100%;
  }
}
</style>
