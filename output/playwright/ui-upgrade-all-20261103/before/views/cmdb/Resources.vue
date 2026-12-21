<template>
  <div class="page-container resource-workspace">
    <PageHeader title="资源列表" description="按云账号、类型与运行状态定位资源，查看同步时间与原始信息">
      <template #actions><span class="resource-observed">{{ observedAt ? `读取 ${formatTime(observedAt)}` : '等待资源数据' }}</span><el-button :icon="RefreshLeft" :loading="loading" @click="load">刷新</el-button></template>
    </PageHeader>
    <el-alert v-if="loadError" :title="loadError" type="warning" show-icon :closable="false" />

    <!-- ── 高级搜索面板 ── -->
    <div class="search-panel">
      <div class="search-row">
        <el-input
          v-model="query.keyword"
          placeholder="实例名称 / ID / IP"
          :prefix-icon="Search"
          clearable
          class="search-keyword"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select v-model="query.cloud_type" placeholder="云厂商" clearable class="search-select-sm" @change="applyFilters">
          <el-option v-for="o in filters.cloud_types" :key="o.value" :label="o.label" :value="o.value" />
        </el-select>
        <el-select v-model="query.resource_type" placeholder="资源类型" clearable class="search-select-sm" @change="applyFilters">
          <el-option v-for="o in filters.resource_types" :key="o.value" :label="o.label" :value="o.value" />
        </el-select>
        <el-select v-model="query.status" placeholder="状态" clearable class="search-select-xs" @change="applyFilters">
          <el-option v-for="s in filters.statuses" :key="s" :label="resourceStatusLabel(s)" :value="s" />
        </el-select>
        <div class="grow"></div>
        <el-button link class="toggle-advanced" :aria-expanded="showAdvanced" aria-controls="resource-advanced-filters" @click="showAdvanced = !showAdvanced">
          {{ showAdvanced ? '收起' : '高级筛选' }}
          <el-icon><component :is="showAdvanced ? 'ArrowUp' : 'ArrowDown'" /></el-icon>
        </el-button>
        <el-button :icon="RefreshLeft" @click="resetFilters">重置</el-button>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button>
      </div>

      <!-- 展开高级筛选 -->
      <el-collapse-transition>
        <div v-show="showAdvanced" id="resource-advanced-filters" class="search-advanced-row">
          <el-select v-model="query.region" placeholder="地域" clearable filterable class="search-select-md" @change="applyFilters">
            <el-option v-for="o in filters.regions" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
          <el-select v-model="query.account_id" placeholder="云账号" clearable filterable class="search-select-md" @change="applyFilters">
            <el-option v-for="a in accounts" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </div>
      </el-collapse-transition>
    </div>

    <!-- ── 统计栏 ── -->
    <div class="stats-bar">
      <div class="stats-item">
        <span class="stats-value text-neon">{{ total }}</span>
        <span class="stats-label text-muted">当前结果</span>
      </div>
      <div class="stats-divider"></div>
      <div class="stats-item">
        <span class="stats-value" style="color: var(--color-success)">{{ runningCount }}</span>
        <span class="stats-label text-muted">本页运行中</span>
      </div>
      <div class="stats-divider"></div>
      <div class="stats-item">
        <span class="stats-value" style="color: var(--text-tertiary)">{{ stoppedCount }}</span>
        <span class="stats-label text-muted">本页已停止</span>
      </div>
      <div class="stats-divider"></div>
      <div class="stats-item">
        <span class="stats-value" style="color: var(--color-danger)">{{ errorCount }}</span>
        <span class="stats-label text-muted">本页异常</span>
      </div>
      <div class="grow"></div>
      <el-select v-model="density" aria-label="表格行高" class="density-control" @change="saveDensity"><el-option label="舒适 48px" value="comfortable"/><el-option label="紧凑 40px" value="compact"/></el-select>
      <!-- 列控制 -->
      <el-popover placement="bottom-end" :width="200" trigger="click">
        <template #reference>
          <el-button size="small" :icon="Grid" plain>列显示</el-button>
        </template>
        <div class="col-toggle-list">
          <div v-for="col in toggleCols" :key="col.key" class="col-toggle-item">
            <el-checkbox v-model="col.visible" :label="col.label" size="small" />
          </div>
        </div>
      </el-popover>
      <el-button size="small" :icon="Download" plain disabled title="导出功能待开发">导出</el-button>
    </div>

    <!-- ── 资源表格 ── -->
    <el-card shadow="never">
      <el-table
        :class="{'compact-table':density === 'compact'}"
        row-key="id"
        v-loading="loading"
        :data="rows"
        stripe
        :max-height="tableMaxHeight"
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
        <el-table-column v-if="colVisible('type')" label="类型" width="110">
          <template #default="{ row }">{{ resourceTypeLabel(row.resource_type) }}</template>
        </el-table-column>
        <el-table-column label="实例名称 / ID" min-width="180">
          <template #default="{ row }">
            <div class="cell-name">{{ row.instance_name || '—' }}</div>
            <div class="mono text-muted">{{ row.instance_id }}</div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column v-if="colVisible('ip')" label="IP 地址" width="160">
          <template #default="{ row }">
            <div v-if="row.public_ip" class="mono ip-public">公 {{ row.public_ip }}</div>
            <div v-if="row.private_ip" class="mono text-muted">私 {{ row.private_ip }}</div>
            <span v-if="!row.public_ip && !row.private_ip" class="text-muted">—</span>
          </template>
        </el-table-column>
        <el-table-column v-if="colVisible('region')" prop="region" label="地域" width="110">
          <template #default="{ row }">{{ row.region || '—' }}</template>
        </el-table-column>
        <el-table-column v-if="colVisible('account')" prop="account_name" label="云账号" min-width="160" show-overflow-tooltip />
        <el-table-column prop="sync_time" label="同步时间" width="170" sortable="custom">
          <template #default="{ row }">{{ formatTime(row.sync_time) }}</template>
        </el-table-column>
        <el-table-column label="详情" width="76" fixed="right"><template #default="{ row }"><el-button link type="primary" :aria-label="`查看资源 ${row.instance_name || row.instance_id}`" @click.stop="openDetail(row)">查看</el-button></template></el-table-column>
        <template #empty><el-empty :description="loadError ? '资源读取失败' : '没有匹配的资源'"><el-button @click="loadError ? load() : resetFilters()">{{ loadError ? '重试' : '清空筛选' }}</el-button></el-empty></template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          :total="total"
          :page-sizes="[20, 50, 100, 200]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="load"
          @size-change="onSizeChange"
        />
      </div>
    </el-card>

    <!-- ── 资源详情 Drawer (Tabs 化) ── -->
    <el-drawer v-model="detailVisible" title="资源详情" size="580px" destroy-on-close>
      <div v-loading="detailLoading" class="detail-wrap">
        <el-alert v-if="detailError" :title="detailError" type="error" :closable="false" show-icon />
        <template v-if="detail">
          <!-- 顶部: 名称+状态 -->
          <div class="detail-header">
            <div class="detail-title-group">
              <el-tag :type="CLOUD_TAG_TYPE[detail.cloud_type] || 'info'" effect="light" size="small">
                {{ cloudLabel(detail.cloud_type) }}
              </el-tag>
              <span class="detail-name">{{ detail.instance_name || detail.instance_id }}</span>
            </div>
            <StatusTag :status="detail.status" />
          </div>

          <el-tabs v-model="detailTab" class="detail-tabs">
            <!-- Tab 1: 基础信息 -->
            <el-tab-pane label="基础信息" name="basic">
              <el-descriptions :column="1" border size="small" class="desc-table">
                <el-descriptions-item label="资源类型">{{ resourceTypeLabel(detail.resource_type) }}</el-descriptions-item>
                <el-descriptions-item label="实例名称">{{ detail.instance_name || '—' }}</el-descriptions-item>
                <el-descriptions-item label="实例 ID">
                  <span class="mono">{{ detail.instance_id }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="状态">
                  <StatusTag :status="detail.status" />
                </el-descriptions-item>
                <el-descriptions-item label="地域 / 可用区">
                  {{ detail.region || '—' }}<span v-if="detail.zone"> / {{ detail.zone }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="云账号">{{ detail.account_name || '—' }}</el-descriptions-item>
                <el-descriptions-item label="创建时间">{{ formatTime(detail.created_time) }}</el-descriptions-item>
                <el-descriptions-item label="同步时间">{{ formatTime(detail.sync_time) }}</el-descriptions-item>
              </el-descriptions>
            </el-tab-pane>

            <!-- Tab 2: 网络信息 -->
            <el-tab-pane label="网络信息" name="network">
              <el-descriptions :column="1" border size="small" class="desc-table">
                <el-descriptions-item label="公网 IP">
                  <span class="mono ip-public">{{ detail.public_ip || '—' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="私网 IP">
                  <span class="mono">{{ detail.private_ip || '—' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="地域">{{ detail.region || '—' }}</el-descriptions-item>
                <el-descriptions-item label="可用区">{{ detail.zone || '—' }}</el-descriptions-item>
              </el-descriptions>

              <!-- 资源关系拓扑占位 -->
              <div class="topo-section">
                <div class="topo-title text-muted">资源关系拓扑 <el-tag size="small" type="info" effect="plain">规划中</el-tag></div>
                <div class="topo-placeholder">
                  <div class="topo-node topo-slb">
                    <el-icon><Connection /></el-icon>
                    <span>SLB</span>
                  </div>
                  <div class="topo-arrow">↓</div>
                  <div class="topo-node topo-ecs active">
                    <el-icon><Monitor /></el-icon>
                    <span>{{ resourceTypeLabel(detail.resource_type) }}</span>
                  </div>
                  <div class="topo-arrow">↓</div>
                  <div class="topo-siblings">
                    <div class="topo-node topo-redis">
                      <el-icon><DataLine /></el-icon>
                      <span>Redis</span>
                    </div>
                    <div class="topo-node topo-rds">
                      <el-icon><Coin /></el-icon>
                      <span>RDS</span>
                    </div>
                  </div>
                  <div class="topo-hint text-muted">关系数据待接入</div>
                </div>
              </div>
            </el-tab-pane>

            <!-- Tab 3: 标签信息 -->
            <el-tab-pane label="标签信息" name="tags">
              <div v-if="hasTags" class="tags-list">
                <div v-for="(v, k) in detail.tags" :key="k" class="tag-row">
                  <span class="tag-key mono">{{ k }}</span>
                  <span class="tag-sep text-muted">=</span>
                  <span class="tag-val">{{ v || '(空)' }}</span>
                </div>
              </div>
              <el-empty v-else description="该资源无标签" :image-size="60" />
            </el-tab-pane>

            <!-- Tab 4: 原始 JSON -->
            <el-tab-pane label="原始 JSON" name="raw">
              <pre class="raw-json">{{ prettyRaw }}</pre>
            </el-tab-pane>
          </el-tabs>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, shallowRef } from 'vue'
import { Download, Grid, RefreshLeft, Search } from '@element-plus/icons-vue'
import { Coin, Connection, DataLine, Monitor } from '@element-plus/icons-vue'
import * as resourcesApi from '@/api/resources'
import * as accountsApi from '@/api/accounts'
import {
  CLOUD_TAG_TYPE,
  cloudLabel,
  resourceStatusLabel,
  resourceTypeLabel,
} from '@/constants'
import { formatTime } from '@/utils/format'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'

// ── State ──────────────────────────────────────────────────────────────────
const loading = ref(false)
const loadError = ref('')
const observedAt = ref(null)
const density = ref('comfortable')
try {density.value = localStorage.getItem('ich-resource-density') === 'compact' ? 'compact' : 'comfortable'} catch {}
function saveDensity(){try{localStorage.setItem('ich-resource-density',density.value)}catch{}}
let requestVersion = 0
const rows = shallowRef([])      // read-only display data — shallow avoids deep tracking
const total = ref(0)
const accounts = shallowRef([])
const filters = reactive({ cloud_types: [], resource_types: [], statuses: [], regions: [] })
const showAdvanced = ref(false)

const query = reactive({
  page: 1,
  page_size: 20,
  keyword: '',
  cloud_type: null,
  resource_type: null,
  region: null,
  status: null,
  account_id: null,
  sort_by: 'sync_time',
  order: 'desc',
})

// 列显示控制
const toggleCols = reactive([
  { key: 'type',    label: '资源类型', visible: true },
  { key: 'ip',      label: 'IP 地址',  visible: true },
  { key: 'region',  label: '地域',     visible: true },
  { key: 'account', label: '云账号',   visible: true },
])
const colVisible = (key) => toggleCols.find((c) => c.key === key)?.visible ?? true

// 表格固定最大高度
const tableMaxHeight = 600

// ── 统计栏计算 ────────────────────────────────────────────────────────────
const runningCount = computed(() =>
  rows.value.filter((r) => r.status === 'Running' || r.status === 'Available').length,
)
const stoppedCount = computed(() => rows.value.filter((r) => r.status === 'Stopped').length)
const errorCount = computed(() => rows.value.filter((r) => ['Error','Failed','error','failed'].includes(r.status)).length)

// ── Params ────────────────────────────────────────────────────────────────
function buildParams() {
  const params = {}
  for (const [k, v] of Object.entries(query)) {
    if (v !== null && v !== '' && v !== undefined) params[k] = v
  }
  return params
}

// ── Load ──────────────────────────────────────────────────────────────────
async function load() {
  const version = ++requestVersion
  loading.value = true
  loadError.value = ''
  try {
    const data = await resourcesApi.listResources(buildParams())
    if(version !== requestVersion)return
    observedAt.value = new Date().toISOString()
    rows.value = data.items || []
    total.value = data.total || 0
  } catch {
    if(version === requestVersion){rows.value=[];total.value=0;loadError.value='资源读取失败，当前筛选结果未知。请重试。'}
  } finally {
    if(version === requestVersion)loading.value = false
  }
}

function applyFilters() {
  query.page = 1
  load()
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
  load()
}

function onSizeChange() {
  query.page = 1
  load()
}

function onSortChange({ prop, order }) {
  query.sort_by = prop || 'sync_time'
  query.order = order === 'ascending' ? 'asc' : 'desc'
  load()
}

// ── 详情 Drawer ────────────────────────────────────────────────────────────
const detailVisible = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const detail = ref(null)
const detailTab = ref('basic')

const hasTags = computed(() => detail.value?.tags && Object.keys(detail.value.tags).length > 0)
const prettyRaw = computed(() =>
  detail.value?.raw_data ? JSON.stringify(detail.value.raw_data, null, 2) : '（无原始数据）',
)

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  detailError.value = ''
  detailTab.value = 'basic'
  try {
    detail.value = await resourcesApi.getResource(row.id)
  } catch {
    detailError.value = '资源详情读取失败，请关闭后重试。'
  } finally {
    detailLoading.value = false
  }
}

// ── Init ──────────────────────────────────────────────────────────────────
async function init() {
  const [f, accs] = await Promise.allSettled([
    resourcesApi.fetchFilters(),
    accountsApi.listAccounts(),
  ])
  if (f.status === 'fulfilled') Object.assign(filters, f.value || {})
  accounts.value = accs.status === 'fulfilled' ? (accs.value || []) : []
  await load()
}

onMounted(init)
</script>

<style scoped>
/* ── 搜索面板 ── */
.search-panel {
  background: var(--panel);
  border: 1px solid var(--panel-border);
  border-radius: var(--radius);
  padding: 14px 16px;
  margin-bottom: 12px;
  backdrop-filter: blur(14px);
}
.search-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.search-keyword { width: 220px; }
.search-select-sm { width: 130px; }
.search-select-xs { width: 110px; }
.search-select-md { width: 160px; }
.toggle-advanced {
  color: var(--txt-muted);
  font-size: 13px;
}
.search-advanced-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--panel-border);
}

/* ── 统计栏 ── */
.stats-bar {
  display: flex;
  align-items: center;
  gap: 0;
  background: var(--panel);
  border: 1px solid var(--panel-border);
  border-radius: var(--radius);
  padding: 10px 16px;
  margin-bottom: 12px;
  backdrop-filter: blur(14px);
}
.stats-item {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 0 16px;
}
.stats-item:first-child { padding-left: 0; }
.stats-value { font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; }
.stats-label { font-size: 12px; }
.stats-divider {
  width: 1px;
  height: 20px;
  background: var(--panel-border);
  flex-shrink: 0;
}
.col-toggle-list { display: flex; flex-direction: column; gap: 6px; }
.col-toggle-item { padding: 2px 0; }

/* ── 表格 ── */
.filter-card { margin-bottom: 12px; }
.cell-name { font-weight: 500; color: var(--txt); }
.ip-public { color: var(--color-warning); }
.pager { display: flex; justify-content: flex-end; margin-top: 16px; }
:deep(.el-table__row) { cursor: pointer; }

/* ── 详情 Drawer ── */
.detail-wrap { padding: 0 4px; }
.detail-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--panel-border);
}
.detail-title-group { display: flex; align-items: center; gap: 10px; }
.detail-name { font-size: 16px; font-weight: 600; color: var(--txt-strong); }
.detail-tabs :deep(.el-tabs__header) { margin-bottom: 16px; }
.desc-table :deep(.el-descriptions__label) {
  width: 110px;
  color: var(--txt-muted);
  font-size: 13px;
}
.desc-table :deep(.el-descriptions__content) { font-size: 13px; }

