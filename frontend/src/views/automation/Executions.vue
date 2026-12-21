<template>
  <div class="page ui-workbench">
    <PageHeader :title="(pageTitle)" :description="(pageDescription)" icon="Operation" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></template></PageHeader>
<el-alert v-if="route.query.job_id" :title="`当前查看作业 #${route.query.job_id} 的执行结果`" type="info" :closable="false"/>
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <template #header>执行记录</template>
      <ListFilterBar>
        <el-tag v-if="route.query.observed_at" closable @close="router.replace({query:{...route.query, status:statusFilter || undefined, observed_at:undefined}})">截至 {{ formatTime(route.query.observed_at) }} 的 24 小时</el-tag>
        <el-select v-model="statusFilter" placeholder="全部状态" clearable aria-label="执行记录状态" style="width:180px" @change="applyFilters"><el-option v-for="item in [{value:'success',label:'成功'},{value:'failed',label:'失败'},{value:'running',label:'执行中'},{value:'pending_approval',label:'待审批'}]" :key="item.value" :label="item.label" :value="item.value" /></el-select>
      </ListFilterBar>
      <el-table class="list-data-table"
        v-loading="pageQueryState.panel('loadData').loading"
        :data="rows"
        empty-text="暂无执行记录"
        highlight-current-row
        @row-click="loadLogs"
      >
        <el-table-column v-bind="listColumns.key" prop="execution_id" label="执行ID" />
        <el-table-column prop="script_id" label="脚本" width="90" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column prop="approval_status" label="审批" width="120"><template #default="{row}"><StatusTag :status="row.approval_status" /></template></el-table-column>
        <el-table-column prop="duration_ms" label="耗时(ms)" width="110" />
        <el-table-column label="错误摘要" min-width="260">
          <template #default="{ row }">
            <span class="single-line">{{ row.error_message || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间" />
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无执行记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="page" :page-size="pageSize" :total="total" :disabled="pageQueryState.loading || !!pageQueryState.panel('loadData').error" show-total @page-change="value => {page=value;loadData()}" @size-change="value => {pageSize=value;page=1;loadData()}" />
      </template>
    </DataTableCard>

    <section class="panel">
      <QueryFeedback :state="pageQueryState.panel('loadLogs')" />
      <div class="title">
        <span>日志明细</span>
        <small v-if="selectedExecution">当前执行：{{ selectedExecution.execution_id }}</small>
      </div>
      <el-table :data="logs" v-loading="pageQueryState.panel('loadLogs').loading" empty-text="选择执行记录查看日志">
        <el-table-column prop="created_at" label="时间" min-width="180" />
        <el-table-column prop="stream" label="流" width="100">
          <template #default="{ row }">
            <el-tag :type="streamType(row.stream)" effect="plain">{{ row.stream }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column label="内容" min-width="260">
          <template #default="{ row }">
            <div class="log-cell">
              <pre>{{ compact(row.content) }}</pre>
              <el-button link type="primary" @click.stop="openDetail(row)">查看</el-button>
            </div>
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;选择执行记录查看日志&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>

    <el-dialog v-model="detailVisible" title="日志详情" width="760px" class="log-dialog">
      <div class="detail-meta">
        <el-tag :type="streamType(detailRow?.stream)" effect="plain">{{ detailRow?.stream || '-' }}</el-tag>
        <span>{{ detailRow?.created_at || '-' }}</span>
        <span>ExitCode: {{ detailRow?.exit_code ?? '-' }}</span>
      </div>
      <pre class="detail-content">{{ detailRow?.content || '' }}</pre>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { formatTime } from '@/utils/format'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()


const route = useRoute()
const router = useRouter()
const page=ref(1),pageSize=ref(20),total=ref(null)
const statusFilter = ref(String(route.query.status || ''))
const currentView = computed(() => String(route.query.view || 'history'))
const loading = ref(false)
const rows = ref([])
const logs = ref([])
const selectedExecution = ref(null)
const detailVisible = ref(false)
const detailRow = ref(null)

const pageTitle = computed(() => route.meta.title || '执行历史')
const pageDescription = computed(() => (
  currentView.value === 'logs'
    ? '按执行记录查看 stdout、stderr 和 system 日志输出'
    : '查看每次自动化执行的状态、目标、耗时、审批和失败原因'
))

function statusType(status) {
  if (status === 'success') return 'success'
  if (status === 'failed' || status === 'rejected') return 'danger'
  if (status === 'pending_approval' || status === 'running') return 'warning'
  return 'info'
}

function streamType(stream) {
  if (stream === 'stdout') return 'success'
  if (stream === 'stderr') return 'danger'
  return 'info'
}

function compact(content) {
  const value = content || ''
  return value.length > 260 ? `${value.slice(0, 260)}...` : value
}

async function loadData() {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
  rows.value=[];total.value=null;logs.value=[];selectedExecution.value=null;pageQueryState.clear('loadLogs')


  loading.value = true
  try {
    const data = await api.listExecutions({ page:page.value,page_size:pageSize.value, job_id:route.query.job_id||undefined,status: statusFilter.value || undefined,observed_at:route.query.observed_at || undefined })
 if (!_isCurrentQuery()) return;

    rows.value = data?.items || [];total.value=data?.total??null
    if(selectedExecution.value && !rows.value.some(row=>row.id===selectedExecution.value.id)){selectedExecution.value=null;logs.value=[]}
    if (currentView.value === 'logs' && rows.value.length && !selectedExecution.value) {
      await loadLogs(rows.value[0])
 if (!_isCurrentQuery()) return;

    }
  } finally {
    loading.value = false
  }

  })
}

async function loadLogs(row) {
  return pageQueryState.run("loadLogs", async (_isCurrentQuery) => {

  selectedExecution.value = row
  logs.value = []
  const data = await api.listExecutionLogs(row.id, { page_size: 200 })
 if (!_isCurrentQuery()) return;

  logs.value = data?.items || []

  })
}

function openDetail(row) {
  detailRow.value = row
  detailVisible.value = true
}

function applyFilters(){page.value=1;loadData()}
watch(()=>[route.query.status,route.query.job_id,route.query.observed_at],()=>{statusFilter.value=String(route.query.status||'');applyFilters()})
onMounted(loadData)
</script>

<style scoped>
.page { color: var(--text-secondary); }
.head { display: flex; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
h2 { margin: 0; font-size: 22px; }
p { margin: 6px 0 0; color: var(--text-tertiary); }
.panel { margin-bottom: 16px; padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.title { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; color: var(--text-primary); font-weight: 700; }
.title small { color: var(--text-tertiary); font-weight: 400; }
.single-line { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-secondary); }
.log-cell { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 12px; }
.log-cell pre { max-height: 72px; margin: 0; overflow: hidden; white-space: pre-wrap; word-break: break-word; color: var(--text-secondary); font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; line-height: 1.45; }
.detail-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 12px; color: var(--text-tertiary); }
.detail-content { max-height: 58vh; margin: 0; padding: 14px; overflow: auto; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-input); color: var(--text-secondary); white-space: pre-wrap; word-break: break-word; font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; line-height: 1.55; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
:deep(.log-dialog .el-dialog) { max-width: calc(100vw - 32px); }
@media (max-width: 760px) {
  .head { flex-direction: column; }
  .log-cell { grid-template-columns: 1fr; }
}
</style>
