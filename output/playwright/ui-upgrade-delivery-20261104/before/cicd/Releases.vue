<template>
  <div class="page-container cicd-page ui-workbench">
    <PageHeader title="发布管理" icon="Upload" accent="var(--color-primary)">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="loadReleases">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openDialog">创建发布</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="search-panel">
      <el-select v-model="query.application_id" placeholder="应用" clearable filterable class="search-select" @change="applyFilters">
        <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
      </el-select>
      <el-select v-model="query.status" placeholder="发布状态" clearable class="search-select-xs" @change="applyFilters">
        <el-option label="待发布" value="pending" />
        <el-option label="执行中" value="executing" />
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failed" />
        <el-option label="已取消" value="cancelled" />
      </el-select>
      <el-select v-model="query.approval_status" placeholder="审批状态" clearable class="search-select-xs" @change="applyFilters">
        <el-option label="待审批" value="pending" />
        <el-option label="已批准" value="approved" />
        <el-option label="已拒绝" value="rejected" />
      </el-select>
      <el-input v-model="query.keyword" placeholder="版本 / 分支 / 构建号" clearable class="search-keyword" @keyup.enter="applyFilters" />
      <el-button @click="applyFilters">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
    </div>

    <div class="table-panel">
      <el-table :data="releases" stripe v-loading="(loading) || pageQueryState.loading">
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
        <el-table-column label="流水线" width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.pipeline_name || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column label="审批" width="110">
          <template #default="{ row }">
            <StatusTag :status="row.approval_status" />
          </template>
        </el-table-column>
        <el-table-column prop="creator_name" label="发布人" width="120" />
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="releaseActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <div class="pager">
        <ListPagination :page="query.page" :page-size="query.page_size" :total="pageQueryState.error ? null : (total)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { query.page = value; loadReleases() }" @size-change="value => { query.page_size = value; query.page = 1; loadReleases() }" />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" title="创建发布" width="680px" destroy-on-close>
      <el-form :model="form" label-width="100px">
        <el-form-item label="应用" required>
          <el-select v-model="form.application_id" filterable class="w-full" @change="onFormAppChange">
            <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="环境" required>
          <el-select v-model="form.environment_id" filterable class="w-full" :disabled="!form.application_id">
            <el-option v-for="env in formEnvironments" :key="env.id" :label="`${env.name} (${envTypeLabel(env.env_type)})`" :value="env.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="流水线">
          <el-select v-model="form.pipeline_id" clearable filterable class="w-full" :disabled="!form.application_id">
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
        <el-button type="primary" :loading="saving" @click="createRelease">创建</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" title="发布详情" size="720px">
      <template v-if="releaseDetail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="应用">{{ releaseDetail.application_name || releaseDetail.application_id }}</el-descriptions-item>
          <el-descriptions-item label="环境">{{ releaseDetail.environment_name || releaseDetail.environment_id }}</el-descriptions-item>
          <el-descriptions-item label="版本">{{ releaseDetail.version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="构建号">{{ releaseDetail.build_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="状态"><StatusTag :status="releaseDetail.status" /></el-descriptions-item>
          <el-descriptions-item label="审批"><StatusTag :status="releaseDetail.approval_status" /></el-descriptions-item>
          <el-descriptions-item label="流水线">{{ releaseDetail.pipeline_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="耗时">{{ releaseDetail.duration_seconds ? `${releaseDetail.duration_seconds}s` : '-' }}</el-descriptions-item>
        </el-descriptions>
        <div class="history-title">操作历史</div>
        <el-timeline>
          <el-timeline-item v-for="item in releaseDetail.history" :key="item.id" :timestamp="item.created_at">
            <div class="strong">{{ item.action }} / {{ item.status || '-' }}</div>
            <div class="muted">{{ item.message || '-' }}</div>
          </el-timeline-item>
        </el-timeline>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, CircleCheck, CircleClose, VideoPlay, View } from '@element-plus/icons-vue'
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
const releases = ref([])
const total = ref(0)
const applications = ref([])
const formEnvironments = ref([])
const formPipelines = ref([])
const dialogVisible = ref(false)
const detailVisible = ref(false)
const releaseDetail = ref(null)

const query = reactive({
  page: 1,
  page_size: 20,
  application_id: null,
  status: '',
  approval_status: '',
  keyword: '',
})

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

const loadApplications = async () => {
  return pageQueryState.run("loadApplications", async (_isCurrentQuery) => {

  const data = await appApi.listAllApplications()
 if (!_isCurrentQuery()) return;

  applications.value = data.items || []

  })
}

const loadReleases = async () => {
  return pageQueryState.run("loadReleases", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const data = await cicdApi.listReleases(cleanPayload({ ...query }))
 if (!_isCurrentQuery()) return;

    releases.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }

  })
}

const applyFilters = () => {
  query.page = 1
  loadReleases()
}

const resetFilters = () => {
  query.application_id = null
  query.status = ''
  query.approval_status = ''
  query.keyword = ''
  query.page = 1
  loadReleases()
}

const resetForm = () => {
  form.application_id = null
  form.environment_id = null
  form.pipeline_id = null
  form.version = ''
  form.branch = ''
  form.build_number = ''
  form.release_notes = ''
  formEnvironments.value = []
  formPipelines.value = []
}

const openDialog = () => {
  resetForm()
  dialogVisible.value = true
}

const onFormAppChange = async () => {
  form.environment_id = null
  form.pipeline_id = null
  formEnvironments.value = []
  formPipelines.value = []
  if (!form.application_id) return
  const [envPage, pipelinePage] = await Promise.all([
    appApi.listApplicationEnvironments(form.application_id, { page: 1, page_size: 200 }),
    cicdApi.listPipelines({ application_id: form.application_id, page: 1, page_size: 200 }),
  ])
  formEnvironments.value = envPage.items || []
  formPipelines.value = pipelinePage.items || []
}

const createRelease = async () => {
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
  } finally {
    saving.value = false
  }
}

const approve = async (release) => {
  await cicdApi.approveRelease(release.id)
  ElMessage.success('发布已批准')
  await loadReleases()
}

const reject = async (release) => {
  const result = await ElMessageBox.prompt('请输入拒绝原因', '拒绝发布', {
    confirmButtonText: '拒绝',
    cancelButtonText: '取消',
    inputType: 'textarea',
  }).catch(() => null)
  if (!result) return
  await cicdApi.rejectRelease(release.id, { message: result.value })
  ElMessage.success('发布已拒绝')
  await loadReleases()
}

const execute = async (release) => {
  await cicdApi.executeRelease(release.id, {})
  ElMessage.success(release.pipeline_id ? '发布已启动并触发流水线' : '发布已启动')
  await loadReleases()
}

const openDetail = async (release) => {
  releaseDetail.value = await cicdApi.getRelease(release.id)
  detailVisible.value = true
}

const releaseActions = (row) => [
  { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
  { label: '批准', icon: CircleCheck, type: 'success', show: row.approval_status === 'pending', onClick: () => approve(row) },
  { label: '拒绝', icon: CircleClose, type: 'danger', show: row.approval_status === 'pending', onClick: () => reject(row) },
  { label: '执行', icon: VideoPlay, type: 'primary', show: row.approval_status === 'approved' && row.status === 'pending', onClick: () => execute(row) },
]

onMounted(async () => {
  await loadApplications()
  await loadReleases()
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
  width: 240px;
}
.search-select {
  width: 220px;
}
.search-select-xs {
  width: 150px;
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
.history-title {
  margin: 18px 0 12px;
  color: var(--txt-strong);
  font-weight: 700;
}
@media (max-width: 980px) {
  .search-keyword,
  .search-select,
  .search-select-xs {
    width: 100%;
  }
}
</style>
