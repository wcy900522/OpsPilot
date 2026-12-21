<template>
  <div class="page-container cicd-page ui-workbench">
    <PageHeader description="选择已成功发布的目标版本，通过现有审批与执行流程提交回滚。" title="回滚中心" icon="RefreshLeft" accent="var(--color-primary)">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading || candidateLoading" @click="loadAll">刷新</el-button>
      </template>
    </PageHeader>
    <QueryFeedback v-if="options.error" :state="options" /><QueryFeedback v-if="envOptions.error || envOptions.loading" :state="envOptions" />

    <ListFilterBar>
      <el-select v-model="query.application_id" placeholder="应用" aria-label="应用" clearable filterable @change="onAppChange">
        <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
      </el-select>
      <el-select v-model="query.environment_id" placeholder="环境" aria-label="环境" clearable filterable :disabled="!query.application_id || envOptions.loading || !!envOptions.error" @change="applyFilters">
        <el-option v-for="env in environments" :key="env.id" :label="`${env.name} (${envTypeLabel(env.env_type)})`" :value="env.id" />
      </el-select>
      <el-select v-model="query.status" placeholder="回滚状态" aria-label="回滚状态" clearable @change="applyFilters">
        <el-option label="待审批" value="pending" />
        <el-option label="执行中" value="executing" />
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failed" />
        <el-option label="已取消" value="cancelled" />
      </el-select>
      <el-input v-model="query.keyword" placeholder="版本 / 构建号 / 流水线" aria-label="版本 / 构建号 / 流水线" clearable class="list-filter-search" @keyup.enter="applyFilters" @clear="applyFilters" />
      <template #actions>
        <el-button @click="resetFilters">重置</el-button>
      <el-button type="primary" @click="applyFilters">查询</el-button>
      </template>
    </ListFilterBar>

    <div class="summary-grid">
      <div class="summary-item">
        <div class="summary-value">{{ candidateState.error || candidateState.loading ? '—' : candidateTotal ?? '—' }}</div>
        <div class="summary-label">可选版本 · 全部结果</div>
      </div>
      <div class="summary-item">
        <div class="summary-value">{{ rollbackState.error || rollbackState.loading ? '—' : rollbackTotal ?? '—' }}</div>
        <div class="summary-label">回滚单 · 全部结果</div>
      </div>
      <div class="summary-item">
        <div class="summary-value">{{ pendingCount }}</div>
        <div class="summary-label">待处理 · 当前页</div>
      </div>
      <div class="summary-item">
        <div class="summary-value">{{ completedCount }}</div>
        <div class="summary-label">已完成 · 当前页</div>
      </div>
    </div>

    <div class="content-grid">
      <DataTableCard>
        <template #header>
          <div class="panel-head">
          <div>
            <div class="panel-title">可回滚版本</div>
            <div class="muted">仅展示成功发布，当前版本不可作为目标版本</div>
          </div>
          <el-button :loading="candidateLoading" @click="loadCandidates">刷新版本</el-button>
        </div>
        </template>
        <QueryFeedback v-if="candidateState.error" :state="candidateState" />
        <el-table class="list-data-table" :data="candidates" stripe v-loading="candidateLoading">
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
          <el-table-column v-bind="listColumns.name" label="流水线">
            <template #default="{ row }">{{ row.pipeline_name || '-' }}</template>
          </el-table-column>
          <el-table-column v-bind="listColumns.date" label="发布时间">
            <template #default="{ row }">{{ formatTime(row.completed_at || row.created_at) }}</template>
          </el-table-column>
          <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
            <template #default="{ row }">
              <TableActions :actions="candidateActions(row)" />
            </template>
          </el-table-column>
        <template #empty><ListEmptyState :error="candidateState.error" :loading="candidateLoading" :filtered="!!(query.application_id || query.keyword)" title="暂无可回滚版本" @retry="loadCandidates" @reset="resetFilters" /></template></el-table>
        <template #footer>
          <ListPagination :page="candidateQuery.page" :page-size="candidateQuery.page_size" :total="candidateTotal" :page-sizes="[10, 20, 50, 100]" :disabled="candidateLoading || !!candidateState.error" show-total @page-change="value => { candidateQuery.page = value; loadCandidates() }" @size-change="value => { candidateQuery.page_size = value; candidateQuery.page = 1; loadCandidates() }" />
        </template>
      </DataTableCard>

      <DataTableCard>
        <template #header>
          <div class="panel-head">
          <div>
            <div class="panel-title">回滚单</div>
            <div class="muted">回滚请求复用发布审批与执行流程</div>
          </div>
          <el-button :loading="loading" @click="loadRollbacks">刷新回滚单</el-button>
        </div>
        </template>
        <QueryFeedback v-if="rollbackState.error" :state="rollbackState" />
        <el-table class="list-data-table" :data="rollbacks" stripe v-loading="loading">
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
          <el-table-column v-bind="listColumns.status" label="状态">
            <template #default="{ row }"><StatusTag :status="row.status || 'unknown'" /></template>
          </el-table-column>
          <el-table-column v-bind="listColumns.status" label="审批">
            <template #default="{ row }"><StatusTag :status="row.approval_status || 'unknown'" /></template>
          </el-table-column>
          <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
            <template #default="{ row }">
              <TableActions :actions="rollbackActions(row)" />
            </template>
          </el-table-column>
        <template #empty><ListEmptyState :error="rollbackState.error" :loading="loading" :filtered="!!(query.application_id || query.keyword || query.status)" title="暂无回滚单" @retry="loadRollbacks" @reset="resetFilters" /></template></el-table>
        <template #footer>
          <ListPagination :page="rollbackQuery.page" :page-size="rollbackQuery.page_size" :total="rollbackTotal" :page-sizes="[10, 20, 50, 100]" :disabled="loading || !!rollbackState.error" show-total @page-change="value => { rollbackQuery.page = value; loadRollbacks() }" @size-change="value => { rollbackQuery.page_size = value; rollbackQuery.page = 1; loadRollbacks() }" />
        </template>
      </DataTableCard>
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

    <ReleaseDetailDrawer v-model="detailVisible" :release-id="detailId" title="回滚详情" />
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { usePermission } from '@/composables/usePermission'
const {can}=usePermission()
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, RefreshLeft, CircleCheck, CircleClose, VideoPlay, View } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as appApi from '@/api/applications'
import * as cicdApi from '@/api/cicd'
import { useAsyncResource } from '@/composables/useAsyncResource'
import { useDeliveryActions } from '@/composables/useDeliveryActions'
import ReleaseDetailDrawer from '@/components/cicd/ReleaseDetailDrawer.vue'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import { formatTime } from '@/utils/format'



