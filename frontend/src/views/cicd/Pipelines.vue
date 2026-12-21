<template>
  <ListWorkbench title="流水线管理" description="管理应用与环境的构建入口，跟踪最近构建并查看执行日志。" icon="Connection" :total="total" :count="pipelines.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadPipelines">
    <template #actions><el-button type="primary" :icon="Plus" v-if="canManageDelivery" @click="openDialog()">新增流水线</el-button></template>
    <template #filters>
      <el-input v-model="query.keyword" placeholder="流水线 / 项目 / Key" aria-label="流水线 / 项目 / Key" clearable class="list-filter-search" @keyup.enter="applyFilters" @clear="applyFilters" />
      <el-select v-model="query.application_id" placeholder="应用" aria-label="应用" clearable filterable @change="applyFilters">
        <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
      </el-select>
      <el-select v-model="query.ci_platform_id" placeholder="CI平台" aria-label="CI平台" clearable filterable @change="applyFilters">
        <el-option v-for="platform in platforms" :key="platform.id" :label="platform.name" :value="platform.id" />
      </el-select>
      <el-select v-model="query.status" placeholder="状态" aria-label="状态" clearable @change="applyFilters">
        <el-option label="启用" value="active" />
        <el-option label="禁用" value="disabled" />
      </el-select>
      <div class="list-filter-actions"><el-button @click="resetFilters">重置</el-button>
      <el-button type="primary" @click="applyFilters">查询</el-button></div>
    </template>
    <template #summary><QueryFeedback v-if="options.error" :state="options" /></template>

      <el-table class="list-data-table" :data="pipelines" stripe v-loading="loading">
        <el-table-column v-bind="listColumns.name" label="流水线">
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
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <el-switch
              :model-value="row.status"
              active-value="active"
              inactive-value="disabled"
              :aria-label="`${row.name} 启用状态`" :loading="operationId === row.id" :disabled="operationId != null" @change="(value) => runOperation(row.id, () => updateStatus(row, value))"
            />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="pipelineActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="error" :loading="loading" :filtered="hasFilters" title="暂无流水线记录" @retry="loadPipelines" @reset="resetFilters" /></template></el-table>
    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" /></template>
    <template #overlays>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑流水线' : '新增流水线'" width="720px" destroy-on-close>
      <QueryFeedback v-if="options.error" :state="options" /><QueryFeedback v-if="formOptions.loading || formOptions.error" :state="formOptions" />
      <el-form class="grouped-form" :model="form" label-width="110px">
        <h3 class="form-section-title">平台与流水线</h3>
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
        <h3 class="form-section-title">分支与应用环境</h3>
        <el-form-item label="默认分支">
          <el-input v-model="form.default_branch" maxlength="128" />
        </el-form-item>
        <el-form-item label="所属应用">
          <el-select v-model="form.application_id" clearable filterable class="w-full" @change="onFormAppChange">
            <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="环境">
          <el-select v-model="form.environment_id" clearable filterable class="w-full" :disabled="!form.application_id || formOptions.loading || !!formOptions.error">
            <el-option v-for="env in formEnvironments" :key="env.id" :label="`${env.name} (${envTypeLabel(env.env_type)})`" :value="env.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="formOptions.loading || !!formOptions.error" @click="savePipeline">保存</el-button>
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
      <QueryFeedback v-if="buildState.error" :state="buildState" />
      <DataTableCard>
        <el-table class="list-data-table" :data="builds" stripe v-loading="buildLoading">
        <el-table-column v-bind="listColumns.quantity" prop="build_number" label="构建号" />
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column prop="branch" label="分支" width="130" />
        <el-table-column prop="triggered_by" label="触发人" width="120" />
        <el-table-column prop="duration_seconds" label="耗时" width="90">
          <template #default="{ row }">{{ row.duration_seconds != null ? `${row.duration_seconds} s` : '—' }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="buildActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="buildState.error" :loading="buildLoading" title="暂无构建记录" @retry="loadBuilds" /></template></el-table>
      <template #footer>
        <ListPagination :page="buildQuery.page" :page-size="buildQuery.page_size" :total="buildTotal" :page-sizes="[10, 20, 50]" :disabled="buildLoading || !!buildState.error" show-total @page-change="value => { buildQuery.page = value; loadBuilds() }" @size-change="value => { buildQuery.page_size = value; buildQuery.page = 1; loadBuilds() }" />
      </template>
      </DataTableCard>
    </el-drawer>

    <el-dialog v-model="logVisible" title="构建日志" width="min(860px, 96vw)" destroy-on-close>
      <el-skeleton v-if="logState.loading" :rows="6" animated /><QueryFeedback v-else-if="logState.error" :state="logState" /><BuildLogReader v-else :text="logState.data?.log || ''" />
    </el-dialog>
    </template>
  </ListWorkbench>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { usePermission } from '@/composables/usePermission'
