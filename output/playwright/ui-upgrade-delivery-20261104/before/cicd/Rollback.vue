<template>
  <div class="page-container cicd-page ui-workbench">
    <PageHeader title="回滚中心" icon="RefreshLeft" accent="var(--color-primary)">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading || candidateLoading" @click="loadAll">刷新</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="search-panel">
      <el-select v-model="query.application_id" placeholder="应用" clearable filterable class="search-select" @change="onAppChange">
        <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
      </el-select>
      <el-select v-model="query.environment_id" placeholder="环境" clearable filterable class="search-select" :disabled="!query.application_id" @change="applyFilters">
        <el-option v-for="env in environments" :key="env.id" :label="`${env.name} (${envTypeLabel(env.env_type)})`" :value="env.id" />
      </el-select>
      <el-select v-model="query.status" placeholder="回滚状态" clearable class="search-select-xs" @change="applyFilters">
        <el-option label="待审批" value="pending" />
        <el-option label="执行中" value="executing" />
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failed" />
        <el-option label="已取消" value="cancelled" />
      </el-select>
      <el-input v-model="query.keyword" placeholder="版本 / 构建号 / 流水线" clearable class="search-keyword" @keyup.enter="applyFilters" />
      <el-button @click="applyFilters">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
    </div>

    <div class="summary-grid">
      <div class="summary-item">
        <div class="summary-value">{{ candidateTotal }}</div>
        <div class="summary-label">可选版本</div>
      </div>
      <div class="summary-item">
        <div class="summary-value">{{ rollbackTotal }}</div>
        <div class="summary-label">回滚单</div>
      </div>
      <div class="summary-item">
        <div class="summary-value">{{ pendingCount }}</div>
        <div class="summary-label">待处理</div>
      </div>
      <div class="summary-item">
        <div class="summary-value">{{ completedCount }}</div>
        <div class="summary-label">已完成</div>
      </div>
    </div>

    <div class="content-grid">
      <div class="table-panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">可回滚版本</div>
            <div class="muted">仅展示成功发布，当前版本不可作为目标版本</div>
          </div>
          <el-button :loading="candidateLoading" @click="loadCandidates">刷新版本</el-button>
        </div>
        <el-table :data="candidates" stripe v-loading="(candidateLoading) || pageQueryState.loading">
          <el-table-column label="版本" min-width="180">
            <template #default="{ row }">
              <div class="version-line">
                <span class="strong">{{ versionLabel(row) }}</span>
                <el-tag v-if="row.is_current" size="small" type="success" effect="plain">当前</el-tag>
              </div>
              <div class="muted">{{ row.branch || '-' }} / {{ row.build_number || '-' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="应用环境" width="190">
            <template #default="{ row }">
              <div>{{ row.application_name || row.application_id }}</div>
              <div class="muted">{{ row.environment_name || row.environment_id }}</div>
            </template>
          </el-table-column>
          <el-table-column label="流水线" width="150" show-overflow-tooltip>
            <template #default="{ row }">{{ row.pipeline_name || '-' }}</template>
          </el-table-column>
          <el-table-column label="发布时间" width="170">
            <template #default="{ row }">{{ row.completed_at || row.created_at || '-' }}</template>
          </el-table-column>
          <el-table-column label="操作" width="120" fixed="right">
            <template #default="{ row }">
              <TableActions :max="1" :actions="candidateActions(row)" />
            </template>
          </el-table-column>
        <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        <div class="pager">
          <ListPagination :page="candidateQuery.page" :page-size="candidateQuery.page_size" :total="pageQueryState.error ? null : (candidateTotal)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { candidateQuery.page = value; loadCandidates() }" @size-change="value => { candidateQuery.page_size = value; candidateQuery.page = 1; loadCandidates() }" />
        </div>
      </div>

      <div class="table-panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">回滚单</div>
            <div class="muted">回滚请求复用发布审批与执行流程</div>
          </div>
          <el-button :loading="loading" @click="loadRollbacks">刷新回滚单</el-button>
        </div>
        <el-table :data="rollbacks" stripe v-loading="(loading) || pageQueryState.loading">
          <el-table-column label="版本变更" min-width="180">
            <template #default="{ row }">
              <div class="strong">{{ row.from_version || '-' }}</div>
              <div class="muted">-> {{ row.to_version || '-' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="应用环境" min-width="160">
            <template #default="{ row }">
              <div>{{ row.application_name || row.application_id }}</div>
              <div class="muted">{{ row.environment_name || row.environment_id }}</div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="120">
            <template #default="{ row }"><StatusTag :status="row.status || 'pending'" /></template>
          </el-table-column>
          <el-table-column label="审批" width="105">
            <template #default="{ row }"><StatusTag :status="row.approval_status || 'pending'" /></template>
          </el-table-column>
          <el-table-column label="操作" width="120" fixed="right">
            <template #default="{ row }">
              <TableActions :max="1" :actions="rollbackActions(row)" />
            </template>
          </el-table-column>
        <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        <div class="pager">
          <ListPagination :page="rollbackQuery.page" :page-size="rollbackQuery.page_size" :total="pageQueryState.error ? null : (rollbackTotal)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { rollbackQuery.page = value; loadRollbacks() }" @size-change="value => { rollbackQuery.page_size = value; rollbackQuery.page = 1; loadRollbacks() }" />
        </div>
      </div>
    </div>

    <el-dialog v-model="rollbackVisible" title="提交回滚" width="620px" destroy-on-close>
      <template v-if="selectedCandidate">
        <el-alert type="warning" show-icon :closable="false" class="rollback-alert">
          <template #title>
            将 {{ selectedCandidate.application_name }} / {{ selectedCandidate.environment_name }} 从
            {{ selectedCandidate.current_version || '当前版本' }} 回滚到 {{ versionLabel(selectedCandidate) }}
          </template>
        </el-alert>
        <el-form :model="rollbackForm" label-width="90px">
          <el-form-item label="目标版本">
            <el-input :model-value="versionLabel(selectedCandidate)" disabled />
          </el-form-item>
          <el-form-item label="构建号">
            <el-input :model-value="selectedCandidate.build_number || '-'" disabled />
          </el-form-item>
          <el-form-item label="回滚原因" required>
            <el-input v-model="rollbackForm.reason" type="textarea" :rows="4" maxlength="2000" show-word-limit />
          </el-form-item>
        </el-form>
      </template>
      <template #footer>
        <el-button @click="rollbackVisible = false">取消</el-button>
        <el-button type="danger" :loading="saving" @click="submitRollback">提交回滚</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" title="回滚详情" size="720px">
      <template v-if="releaseDetail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="应用">{{ releaseDetail.application_name || releaseDetail.application_id }}</el-descriptions-item>
          <el-descriptions-item label="环境">{{ releaseDetail.environment_name || releaseDetail.environment_id }}</el-descriptions-item>
          <el-descriptions-item label="目标版本">{{ releaseDetail.version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="构建号">{{ releaseDetail.build_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="回滚来源">{{ releaseDetail.config?.source_release_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="回滚目标">{{ releaseDetail.config?.target_release_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="状态"><StatusTag :status="releaseDetail.status" /></el-descriptions-item>
          <el-descriptions-item label="审批"><StatusTag :status="releaseDetail.approval_status" /></el-descriptions-item>
          <el-descriptions-item label="流水线">{{ releaseDetail.pipeline_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ releaseDetail.created_at || '-' }}</el-descriptions-item>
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
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, RefreshLeft, CircleCheck, CircleClose, VideoPlay, View } from '@element-plus/icons-vue'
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
const candidateLoading = ref(false)
const saving = ref(false)
const applications = ref([])
const environments = ref([])
const rollbacks = ref([])
const candidates = ref([])
const rollbackTotal = ref(0)
const candidateTotal = ref(0)
const rollbackVisible = ref(false)
const detailVisible = ref(false)
const selectedCandidate = ref(null)
const releaseDetail = ref(null)

const query = reactive({
  application_id: null,
  environment_id: null,
  status: '',
  keyword: '',
})

const candidateQuery = reactive({
  page: 1,
  page_size: 10,
})

const rollbackQuery = reactive({
  page: 1,
  page_size: 10,
})

const rollbackForm = reactive({
  reason: '',
})

const pendingCount = computed(() => rollbacks.value.filter((item) => ['pending', 'executing'].includes(item.status)).length)
const completedCount = computed(() => rollbacks.value.filter((item) => ['success', 'failed', 'cancelled', 'rolled_back'].includes(item.status)).length)

const envTypeLabel = (value) => ({
  dev: '开发',
  test: '测试',
  uat: 'UAT',
  pre: '预发布',
  prod: '生产',
  dr: '灾备',
  custom: '自定义',
}[value] || value || '-')

const cleanPayload = (payload) => Object.fromEntries(Object.entries(payload).filter(([, value]) => value !== '' && value !== null && value !== undefined))
const versionLabel = (row) => row?.version || row?.build_number || `#${row?.id}`

const loadApplications = async () => {
  return pageQueryState.run("loadApplications", async (_isCurrentQuery) => {

  const data = await appApi.listAllApplications()
 if (!_isCurrentQuery()) return;

  applications.value = data.items || []

  })
}

const loadEnvironments = async () => {
  return pageQueryState.run("loadEnvironments", async (_isCurrentQuery) => {

  if (!query.application_id) {
    environments.value = []
    query.environment_id = null
    return
  }
  const data = await appApi.listApplicationEnvironments(query.application_id, { page: 1, page_size: 200 })
 if (!_isCurrentQuery()) return;

  environments.value = data.items || []

  })
}

const baseParams = () => cleanPayload({
  application_id: query.application_id,
  environment_id: query.environment_id,
  keyword: query.keyword,
})

const loadCandidates = async () => {
  return pageQueryState.run("loadCandidates", async (_isCurrentQuery) => {

  candidateLoading.value = true
  try {
    const data = await cicdApi.listRollbackCandidates(cleanPayload({ ...baseParams(), ...candidateQuery }))
 if (!_isCurrentQuery()) return;

    candidates.value = data.items || []
    candidateTotal.value = data.total || 0
  } finally {
    candidateLoading.value = false
  }

  })
}

const loadRollbacks = async () => {
  return pageQueryState.run("loadRollbacks", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const data = await cicdApi.listRollbacks(cleanPayload({ ...baseParams(), status: query.status, ...rollbackQuery }))
 if (!_isCurrentQuery()) return;

    rollbacks.value = data.items || []
    rollbackTotal.value = data.total || 0
  } finally {
    loading.value = false
  }

  })
}

const loadAll = async () => {
  return pageQueryState.run("loadAll", async (_isCurrentQuery) => {

  await Promise.all([loadCandidates(), loadRollbacks()])
 if (!_isCurrentQuery()) return;


  })
}

const applyFilters = async () => {
  candidateQuery.page = 1
  rollbackQuery.page = 1
  await loadAll()
}

const resetFilters = async () => {
  query.application_id = null
  query.environment_id = null
  query.status = ''
  query.keyword = ''
  environments.value = []
  await applyFilters()
}

const onAppChange = async () => {
  query.environment_id = null
  await loadEnvironments()
  await applyFilters()
}

const openRollback = (candidate) => {
  selectedCandidate.value = candidate
  rollbackForm.reason = ''
  rollbackVisible.value = true
}

const submitRollback = async () => {
  if (!selectedCandidate.value) return
  if (!rollbackForm.reason.trim()) {
    ElMessage.warning('请输入回滚原因')
    return
  }
  saving.value = true
  try {
    await cicdApi.createRollback({
      application_id: selectedCandidate.value.application_id,
      environment_id: selectedCandidate.value.environment_id,
      target_release_id: selectedCandidate.value.id,
      to_version: versionLabel(selectedCandidate.value),
      reason: rollbackForm.reason.trim(),
    })
    ElMessage.success('回滚请求已提交')
    rollbackVisible.value = false
    await loadAll()
  } finally {
    saving.value = false
  }
}

const approve = async (rollback) => {
  await cicdApi.approveRelease(rollback.release_id)
  ElMessage.success('回滚已批准')
  await loadRollbacks()
}

const reject = async (rollback) => {
  const result = await ElMessageBox.prompt('请输入拒绝原因', '拒绝回滚', {
    confirmButtonText: '拒绝',
    cancelButtonText: '取消',
    inputType: 'textarea',
  }).catch(() => null)
  if (!result) return
  await cicdApi.rejectRelease(rollback.release_id, { message: result.value })
  ElMessage.success('回滚已拒绝')
  await loadRollbacks()
}

const execute = async (rollback) => {
  await cicdApi.executeRelease(rollback.release_id, {})
  ElMessage.success(rollback.pipeline_id ? '回滚已启动并触发流水线' : '回滚已启动')
  await loadRollbacks()
}

const openDetail = async (rollback) => {
  releaseDetail.value = await cicdApi.getRelease(rollback.release_id)
  detailVisible.value = true
}

const candidateActions = (row) => [
  { label: '回滚', icon: RefreshLeft, type: 'danger', pinned: true, disabled: row.is_current, onClick: () => openRollback(row) },
]

const rollbackActions = (row) => [
  { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
  { label: '批准', icon: CircleCheck, type: 'success', show: row.approval_status === 'pending', onClick: () => approve(row) },
  { label: '拒绝', icon: CircleClose, type: 'danger', show: row.approval_status === 'pending', onClick: () => reject(row) },
  { label: '执行', icon: VideoPlay, type: 'primary', show: row.approval_status === 'approved' && row.status === 'pending', onClick: () => execute(row) },
]

onMounted(async () => {
  await loadApplications()
  await loadAll()
})
</script>

<style scoped>
.cicd-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.search-panel,
.table-panel,
.summary-item {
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
.search-select {
  width: 220px;
}
.search-select-xs {
  width: 140px;
}
.search-keyword {
  width: 230px;
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}
.summary-value {
  color: var(--txt-strong);
  font-size: 24px;
  font-weight: 700;
  line-height: 1.2;
}
.summary-label {
  margin-top: 4px;
  color: var(--text-secondary);
  font-size: 12px;
}
.content-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(0, 0.92fr);
  gap: 14px;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.panel-title,
.strong {
  color: var(--txt-strong);
  font-weight: 700;
}
.muted {
  color: var(--text-secondary);
  font-size: 12px;
}
.version-line {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}
.rollback-alert {
  margin-bottom: 16px;
}
.history-title {
  margin: 18px 0 12px;
  color: var(--txt-strong);
  font-weight: 700;
}
@media (max-width: 1200px) {
  .content-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 760px) {
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .search-select,
  .search-select-xs,
  .search-keyword {
    width: 100%;
  }
}
</style>
