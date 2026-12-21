<template>
  <ListWorkbench title="发布工作台" description="统一查看待处理、执行中及历史发布，追踪审批、执行和变更证据。" icon="Upload" :total="total" :count="releases.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadReleases">
    <template #actions><el-button type="primary" :icon="Plus" v-if="canManage" @click="openDialog">创建发布</el-button></template>
    <template #filters>
      <el-tag v-if="query.observed_at" closable @close="syncView({observed_at:undefined})">截至 {{ formatTime(query.observed_at) }} 的 24 小时</el-tag>
      <el-tag v-if="query.rollback_triggered === 'true'" closable @close="syncView({rollback_triggered:undefined})">已触发回滚</el-tag>
      <el-select v-model="query.application_id" placeholder="应用" aria-label="应用" clearable filterable @change="applyFilters">
        <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
      </el-select>
      <el-select v-model="query.status" placeholder="发布状态" aria-label="发布状态" clearable @change="selectStatus">
        <el-option label="待发布" value="pending" />
        <el-option label="执行中" value="executing" />
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failed" />
        <el-option label="已取消" value="cancelled" />
      </el-select>
      <el-select v-model="query.approval_status" placeholder="审批状态" aria-label="审批状态" clearable @change="applyFilters">
        <el-option label="待审批" value="pending" />
        <el-option label="已批准" value="approved" />
        <el-option label="已拒绝" value="rejected" />
      </el-select>
      <el-input v-model="query.keyword" placeholder="版本 / 分支 / 构建号" aria-label="版本 / 分支 / 构建号" clearable class="list-filter-search" @keyup.enter="applyFilters" @clear="applyFilters" />
      <div class="list-filter-actions"><el-button @click="resetFilters">重置</el-button>
      <el-button type="primary" @click="applyFilters">查询</el-button></div>
    </template>
    <template #summary>
      <QueryFeedback v-if="options.error" :state="options" />
      <el-radio-group v-model="query.view" aria-label="发布视图" class="release-views" @change="selectView">
        <el-radio-button value="all">全部发布</el-radio-button><el-radio-button value="pending">待处理</el-radio-button>
        <el-radio-button value="running">执行中</el-radio-button><el-radio-button value="finished">已结束 / 历史</el-radio-button>
      </el-radio-group>
    </template>

      <el-table class="list-data-table" :data="releases" stripe v-loading="loading">
        <el-table-column label="发布版本" min-width="190">
          <template #default="{ row }">
            <div class="strong">{{ row.version || row.build_number || `#${row.id}` }}</div>
            <div class="muted">{{ row.branch || '-' }} / {{ row.build_number || '-' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="应用环境" width="200">
          <template #default="{ row }">
            <div>{{ row.application_name || row.application_id }}</div>
            <div class="muted">{{ row.environment_name || row.environment_id }}</div>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.name" label="流水线">
          <template #default="{ row }">{{ row.pipeline_name || '-' }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="审批">
          <template #default="{ row }">
            <StatusTag :status="row.approval_status" />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.key" prop="creator_name" label="发布人" />
        <el-table-column v-bind="listColumns.date" label="创建时间"><template #default="{ row }">{{ formatTime(row.created_at) }}</template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="releaseActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="error" :loading="loading" :filtered="hasFilters" title="暂无发布记录" @retry="loadReleases" @reset="resetFilters" /></template></el-table>
    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" /></template>
    <template #overlays>

    <el-dialog v-model="dialogVisible" title="创建发布" width="680px" destroy-on-close>
      <QueryFeedback v-if="options.error" :state="options" /><QueryFeedback v-if="formOptions.error || formOptions.loading" :state="formOptions" />
      <el-form :model="form" label-width="100px">
        <el-form-item label="应用" required>
          <el-select v-model="form.application_id" filterable class="w-full" @change="onFormAppChange">
            <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="环境" required>
          <el-select v-model="form.environment_id" filterable class="w-full" :disabled="!form.application_id || formOptions.loading || !!formOptions.error">
            <el-option v-for="env in formEnvironments" :key="env.id" :label="`${env.name} (${envTypeLabel(env.env_type)})`" :value="env.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="流水线">
          <el-select v-model="form.pipeline_id" clearable filterable class="w-full" :disabled="!form.application_id || formOptions.loading || !!formOptions.error">
            <el-option v-for="pipeline in formPipelines" :key="pipeline.id" :label="pipeline.name" :value="pipeline.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="版本">
          <el-input v-model="form.version" maxlength="64" />
        </el-form-item>
        <el-form-item label="分支">
          <el-input v-model="form.branch" maxlength="128" />
        </el-form-item>
        <el-form-item label="构建号">
          <el-input v-model="form.build_number" maxlength="128" />
        </el-form-item>
        <el-form-item label="发布说明">
          <el-input v-model="form.release_notes" type="textarea" :rows="4" maxlength="2000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="formOptions.loading || !!formOptions.error" @click="createRelease">创建</el-button>
      </template>
    </el-dialog>

    <ReleaseDetailDrawer v-model="detailVisible" :release-id="detailId" title="发布详情" />
    </template>
  </ListWorkbench>
</template>

<script setup>
import { listColumns } from '@/components/common/listColumns'
import { usePermission } from '@/composables/usePermission'
const {can}=usePermission()
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, CircleCheck, CircleClose, VideoPlay, View } from '@element-plus/icons-vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as appApi from '@/api/applications'
import * as cicdApi from '@/api/cicd'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import { useListQuery } from '@/composables/useListQuery'
import { useAsyncResource } from '@/composables/useAsyncResource'
import ReleaseDetailDrawer from '@/components/cicd/ReleaseDetailDrawer.vue'
import { useDeliveryActions } from '@/composables/useDeliveryActions'
import { formatTime } from '@/utils/format'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const route = useRoute(), router = useRouter()
const defaults={application_id:null,status:'',approval_status:'',keyword:'',view:'all',observed_at:'',rollback_triggered:''}
const { query, rows: releases, total, loading, error, observedAt, loadData: loadReleases, applyFilters, resetFilters:resetLocal, changePage, changePageSize } = useListQuery(cicdApi.listReleases, defaults, { routeKeys:Object.keys(defaults) })
const hasFilters = computed(() => !!(query.keyword || query.application_id || query.ci_platform_id || query.status || query.approval_status || query.view !== 'all' || query.observed_at || query.rollback_triggered))
function syncView(changes={}) {
  const values = Object.fromEntries(Object.keys(defaults).map(key=>[key,query[key] || undefined]))
  return router.replace({ path: route.path, query: { ...route.query, ...values, ...changes } })
}
function resetFilters(){return Object.keys(defaults).some(k=>route.query[k]!=null) ? syncView(Object.fromEntries(Object.keys(defaults).map(k=>[k,undefined]))) : resetLocal()}
function selectView() { query.status = ''; return syncView() }
function selectStatus() { query.view = 'all'; return syncView() }
const options = useAsyncResource(()=>can('app:read')?appApi.listAllApplications():Promise.resolve({items:[]}), { items: [] })
const applications = computed(() => options.data.items || [])

const saving = ref(false)
const formOptions = useAsyncResource(async () => {
  if (!form.application_id) return { environments: [], pipelines: [] }
  const appId = form.application_id
  const [envs, pipes] = await Promise.all([
    appApi.listApplicationEnvironments(appId, { page: 1, page_size: 200 }),
    cicdApi.listPipelines({ application_id: appId, page: 1, page_size: 200 }),
  ])
  return { environments: envs.items || [], pipelines: pipes.items || [] }
}, { environments: [], pipelines: [] })
const formEnvironments = computed(() => formOptions.data.environments)
const formPipelines = computed(() => formOptions.data.pipelines)
const dialogVisible = ref(false)
const detailVisible = ref(false)
const detailId = ref(null)

const form = reactive({
  application_id: null,
  environment_id: null,
  pipeline_id: null,
  version: '',
  branch: '',
  build_number: '',
  release_notes: '',
})

const cleanPayload = (payload) => Object.fromEntries(Object.entries(payload).filter(([, value]) => value !== '' && value !== null && value !== undefined))

const envTypeLabel = (value) => ({
  dev: '开发',
  test: '测试',
  uat: 'UAT',
  pre: '预发布',
  prod: '生产',
  dr: '灾备',
  custom: '自定义',
}[value] || value || '-')

const resetForm = () => {
  form.application_id = null
  form.environment_id = null
  form.pipeline_id = null
  form.version = ''
  form.branch = ''
  form.build_number = ''
  form.release_notes = ''
  formOptions.clear()
}

const openDialog = () => {
  resetForm()
  dialogVisible.value = true
}

const onFormAppChange = () => {
  form.environment_id = null
  form.pipeline_id = null
  return formOptions.load()
}

const createRelease = async () => {
  if (saving.value || formOptions.loading || formOptions.error) return
  if (!form.application_id || !form.environment_id) {
    ElMessage.warning('请选择应用和环境')
    return
  }
  saving.value = true
  try {
    await cicdApi.createRelease(cleanPayload({ ...form }))
    ElMessage.success('发布已创建')
    dialogVisible.value = false
    await loadReleases()
  } catch { /* Request failure is reported by the API interceptor. */ } finally {
    saving.value = false
  }
}

const { busy, canManage, approve, reject, execute } = useDeliveryActions(loadReleases)

const openDetail = (release) => { detailId.value = release.id; detailVisible.value = true }

const releaseActions = (row) => [
  { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
  { label: '批准', icon: CircleCheck, type: 'success', disabled: busy.value != null, loading: busy.value === row.id, show: canManage.value && row.approval_status === 'pending', onClick: () => approve(row) },
  { label: '拒绝', icon: CircleClose, type: 'danger', disabled: busy.value != null, loading: busy.value === row.id, show: canManage.value && row.approval_status === 'pending', onClick: () => reject(row) },
  { label: '执行', icon: VideoPlay, type: 'primary', disabled: busy.value != null, loading: busy.value === row.id, show: canManage.value && row.approval_status === 'approved' && row.status === 'pending', onClick: () => execute(row) },
]

onMounted(() => { void options.load(); void loadReleases() })
</script>

<style scoped>
.release-views{display:flex;flex-wrap:wrap;gap:6px}.release-views :deep(.el-radio-button__inner){border-radius:4px;border:1px solid var(--border-color)}
.strong{color:var(--text-primary);font-weight:600}.muted{color:var(--text-tertiary);font-size:12px;line-height:1.6}.w-full{width:100%}.log-box{max-height:60dvh;overflow:auto;padding:16px;background:var(--bg-input);border:1px solid var(--border-color);border-radius:var(--radius-sm);color:var(--text-secondary);font:12px/1.8 var(--font-mono);white-space:pre-wrap;overflow-wrap:anywhere}
</style>