import { useAuthStore } from '@/stores/auth'
const deliveryAuth=useAuthStore()
const canManageDelivery=computed(()=>['admin','operator'].includes(deliveryAuth.user?.role))
const {can}=usePermission()
import { computed, watch, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, VideoPlay, Document, RefreshRight, Edit, Delete, Connection, View } from '@element-plus/icons-vue'
import StatusTag from '@/components/common/StatusTag.vue'
import BuildLogReader from '@/components/cicd/BuildLogReader.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as appApi from '@/api/applications'
import * as cicdApi from '@/api/cicd'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import { useListQuery } from '@/composables/useListQuery'
import { useAsyncResource } from '@/composables/useAsyncResource'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const { query, rows: pipelines, total, loading, error, observedAt, loadData: loadPipelines, applyFilters, resetFilters, changePage, changePageSize } = useListQuery(cicdApi.listPipelines, { keyword: '', application_id: null, ci_platform_id: null, status: '' }, { routeKeys: ['status', 'application_id', 'ci_platform_id', 'keyword'] })
const hasFilters = computed(() => !!(query.keyword || query.application_id || query.ci_platform_id || query.status || query.approval_status))
const options = useAsyncResource(async () => {
  const [apps, platforms] = await Promise.all([can('app:read')?appApi.listAllApplications():Promise.resolve({items:[]}), canManageDelivery.value?cicdApi.listPlatforms():Promise.resolve([])])
  return { applications: apps.items || [], platforms }
}, { applications: [], platforms: [] })
const applications = computed(() => options.data.applications)
const platforms = computed(() => options.data.platforms)

const saving = ref(false)
const triggering = ref(false)
const dialogVisible = ref(false)
const triggerVisible = ref(false)
const buildDrawerVisible = ref(false)
const logVisible = ref(false)
const editingId = ref(null)
const selectedPipeline = ref(null)
const buildState = useAsyncResource((id, params) => cicdApi.listPipelineBuilds(id, params), { items: [], total: null })
const builds = computed(() => buildState.data.items)
const buildTotal = computed(() => buildState.data.total)
const buildLoading = computed(() => buildState.loading)
const logState = useAsyncResource((pipelineId, buildId) => cicdApi.getBuildLogs(pipelineId, buildId))
const operationId = ref(null)
async function runOperation(key, callback) {
  if (operationId.value != null) return
  operationId.value = key
  try { await callback() } catch { /* API interceptor reports errors. */ } finally { operationId.value = null }
}
watch(buildDrawerVisible, open => { if (!open) buildState.clear() })
watch(logVisible, open => { if (!open) logState.clear() })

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

const formOptions = useAsyncResource(async () => {
  if (!form.application_id) return []
  const data = await appApi.listApplicationEnvironments(form.application_id, { page: 1, page_size: 200 })
  return data.items || []
}, [])
const formEnvironments = computed(() => formOptions.data)
const loadFormEnvironments = () => formOptions.load()

const resetForm = () => {
  form.ci_platform_id = null
  form.application_id = null
  form.environment_id = null
  form.name = ''
  form.project_key = ''
  form.pipeline_key = ''
  form.default_branch = 'main'
  formOptions.clear()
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
    void loadFormEnvironments()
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
  if (saving.value || formOptions.loading || formOptions.error) return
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
  } catch { /* API interceptor reports errors. */ } finally {
    saving.value = false
  }
}

