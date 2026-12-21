<template>
  <div class="page-container ui-workbench">

    <!-- ── 页面标题 ── -->
    <PageHeader
      title="同步日志"
      description="查看所有云账号的资源同步记录与执行状态"
      icon="Refresh"
      accent="var(--color-primary)"
    />
    <QueryFeedback :state="pageQueryState" />

    <!-- ── 统计栏 ── -->
    <MetricRail :items="syncMetrics.map(item => ({ ...item, value: pageQueryState.display(item.value, 'load') }))" />

    <DataTableCard>
      <template #filters>
        <ListFilterBar label="同步日志筛选">
          <el-select :model-value="accountId" aria-label="云账号" placeholder="按云账号筛选" clearable filterable @change="value => updateFilter('account_id', value)">
            <el-option v-for="a in accounts" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
          <el-select :model-value="status" placeholder="全部状态" aria-label="同步状态" clearable @change="value => updateFilter('status', value)">
            <el-option v-for="(label, key) in SYNC_STATUS_LABELS" :key="key" :label="label" :value="key" />
          </el-select>
          <el-tag v-if="observedAt" closable @close="updateFilter('observed_at', null)">截至 {{ formatTime(observedAt) }} 的 24 小时</el-tag>
          <template #actions><el-button :icon="Refresh" @click="load">刷新</el-button></template>
        </ListFilterBar>
      </template>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" stripe :max-height="600">
        <el-table-column prop="id" label="#" width="80" />
        <el-table-column v-bind="listColumns.location" label="云账号">
          <template #default="{ row }">{{ row.account_name || `账号#${row.account_id}` }}</template>
        </el-table-column>
        <el-table-column label="云厂商" width="110">
          <template #default="{ row }">
            <el-tag v-if="row.cloud_type" :type="CLOUD_TAG_TYPE[row.cloud_type] || 'info'" effect="light" size="small">
              {{ cloudLabel(row.cloud_type) }}
            </el-tag>
            <span v-else class="text-muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="触发方式" width="110">
          <template #default="{ row }">
            <el-tag size="small" effect="plain" :type="row.trigger_type === 'auto' ? 'info' : 'primary'">
              {{ syncTriggerLabel(row.trigger_type) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status" :label="syncStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.quantity" label="资源数" align="right">
          <template #default="{ row }">
            <span class="text-neon fw-bold">{{ ['success', 'partial'].includes(row.status) ? (row.resource_count ?? 0) : '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="成功 / 失败" width="110" align="center">
          <template #default="{ row }">
            <span class="text-success">{{ row.success_count }}</span>
            <span class="text-muted"> / </span>
            <span :class="row.failed_count ? 'text-danger' : 'text-muted'">{{ row.failed_count }}</span>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" label="开始时间">
          <template #default="{ row }">{{ formatTime(row.start_time) }}</template>
        </el-table-column>
        <el-table-column label="耗时" width="100">
          <template #default="{ row }">
            <span class="text-muted">{{ formatDuration(row.start_time, row.end_time) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="同步说明" min-width="160">
          <template #default="{ row }">
            <el-tooltip v-if="row.error_message || row.warning_message" :content="row.error_message || row.warning_message" placement="top" :show-after="300">
              <button class="error-cell" :class="{ 'scope-cell': !row.error_message }" type="button" @click="openError(row)">
                <el-icon class="error-icon"><WarnTriangleFilled v-if="row.error_message" /><InfoFilled v-else /></el-icon>
                <span class="error-msg">{{ row.error_message || row.warning_message }}</span>
              </button>
            </el-tooltip>
            <span v-else class="text-muted">—</span>
          </template>
        </el-table-column>
        <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
          <el-empty description="暂无同步记录" />
        </template></template>
      </el-table>
      <template #footer>
        <ListPagination :page="page" :page-size="pageSize" :total="pageQueryState.error ? null : (total)" :page-sizes="[20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { page = value; load(value) }" @size-change="value => { pageSize = value; page = 1; onSizeChange(value) }" />
      </template>

    </DataTableCard>

    <el-drawer v-model="errorVisible" title="同步详情" size="min(620px, 92vw)">
      <template v-if="selectedError">
        <el-descriptions :column="1" border class="error-meta">
          <el-descriptions-item label="云账号">{{ selectedError.account_name || `账号#${selectedError.account_id}` }}</el-descriptions-item>
          <el-descriptions-item label="云厂商">{{ cloudLabel(selectedError.cloud_type) }}</el-descriptions-item>
          <el-descriptions-item label="任务状态">
            <StatusTag :status="selectedError.status" :label="syncStatusLabel(selectedError.status)" />
          </el-descriptions-item>
          <el-descriptions-item label="开始时间">{{ formatTime(selectedError.start_time) }}</el-descriptions-item>
          <el-descriptions-item label="结束时间">{{ formatTime(selectedError.end_time) }}</el-descriptions-item>
        </el-descriptions>
        <template v-if="selectedError.error_message">
          <div class="error-detail-title">失败明细</div>
          <pre class="error-detail">{{ selectedError.error_message }}</pre>
        </template>
        <template v-if="selectedError.warning_message">
          <div class="error-detail-title">扫描范围与提示</div>
          <pre class="error-detail scope-detail">{{ selectedError.warning_message }}</pre>
        </template>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { InfoFilled, Refresh, WarnTriangleFilled } from '@element-plus/icons-vue'
import * as syncTasksApi from '@/api/syncTasks'
import * as accountsApi from '@/api/accounts'
import {
  CLOUD_TAG_TYPE,
  SYNC_STATUS_LABELS,
  cloudLabel,
  syncStatusLabel,
  syncTriggerLabel,
} from '@/constants'
import { formatDuration, formatTime } from '@/utils/format'
import StatusTag from '@/components/common/StatusTag.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import MetricRail from '@/components/common/MetricRail.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const rows = shallowRef([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const route = useRoute()
const router = useRouter()
function accountFromQuery(value) {
  const id = Number(value)
  return Number.isInteger(id) && id > 0 ? id : null
}
const accountId = computed(() => accountFromQuery(route.query.account_id))
const status = computed(() => typeof route.query.status === 'string' ? route.query.status : '')
const observedAt = computed(() => typeof route.query.observed_at === 'string' ? route.query.observed_at : '')
function updateFilter(key, value) {
  router.replace({ path: route.path, query: { ...route.query, [key]: value || undefined }, hash: route.hash })
}
const accounts = shallowRef([])
const errorVisible = ref(false)
const selectedError = ref(null)

// 当前页统计
const pageStats = computed(() => {
  const data = rows.value
  const success = data.filter((r) => r.status === 'success').length
  const partial = data.filter((r) => r.status === 'partial').length
  const failed  = data.filter((r) => r.status === 'failed').length
  const done = success + partial + failed
  const rate = done > 0 ? Math.round((success / done) * 100) + '%' : '—'
  return { success, partial, failed, rate }
})
const syncMetrics = computed(() => [
  { key: 'total', label: '总记录数', value: total.value },
  { key: 'success', label: '当前页成功', value: pageStats.value.success, tone: 'success' },
  { key: 'partial', label: '当前页部分成功', value: pageStats.value.partial, tone: 'warning' },
  { key: 'failed', label: '当前页失败', value: pageStats.value.failed, tone: 'danger' },
  { key: 'rate', label: '当前页成功率', value: pageStats.value.rate, tone: 'accent' },
])

async function load() {
  return pageQueryState.run("load", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize.value }
    if (accountId.value != null) params.account_id = accountId.value
    if (status.value) params.status = status.value
    if (observedAt.value) params.observed_at = observedAt.value
    const data = await syncTasksApi.listSyncTasks(params)
 if (!_isCurrentQuery()) return;

    rows.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }

  })
}

function applyFilter() {
  page.value = 1
  load()
}

watch([accountId, status, observedAt], applyFilter)

function onSizeChange() {
  page.value = 1
  load()
}

function openError(row) {
  selectedError.value = row
  errorVisible.value = true
}

async function init(){await Promise.allSettled([pageQueryState.run('accounts',async current=>{accounts.value=[];const data=await accountsApi.listAccounts();if(current())accounts.value=data||[]}),load()])}

onMounted(init)
</script>

<style scoped>
.error-cell.scope-cell, .scope-cell .error-icon { color: var(--text-secondary); }
.error-detail.scope-detail { color: var(--text-secondary); border-color: var(--border-color); background: var(--bg-container); }
/* 统计栏 */
.sync-stats-bar {
  display: flex;
  align-items: center;
  gap: 0;
  background: var(--panel);
  border: 1px solid var(--panel-border);
  border-radius: var(--radius-card);
  padding: 10px 14px;
  flex-wrap: wrap;
  gap: 8px;
}
.ssb-item {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 0 14px;
}
.ssb-item:first-child { padding-left: 0; }
.ssb-value {
  font-size: 19px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--txt-strong);
}
.ssb-label { font-size: 12px; }
.ssb-divider {
  width: 1px;
  height: 22px;
  background: var(--panel-border);
  flex-shrink: 0;
}

/* 语义色工具类 */
.text-success { color: var(--color-success); }
.text-warning { color: var(--color-warning); }
.text-danger  { color: var(--color-danger); }
.fw-bold { font-weight: 700; }

/* 表格 */

/* 错误单元格 */
.error-cell {
  display: flex;
  align-items: center;
  gap: 5px;
  cursor: help;
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  font: inherit;
  text-align: left;
}
.error-meta { margin-bottom: 18px; }
.error-detail-title {
  margin-bottom: 8px;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
}
.error-detail {
  max-height: 52vh;
  overflow: auto;
  padding: 14px;
  border: 1px solid rgba(255, 102, 122, 0.22);
  border-radius: var(--radius-card);
  background: rgba(255, 102, 122, 0.055);
  color: var(--color-danger);
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}
.error-icon {
  color: var(--color-danger);
  flex-shrink: 0;
  font-size: 14px;
}
.error-msg {
  color: var(--color-danger);
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}
</style>