/* 标签信息 */
.tags-list { display: flex; flex-direction: column; gap: 8px; }
.tag-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(120, 160, 255, 0.05);
  border: 1px solid var(--panel-border);
  font-size: 13px;
}
.tag-key { color: var(--color-primary-light); flex-shrink: 0; }
.tag-sep { flex-shrink: 0; }
.tag-val { color: var(--txt); word-break: break-all; }

/* 原始 JSON */
.raw-json {
  background: rgba(0, 0, 0, 0.3);
  color: #d4d4d4;
  padding: 14px;
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.55;
  max-height: 400px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  border: 1px solid var(--panel-border);
}

/* 资源关系拓扑占位 */
.topo-section { margin-top: 20px; }
.topo-title {
  font-size: 13px;
  margin-bottom: 14px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.topo-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 20px;
  border: 1px dashed var(--panel-border);
  border-radius: 8px;
  background: rgba(120, 160, 255, 0.03);
}
.topo-node {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 10px 20px;
  border-radius: 8px;
  border: 1px solid var(--panel-border);
  background: rgba(20, 28, 48, 0.6);
  font-size: 12px;
  color: var(--txt-muted);
  min-width: 80px;
  transition: border-color 0.2s;
}
.topo-node.active {
  border-color: rgba(89, 164, 255, 0.5);
  color: var(--color-primary-light);
  background: rgba(77, 203, 255, 0.08);
  box-shadow: 0 0 12px rgba(77, 203, 255, 0.14);
}
.topo-slb  { border-color: rgba(124, 92, 255, 0.4); color: #7c5cff; }
.topo-redis { border-color: rgba(255, 77, 79, 0.35); color: #ff5c8a; }
.topo-rds  { border-color: rgba(245, 176, 65, 0.35); color: var(--color-warning); }
.topo-arrow { color: var(--txt-muted); font-size: 16px; }
.topo-siblings { display: flex; gap: 16px; }
.topo-hint { font-size: 11px; margin-top: 8px; }

@media (max-width: 768px) {
  .search-keyword { width: 100%; }
  .search-select-sm, .search-select-xs { width: calc(50% - 5px); }
  .stats-bar { flex-wrap: wrap; }
}

.resource-observed{font-size:13px;color:var(--text-secondary)}.density-control{width:128px}.compact-table{--table-row-height:40px}.stats-bar{flex-wrap:wrap;gap:12px}.resource-workspace{min-width:0}.search-panel{backdrop-filter:none;margin-bottom:0}
@media(max-width:640px){.search-keyword{width:100%}.stats-divider{display:none}.stats-bar>.grow{display:none}.search-select-sm,.search-select-xs{flex:1;min-width:100px}.pager{overflow:auto}.resource-workspace :deep(.el-drawer){width:min(580px,100vw)!important}}
</style>