const updateStatus = async (pipeline, status) => {
  await cicdApi.updatePipeline(pipeline.id, { status })
  ElMessage.success('状态已更新')
  await loadPipelines()
}

const removePipeline = async (pipeline) => {
  const confirmed = await ElMessageBox.confirm(`确定删除流水线 "${pipeline.name}" 吗？`, '删除流水线', {
    type: 'warning',
    confirmButtonText: '删除',
    cancelButtonText: '取消',
  }).catch(() => null)
  if (!confirmed) return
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
  if (triggering.value) return
  let parameters = {}
  try { parameters = triggerForm.parameters.trim() ? JSON.parse(triggerForm.parameters) : {} }
  catch { ElMessage.warning('参数必须是有效的 JSON 对象'); return }
  if (!parameters || Array.isArray(parameters) || typeof parameters !== 'object') { ElMessage.warning('参数必须是 JSON 对象'); return }
  triggering.value = true
  try {
    await cicdApi.triggerPipeline(selectedPipeline.value.id, {
      branch: triggerForm.branch || selectedPipeline.value.default_branch,
      parameters,
    })
    ElMessage.success('流水线已触发')
    triggerVisible.value = false
    await loadPipelines()
  } catch { /* API interceptor reports errors. */ } finally {
    triggering.value = false
  }
}

const openBuilds = async (pipeline) => {
  selectedPipeline.value = pipeline
  buildQuery.page = 1
  buildDrawerVisible.value = true
  await loadBuilds()
}

const loadBuilds = () => selectedPipeline.value ? buildState.load(selectedPipeline.value.id, { ...buildQuery }) : Promise.resolve()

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
  const confirmed = await ElMessageBox.confirm(`确定取消构建 #${build.build_number} 吗？`, '取消构建', {
    type: 'warning',
    confirmButtonText: '取消构建',
    cancelButtonText: '关闭',
  }).catch(() => null)
  if (!confirmed) return
  await cicdApi.cancelBuild(selectedPipeline.value.id, build.id)
  ElMessage.success('构建已取消')
  await loadBuilds()
  await loadPipelines()
}

const openLogs = (build) => {
  logVisible.value = true
  void logState.load(selectedPipeline.value.id, build.id)
}

const pipelineActions = (row) => [
  { label: '触发', show: canManageDelivery.value, icon: VideoPlay, type: 'primary', pinned: true, disabled: row.status === 'disabled', onClick: () => openTrigger(row) },
  { label: '构建', icon: Connection, onClick: () => openBuilds(row) },
  { label: '同步', show: canManageDelivery.value, icon: RefreshRight, disabled: operationId.value != null || !row.last_build_number, onClick: () => runOperation(row.id, () => syncLatest(row)) },
  { label: '编辑', show: canManageDelivery.value, icon: Edit, type: 'warning', onClick: () => openDialog(row) },
  { label: '删除', show: canManageDelivery.value, icon: Delete, type: 'danger', divided: true, disabled: operationId.value != null, onClick: () => runOperation(row.id, () => removePipeline(row)) },
]

const buildActions = (row) => [
  { label: '日志', icon: View, type: 'primary', pinned: true, onClick: () => openLogs(row) },
  { label: '同步', show: canManageDelivery.value, icon: RefreshRight, disabled: operationId.value != null, onClick: () => runOperation(row.id, () => syncBuild(row)) },
  { label: '取消', show: canManageDelivery.value, icon: Delete, type: 'danger', disabled: operationId.value != null || !isRunning(row.status), divided: true, onClick: () => runOperation(row.id, () => cancelBuild(row)) },
]

onMounted(() => { void options.load(); void loadPipelines() })
</script>

<style scoped>
.strong{color:var(--text-primary);font-weight:600}.muted{color:var(--text-tertiary);font-size:12px;line-height:1.6}.w-full{width:100%}.log-box{max-height:60dvh;overflow:auto;padding:16px;background:var(--bg-input);border:1px solid var(--border-color);border-radius:var(--radius-sm);color:var(--text-secondary);font:12px/1.8 var(--font-mono);white-space:pre-wrap;overflow-wrap:anywhere}
</style>