const saving = ref(false)
const rollbackVisible = ref(false)
const detailVisible = ref(false)
const selectedCandidate = ref(null)
const detailId = ref(null)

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

const candidateState = useAsyncResource(params => cicdApi.listRollbackCandidates(params), { items: [], total: null })
const rollbackState = useAsyncResource(params => cicdApi.listRollbacks(params), { items: [], total: null })
const options = useAsyncResource(()=>can('app:read')?appApi.listAllApplications():Promise.resolve({items:[]}), { items: [] })
const applications = computed(() => options.data.items || [])
const envOptions = useAsyncResource(async () => {
  if (!query.application_id) return []
  const result = await appApi.listApplicationEnvironments(query.application_id, { page: 1, page_size: 200 })
  return result.items || []
}, [])
const environments = computed(() => envOptions.data)
const candidates = computed(() => candidateState.data.items)
const rollbacks = computed(() => rollbackState.data.items)
const candidateTotal = computed(() => candidateState.data.total)
const rollbackTotal = computed(() => rollbackState.data.total)
const candidateLoading = computed(() => candidateState.loading)
const loading = computed(() => rollbackState.loading)
const pendingCount = computed(() => rollbackState.loading || rollbackState.error ? '—' : rollbacks.value.filter(item => ['pending', 'executing'].includes(item.status)).length)
const completedCount = computed(() => rollbackState.loading || rollbackState.error ? '—' : rollbacks.value.filter(item => ['success', 'failed', 'cancelled', 'rolled_back'].includes(item.status)).length)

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

const baseParams = () => cleanPayload({ application_id: query.application_id, environment_id: query.environment_id, keyword: query.keyword })
const loadCandidates = () => candidateState.load({ ...baseParams(), ...candidateQuery })
const loadRollbacks = () => rollbackState.load(cleanPayload({ ...baseParams(), status: query.status, ...rollbackQuery }))
const loadAll = () => Promise.all([loadCandidates(), loadRollbacks()])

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
  envOptions.clear()
  await applyFilters()
}

const onAppChange = async () => {
  query.environment_id = null
  void envOptions.load()
  await applyFilters()
}

const openRollback = (candidate) => {
  selectedCandidate.value = candidate
  rollbackForm.reason = ''
  rollbackVisible.value = true
}

const submitRollback = async () => {
  if (saving.value) return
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
  } catch { /* API interceptor reports errors. */ } finally {
    saving.value = false
  }
}

const { busy, canManage, approve, reject, execute } = useDeliveryActions(loadRollbacks, { rollback: true })
const openDetail = row => { detailId.value = row.release_id; detailVisible.value = true }

const candidateActions = (row) => [
  { label: '回滚', show: canManage.value, icon: RefreshLeft, type: 'danger', pinned: true, disabled: row.is_current, onClick: () => openRollback(row) },
]

const rollbackActions = (row) => [
  { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
  { label: '批准', icon: CircleCheck, type: 'success', disabled: busy.value != null, loading: busy.value === row.id, show: canManage.value && row.approval_status === 'pending', onClick: () => approve(row) },
  { label: '拒绝', icon: CircleClose, type: 'danger', disabled: busy.value != null, loading: busy.value === row.id, show: canManage.value && row.approval_status === 'pending', onClick: () => reject(row) },
  { label: '执行', icon: VideoPlay, type: 'primary', disabled: busy.value != null, loading: busy.value === row.id, show: canManage.value && row.approval_status === 'approved' && row.status === 'pending', onClick: () => execute(row) },
]

onMounted(() => { void options.load(); void loadAll() })
</script>

<style scoped>
.cicd-page {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.summary-item {
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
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
  align-items: start;
  gap: 14px;
}
.panel-head {
  flex-wrap: wrap;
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
}
</style>
