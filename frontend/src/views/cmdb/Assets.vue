<template>
  <div class="page-container ui-workbench">
    <PageHeader title="资产中心" description="统一检索和管理多云资产" icon="Briefcase" accent="var(--color-primary)">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="reloadAll">刷新</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="asset-kpis">
      <button
        class="asset-kpi-card total-card"
        :class="{ active: !query.resource_type }"
        type="button"
        @click="applyTypeFilter(null)"
      >
        <span class="kpi-label">总资产数量</span>
        <span class="kpi-value">{{ pageQueryState.display(stats.total) }}</span>
      </button>
      <button
        v-for="card in typeCards"
        :key="card.resource_type"
        class="asset-kpi-card type-card"
        :class="{ active: query.resource_type === card.resource_type }"
        :style="{ '--kpi-accent': card.color }"
        type="button"
        @click="applyTypeFilter(card.resource_type)"
      >
        <span class="kpi-label">{{ card.label }}</span>
        <span class="kpi-code">{{ card.resource_type }}</span>
        <span class="kpi-value">{{ card.value }}</span>
      </button>
    </div>

    <ListFilterBar>
        <el-input
          v-model="query.keyword"
          placeholder="实例名称 / ID / IP"
          :prefix-icon="Search"
          clearable
          class="list-filter-search"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select
          v-model="query.cloud_type"
          placeholder="云厂商"
          clearable
         
          @change="applyFilters"
        >
          <el-option v-for="item in filters.cloud_types" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select
          v-model="query.resource_type"
          placeholder="资源类型"
          clearable
         
          @change="applyFilters"
        >
          <el-option v-for="item in filters.resource_types" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select
          v-model="query.status"
          placeholder="状态"
          clearable
         
          @change="applyFilters"
        >
          <el-option v-for="item in filters.statuses" :key="item" :label="resourceStatusLabel(item)" :value="item" />
        </el-select>
        <template #actions>
          <el-button link class="advanced-toggle" @click="showAdvanced = !showAdvanced">
          {{ showAdvanced ? '收起' : '高级筛选' }}
          <el-icon><component :is="showAdvanced ? 'ArrowUp' : 'ArrowDown'" /></el-icon>
        </el-button>
          <el-button :icon="RefreshLeft" @click="resetFilters">重置</el-button>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button>
        </template>

      <template #extra>
        <el-collapse-transition>
          <ListFilterBar v-show="showAdvanced" nested label="高级筛选">
          <el-select
            v-model="query.region"
            placeholder="地域"
            clearable
            filterable
           
            @change="applyFilters"
          >
            <el-option v-for="item in filters.regions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-select
            v-model="query.account_id"
            placeholder="云账号"
            clearable
            filterable
           
            @change="applyFilters"
          >
            <el-option v-for="account in accounts" :key="account.id" :label="account.name" :value="account.id" />
          </el-select>
          </ListFilterBar>
        </el-collapse-transition>
      </template>
    </ListFilterBar>

    <MetricRail :items="resultMetrics" />

    <DataTableCard>
      <el-table class="list-data-table"
        v-loading="(loading) || pageQueryState.loading"
        :data="assets"
        stripe
        :max-height="620"
        @sort-change="onSortChange"
        @row-click="openDetail"
      >
        <el-table-column label="云厂商" width="110">
          <template #default="{ row }">
            <el-tag :type="CLOUD_TAG_TYPE[row.cloud_type] || 'info'" effect="light" size="small">
              {{ cloudLabel(row.cloud_type) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="资源类型" width="110">
          <template #default="{ row }">{{ resourceTypeLabel(row.resource_type) }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.name" label="实例名称 / ID">
          <template #default="{ row }">
            <div class="asset-name">{{ row.instance_name || '—' }}</div>
            <div class="mono text-muted list-text-line" :title="row.instance_id">{{ row.instance_id }}</div>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status" :label="resourceStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.location" label="IP 地址">
          <template #default="{ row }">
            <div v-if="row.public_ip" class="mono ip-public">公 {{ row.public_ip }}</div>
            <div v-if="row.private_ip" class="mono text-muted">私 {{ row.private_ip }}</div>
            <span v-if="!row.public_ip && !row.private_ip" class="text-muted">—</span>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.location" label="地域 / 可用区">
          <template #default="{ row }">
            <span>{{ row.region || '—' }}</span>
            <span v-if="row.zone" class="text-muted"> / {{ row.zone }}</span>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.location" prop="account_name" label="云账号" />
        <el-table-column v-bind="listColumns.date" prop="sync_time" label="同步时间" sortable="custom">
          <template #default="{ row }">{{ formatTime(row.sync_time) }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.actionWide" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :max="2" :actions="[
              { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
              { label: '刷新', show: isAdmin, icon: Refresh, loading: refreshingId === row.id, onClick: () => refreshAsset(row) },
            ]" />
          </template>
        </el-table-column>
        <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
          <el-empty description="暂无资产数据" />
        </template></template>
      </el-table>
      <template #footer>
        <ListPagination :page="query.page" :page-size="query.page_size" :total="pageQueryState.error ? null : (total)" :page-sizes="[20, 50, 100, 200]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { query.page = value; loadAssets(value) }" @size-change="value => { query.page_size = value; query.page = 1; onSizeChange(value) }" />
      </template>

    </DataTableCard>

    <el-drawer :model-value="detailVisible" title="资产详情" size="min(580px, 100vw)" destroy-on-close @update:model-value="value => { if (!value) closeDetail() }">
      <el-alert v-if="invalidId" title="资产标识无效" type="warning" :closable="false" />
      <QueryFeedback :state="pageQueryState.panel('openDetail')" />
      <div v-loading="detailLoading" class="detail-wrap">
        <template v-if="detail">
          <div class="detail-header">
            <div class="detail-title">
              <el-tag :type="CLOUD_TAG_TYPE[detail.cloud_type] || 'info'" effect="light" size="small">
                {{ cloudLabel(detail.cloud_type) }}
              </el-tag>
              <span>{{ detail.instance_name || detail.instance_id }}</span>
            </div>
            <StatusTag :status="detail.status" :label="resourceStatusLabel(detail.status)" />
          </div>

          <el-tabs v-model="detailTab">
            <el-tab-pane label="基础信息" name="basic">
              <el-descriptions :column="1" border size="small" class="detail-desc">
                <el-descriptions-item label="平台资产 ID"><RecordIdentifier :value="detail.id" label="平台资产 ID" /></el-descriptions-item>
                <el-descriptions-item label="资源类型">{{ resourceTypeLabel(detail.resource_type) }}</el-descriptions-item>
                <el-descriptions-item label="实例名称">{{ detail.instance_name || '—' }}</el-descriptions-item>
                <el-descriptions-item label="实例 ID">
                  <RecordIdentifier :value="detail.instance_id" label="云实例 ID" />
                </el-descriptions-item>
                <el-descriptions-item label="云账号">{{ detail.account_name || '—' }}</el-descriptions-item>
                <el-descriptions-item label="地域 / 可用区">
                  {{ detail.region || '—' }}<span v-if="detail.zone"> / {{ detail.zone }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="创建时间">{{ formatTime(detail.created_time) }}</el-descriptions-item>
                <el-descriptions-item label="同步时间">{{ formatTime(detail.sync_time) }}</el-descriptions-item>
              </el-descriptions>
            </el-tab-pane>
            <el-tab-pane v-if="canKnowledge('knowledge:read')" label="文档与知识" name="knowledge">
              <KnowledgeRelated v-if="detailTab === 'knowledge'" kind="resource" :target-id="detail.id" />
            </el-tab-pane>
            <el-tab-pane label="所属应用" name="applications">
              <AssetApplications v-if="detailTab === 'applications'" :key="detail.id" :resource-id="detail.id" />
            </el-tab-pane>
            <el-tab-pane label="库存与漂移" name="quality">
              <router-link :to="{name:'CloudHistory',query:{resource_id:detail.id}}">查看该资产的变更历史</router-link>
              <el-descriptions :column="1" border class="detail-desc">
                <el-descriptions-item label="库存状态">{{ ({active:'在库', missing:'同步未发现'})[detail.inventory_state] || detail.inventory_state || '未知' }}</el-descriptions-item>
                <el-descriptions-item label="首次发现">{{ formatTime(detail.first_seen_at) }}</el-descriptions-item>
                <el-descriptions-item v-if="detail.missing_since" label="未发现起始时间">{{ formatTime(detail.missing_since) }}</el-descriptions-item>
                <el-descriptions-item label="最近同步">{{ formatTime(detail.sync_time) }}</el-descriptions-item>
                <el-descriptions-item label="漂移结论">{{ ({matched:'配置一致',drifted:'存在漂移',unavailable:'探测不可用'})[detail.drift_status] || detail.drift_status || '未获取' }}</el-descriptions-item>
                <el-descriptions-item label="漂移观测时间">{{ formatTime(detail.drift_observed_at) }}</el-descriptions-item>
              </el-descriptions>
            </el-tab-pane>
            <el-tab-pane label="网络信息" name="network">
              <el-descriptions :column="1" border size="small" class="detail-desc">
                <el-descriptions-item label="公网 IP">
                  <span class="mono ip-public">{{ detail.public_ip || '—' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="私网 IP">
                  <span class="mono">{{ detail.private_ip || '—' }}</span>
                </el-descriptions-item>
              </el-descriptions>
            </el-tab-pane>
            <el-tab-pane label="标签" name="tags">
              <div v-if="hasTags" class="tag-list">
                <div v-for="(value, key) in detail.tags" :key="key" class="tag-row">
                  <span class="tag-key mono">{{ key }}</span>
                  <span class="text-muted">=</span>
                  <span>{{ value || '(空)' }}</span>
                </div>
              </div>
              <el-empty v-else :description="pageQueryState.error ? '数据读取失败，请重新读取' : (&quot;该资产无标签&quot;)" :image-size="60" />
            </el-tab-pane>
            <el-tab-pane label="原始数据" name="raw">
              <pre class="raw-json">{{ prettyRaw }}</pre>
            </el-tab-pane>
          </el-tabs>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { computed, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import RecordIdentifier from '@/components/common/RecordIdentifier.vue'
import KnowledgeRelated from '@/components/knowledge/KnowledgeRelated.vue'
import { usePermission } from '@/composables/usePermission'
const { can: canKnowledge, isAdmin } = usePermission()
import AssetApplications from '@/components/applications/AssetApplications.vue'
import { ElMessage } from 'element-plus'
import { Refresh, RefreshLeft, Search, View } from '@element-plus/icons-vue'
import TableActions from '@/components/common/TableActions.vue'
import * as accountsApi from '@/api/accounts'
import * as dashboardApi from '@/api/dashboard'
import * as resourcesApi from '@/api/resources'
import {
  CLOUD_TAG_TYPE,
  cloudLabel,
  resourceStatusLabel,
  resourceTypeLabel,
} from '@/constants'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import MetricRail from '@/components/common/MetricRail.vue'
import { formatTime } from '@/utils/format'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const detailLoading = ref(false)
const showAdvanced = ref(false)
const detailVisible = ref(false)
const detailTab = ref('basic')
const refreshingId = ref(null)
const route = useRoute()
const router = useRouter()
const invalidId = ref(false)

const assets = shallowRef([])
const detail = ref(null)
const accounts = shallowRef([])
const typeStats = shallowRef([])
const filters = reactive({
  cloud_types: [],
  resource_types: [],
  statuses: [],
  regions: [],
})
const stats = reactive({
  total: 0,
  running: 0,
  stopped: 0,
})
const total = ref(0)

function normalizeResourceTypeParam(value) {
  const raw = Array.isArray(value) ? value[0] : value
  return raw ? String(raw).toUpperCase() : null
}

const query = reactive({
  page: 1,
  page_size: 20,
  keyword: '',
  cloud_type: null,
  resource_type: normalizeResourceTypeParam(route.query.resource_type),
  region: null,
  status: null,
  account_id: null,
  sort_by: 'sync_time',
  order: 'desc',
})

const hasTags = computed(() => detail.value?.tags && Object.keys(detail.value.tags).length > 0)
const prettyRaw = computed(() =>
  detail.value?.raw_data ? JSON.stringify(detail.value.raw_data, null, 2) : '无原始数据',
)
const typeCards = computed(() =>
  typeStats.value.map((item, index) => {
    const code = String(item.resource_type || '').toUpperCase()
    const name = item.name || resourceTypeLabel(code)
    return {
      resource_type: code,
      label: name === code ? '其他资源' : name,
      value: item.value || 0,
      color: `var(--chart-${['blue','green','violet','amber','rose','cyan','pink'][index % 7]})`,
    }
  }),
)
const resultMetrics = computed(() => [
  { key: 'result', label: '当前结果', value: total.value, tone: 'accent' },
  { key: 'running', label: '运行中', value: pageQueryState.display(stats.running), tone: 'success' },
  { key: 'stopped', label: '已停止', value: pageQueryState.display(stats.stopped) },
])

function buildParams() {
  return Object.fromEntries(
    Object.entries(query).filter(([, value]) => value !== null && value !== '' && value !== undefined),
  )
}

async function loadStats() {
  return pageQueryState.run("loadStats", async (_isCurrentQuery) => {

  const [summaryResult, typeResult] = await Promise.allSettled([
    dashboardApi.getSummary(),
    dashboardApi.getTypeStats(),
  ])
 if (!_isCurrentQuery()) return;


  const failed=[summaryResult,typeResult].find(item=>item.status==='rejected');if(failed)pageQueryState.fail('loadStats',failed.reason)
  if (summaryResult.status === 'fulfilled') {
    const summary = summaryResult.value || {}
    stats.total = summary.total_resources || 0
    stats.running = summary.running_resources || 0
    stats.stopped = summary.stopped_resources || 0
  }

  if (typeResult.status === 'fulfilled') {
    typeStats.value = typeResult.value || []
  }

  })
}

async function loadAssets() {
  return pageQueryState.run("loadAssets", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const page = await resourcesApi.listResources(buildParams())
 if (!_isCurrentQuery()) return;

    assets.value = page.items || []
    total.value = page.total || 0
  } finally {
    loading.value = false
  }

  })
}

async function loadFilterOptions() {
  return pageQueryState.run("loadFilterOptions", async (_isCurrentQuery) => {

  const [filterResult, accountResult] = await Promise.allSettled([
    resourcesApi.fetchFilters(),
    accountsApi.listAccounts(),
  ])
 if (!_isCurrentQuery()) return;

  if (filterResult.status === 'fulfilled') {
    Object.assign(filters, filterResult.value || {})
  }
  if (accountResult.status === 'fulfilled') {
    accounts.value = accountResult.value || []
  }

  })
}

function applyFilters() {
  query.page = 1
  loadAssets()
}

function applyTypeFilter(resourceType) {
  query.resource_type = resourceType
  applyFilters()
}

function resetFilters() {
  Object.assign(query, {
    page: 1,
    keyword: '',
    cloud_type: null,
    resource_type: null,
    region: null,
    status: null,
    account_id: null,
    sort_by: 'sync_time',
    order: 'desc',
  })
  showAdvanced.value = false
  loadAssets()
}

function onSizeChange() {
  query.page = 1
  loadAssets()
}

function onSortChange({ prop, order }) {
  query.sort_by = prop || 'sync_time'
  query.order = order === 'ascending' ? 'asc' : 'desc'
  loadAssets()
}

function openDetail(row) {
  return router.replace({path:route.path,query:{...route.query,resource_id:String(row.id)}})
}
function closeDetail() {
  return router.replace({path:route.path,query:{...route.query,resource_id:undefined}})
}
watch(() => route.query.resource_id, raw => {
  pageQueryState.clear('openDetail')
  detail.value = null; detailLoading.value = false; detailTab.value = route.query.tab === 'knowledge' ? 'knowledge' : 'basic'
  detailVisible.value = raw !== undefined && route.path === '/cmdb/assets'
  invalidId.value = false
  if (!detailVisible.value) return
  if (typeof raw !== 'string' || !/^[1-9]\d*$/.test(raw) || !Number.isSafeInteger(Number(raw))) { invalidId.value = true; return }
  void pageQueryState.run('openDetail', async current => {
    detailLoading.value = true
    try {
      const data = await resourcesApi.getResource(Number(raw))
      if (current()) detail.value = data
    } finally { if (current()) detailLoading.value = false }
  })
}, {immediate:true})

async function refreshAsset(row) {
  refreshingId.value = row.id
  try {
    await resourcesApi.refreshResource(row.id)
    ElMessage.success('刷新成功')
    await Promise.all([loadAssets(), loadStats()])
  } finally {
    refreshingId.value = null
  }
}

async function reloadAll() {
  return pageQueryState.run("reloadAll", async (_isCurrentQuery) => {

  await Promise.all([loadAssets(), loadStats()])
 if (!_isCurrentQuery()) return;


  })
}

async function init() {
  await loadFilterOptions()
  await Promise.all([loadAssets(), loadStats()])
}

onMounted(init)
</script>

<style scoped>
.asset-kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(132px, 1fr));
  gap: 8px;
}
.asset-kpi-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  min-height: 82px;
  padding: 12px 14px;
  border: 1px solid var(--panel-border);
  border-radius: var(--radius-card);
  background: var(--panel);
  color: var(--txt-strong);
  cursor: pointer;
  text-align: left;
  transition: border-color var(--motion-fast) var(--ease-out), background var(--motion-fast) var(--ease-out);
}
.asset-kpi-card:hover,
.asset-kpi-card.active {
  border-color: color-mix(in srgb, var(--kpi-accent, var(--color-primary-light)) 55%, transparent);
  background: color-mix(in srgb, var(--kpi-accent, var(--color-primary-light)) 7%, var(--panel));
  box-shadow: inset 0 2px 0 color-mix(in srgb, var(--kpi-accent, var(--color-primary-light)) 70%, transparent),
              0 0 18px color-mix(in srgb, var(--kpi-accent, var(--color-primary-light)) 7%, transparent);
}
.kpi-label {
  color: var(--text-tertiary);
  font-size: 12px;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.kpi-code {
  color: var(--text-disabled);
  font-family: var(--font-mono);
  font-size: 10px;
  line-height: 1.2;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.kpi-value {
  color: var(--kpi-accent, var(--txt-strong));
  margin-top: 5px;
  font-size: 25px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1;
  text-shadow: 0 0 14px color-mix(in srgb, var(--kpi-accent, var(--color-primary-light)) 18%, transparent);
}
.total-card {
  --kpi-accent: var(--color-accent);
}

.search-row,
.result-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.advanced-toggle {
  color: var(--text-tertiary);
}

.result-strip {
  padding: 8px 14px;
  border: 1px solid var(--panel-border);
  border-radius: 8px;
  background: var(--panel);
}
.result-item {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 0 12px;
}
.result-item:first-child {
  padding-left: 0;
}
.result-value {
  font-size: 19px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.result-label {
  font-size: 12px;
}
.result-divider {
  width: 1px;
  height: 20px;
  background: var(--panel-border);
}

.asset-name {
  color: var(--txt-strong);
  font-weight: 600;
}
.ip-public {
  color: var(--color-warning);
}
:deep(.el-table__row) {
  cursor: pointer;
}

.detail-wrap {
  padding: 0 4px;
}
.detail-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--panel-border);
}
.detail-title {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  color: var(--txt-strong);
  font-size: 16px;
  font-weight: 600;
}
.detail-title span:last-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.detail-desc :deep(.el-descriptions__label) {
  width: 116px;
  color: var(--text-tertiary);
}
.tag-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.tag-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border: 1px solid var(--panel-border);
  border-radius: 8px;
  background: rgba(120, 160, 255, 0.05);
  color: var(--txt);
}
.tag-key {
  color: var(--color-primary-light);
}
.raw-json {
  max-height: 420px;
  overflow: auto;
  padding: 14px;
  border: 1px solid var(--panel-border);
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.3);
  color: #d4d4d4;
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-all;
}

@media (max-width: 720px) {
  .asset-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .result-strip {
    align-items: flex-start;
  }
  .result-divider {
    display: none;
  }
}

@media (max-width: 420px) {
  .asset-kpis { grid-template-columns: 1fr; }
}
</style>
