<template>
  <ListWorkbench :title="title" description="仅展示运行中和可用的云资源，按类型定位实例并追踪配置漂移。" :icon="String(route.meta.icon || 'Cloudy')" :total="total" :count="rows.length" :loading="loading" :error="error" :observed-at="observedAt" note="当前范围：运行中 / 可用。生命周期操作提交后，可在异步任务中心追踪结果。" @refresh="refreshView">
    <template #actions><el-button :icon="Grid" @click="catalogVisible = true">资源类型目录</el-button><el-button :icon="Search" :loading="driftLoading" @click="scanDrift">漂移检查</el-button></template>
    <template #filters>
      <el-alert v-if="filterError" :title="filterError" type="warning" :closable="false" show-icon class="filter-error" />
        <el-input v-model="query.keyword" aria-label="搜索云资源" clearable placeholder="搜索名称 / 实例ID / IP" class="list-filter-search" @keyup.enter="applyFilters" />
        <el-select v-model="query.cloud_type" aria-label="云资源厂商" clearable placeholder="云厂商" class="filter">
          <el-option v-for="cloud in cloudTypes" :key="cloud.value" :label="cloud.label" :value="cloud.value" />
        </el-select>
        <el-select v-if="!fixedType" v-model="query.resource_type" aria-label="云资源类型" filterable clearable placeholder="资源类型" class="filter">
          <el-option v-for="type in resourceTypes" :key="type.value" :label="type.label" :value="type.value" />
        </el-select>
        <el-input v-model="query.region" aria-label="云资源地域" clearable placeholder="Region" class="filter" @keyup.enter="applyFilters" />
        <el-select v-model="query.status" aria-label="云资源状态" clearable placeholder="运行中 / 可用" class="filter">
          <el-option label="运行中" value="Running" />
          <el-option label="可用" value="Available" />
        </el-select>
        <el-select v-model="query.drift_status" aria-label="资源漂移状态" clearable placeholder="漂移事实" class="filter">
          <el-option label="配置一致" value="matched" />
          <el-option label="存在漂移" value="drifted" />
          <el-option label="探测不可用" value="unavailable" />
        </el-select>
        <div class="list-filter-actions"><el-button @click="resetFilters">重置</el-button><el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button></div>
    </template>

      <el-table class="list-data-table" scrollbar-always-on
        v-loading="loading"
        :data="rows"
        :max-height="560"
        row-key="id"
        empty-text="当前范围内暂无运行中或可用的资源"
        @selection-change="selected = $event"
      >
        <el-table-column v-if="canBatch" type="selection" width="44" />
        <el-table-column v-bind="listColumns.name" class-name="list-pinned-identity" label-class-name="list-pinned-identity" prop="instance_name" label="名称"><template #default="{row}"><el-button link type="primary" @click="openDetail(row)">{{ row.instance_name || row.instance_id || `资源 #${row.id}` }}</el-button></template></el-table-column>
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.key" prop="instance_id" label="实例ID" />
        <el-table-column prop="cloud_type" label="云厂商" width="110" />
        <el-table-column prop="resource_type" label="类型" min-width="160" show-overflow-tooltip><template #default="{ row }">{{ typeLabel(row.resource_type) }}</template></el-table-column>
        <el-table-column v-bind="listColumns.location" prop="region" label="Region" />
        <el-table-column prop="drift_status" label="漂移事实" width="120">
          <template #default="{ row }">
            <el-tag v-if="row.drift_status" :type="driftType(row.drift_status)">{{ driftLabel(row.drift_status) }}</el-tag>
            <span v-else class="muted">未检查</span>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.location" :label="secondaryColumn.label">
          <template #default="{ row }">{{ secondaryValue(row) }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.location" :label="extraColumn.label">
          <template #default="{ row }">{{ extraValue(row) }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="sync_time" label="同步时间" />
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <ResourceActionDropdown
              :resource="row"
              @detail="openDetail"
              @start="(r) => runAction(r, 'start')"
              @stop="(r) => runAction(r, 'stop')"
              @restart="(r) => runAction(r, 'restart')"
              @reconcile="reconcile"
              @ssh="openTerminal"
              @rdp="openTerminal"
              @tags="openTags"
            />
          </template>
        </el-table-column>
        <template #empty><ListEmptyState :loading="loading" :error="error" :filtered="hasFilters" title="当前范围内暂无运行中或可用的资源" description="资源同步后，状态为运行中或可用的资源会显示在这里。" @retry="loadData" @reset="resetFilters" /></template>
      </el-table>
      <template #footer>
        <div v-if="canBatch" class="batch-actions">
          <el-button :disabled="!selected.length || loading || !!error" @click="runBatch('start')">批量启动</el-button>
          <el-button :disabled="!selected.length || loading || !!error" @click="runBatch('stop')">批量停止</el-button>
          <el-button :disabled="!selected.length || loading || !!error" @click="runBatch('restart')">批量重启</el-button>
        </div>
        <ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" />
      </template>
    <template #overlays>
    <el-drawer v-model="detailVisible" size="min(760px, 100vw)" title="资源详情">
      <el-alert v-if="detailError" :title="detailError" type="warning" :closable="false" show-icon />
      <el-skeleton v-if="detailLoading" :rows="6" animated />
      <el-descriptions v-if="detail && !detailLoading" :column="1" border>
        <el-descriptions-item label="资产档案"><AssetReference :resource-id="detail.id" /></el-descriptions-item>
        <el-descriptions-item label="名称">{{ detail.instance_name || '-' }}</el-descriptions-item>
        <el-descriptions-item label="实例 ID"><RecordIdentifier :value="detail.instance_id" label="实例 ID" /></el-descriptions-item>
        <el-descriptions-item label="云厂商">{{ detail.cloud_type }}</el-descriptions-item>
        <el-descriptions-item label="类型">{{ detail.resource_type }}</el-descriptions-item>
        <el-descriptions-item label="Region">{{ detail.region || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Zone">{{ detail.zone || '-' }}</el-descriptions-item>
        <el-descriptions-item label="内网IP">{{ detail.private_ip || '-' }}</el-descriptions-item>
        <el-descriptions-item label="公网IP">{{ detail.public_ip || '-' }}</el-descriptions-item>
      </el-descriptions>
      <details v-if="detail && !detailLoading" class="raw-details"><summary>查看原始资源数据</summary><pre class="json-view">{{ JSON.stringify(detail.raw_data || {}, null, 2) }}</pre></details>
    </el-drawer>

    <el-drawer v-model="driftVisible" size="min(860px, 100vw)" title="资源漂移检查">
      <el-alert v-if="driftError" :title="driftError" type="warning" :closable="false" show-icon />
      <div class="drift-summary" v-if="drift">
        <el-tag type="info">扫描 {{ drift.scanned }}</el-tag>
        <el-tag type="danger">漂移 {{ drift.drifted }}</el-tag>
        <el-tag type="success">一致 {{ drift.matched }}</el-tag>
        <el-tag type="warning">不可用 {{ drift.unavailable || 0 }}</el-tag>
        <span class="drift-observed">观测时间 {{ drift.observed_at || '-' }}</span>
      </div>
      <el-table v-loading="driftLoading" :data="drift?.items || []" :empty-text="driftError ? '漂移结果暂不可用' : '暂无漂移结果'">
        <el-table-column prop="instance_id" label="实例ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="resource_type" label="类型" min-width="160" show-overflow-tooltip><template #default="{ row }">{{ typeLabel(row.resource_type) }}</template></el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="driftType(row.status)">{{ driftLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="drift_count" label="差异" width="100" />
        <el-table-column label="详情" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">
            <code>{{ JSON.stringify(row.details || {}) }}</code>
          </template>
        </el-table-column>
      </el-table>
    </el-drawer>
    </template>
    <ResourceTypeCatalog v-model="catalogVisible" :cloud-types="cloudTypes" :initial-cloud="query.cloud_type" @select="selectCatalogType" />
  </ListWorkbench>
</template>

<script setup>
import { listColumns } from '@/components/common/listColumns'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Grid } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'
import ResourceTypeCatalog from '@/components/cloud/ResourceTypeCatalog.vue'
import { fetchFilters } from '@/api/resources'
import ResourceActionDropdown from '@/components/ResourceActionDropdown.vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import RecordIdentifier from '@/components/common/RecordIdentifier.vue'
import AssetReference from '@/components/common/AssetReference.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { useListQuery } from '@/composables/useListQuery'
import { usePermission } from '@/composables/usePermission'

const { can } = usePermission()
const canBatch = computed(() => can('cloud_resource:batch'))

const route = useRoute()
const router = useRouter()
const selected = ref([])
const detail = ref(null)
const detailVisible = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
let detailVersion = 0
const drift = ref(null)
const driftVisible = ref(false)
const driftLoading = ref(false)
const driftError = ref('')
const filterError = ref('')
const cloudTypes = ref([])
const resourceTypes = ref([])
const catalogVisible = ref(false)
const typeLabel = code => resourceTypes.value.find(item => item.value === code)?.label || code
function selectCatalogType(item) {
  catalogVisible.value = false
  router.push({path:'/cloud-resource-center/resources',query:{cloud_type:item.cloud_type,account_id:item.account_id,resource_type:item.resource_type}})
}

const title = computed(() => route.meta.title || '云资源')
const fixedType = computed(() => route.meta.resourceType || '')

const secondaryColumn = computed(() => {
  if (fixedType.value === 'DISK') return { label: '挂载实例' }
  if (fixedType.value === 'SNAPSHOT') return { label: '源云盘' }
  if (fixedType.value === 'IMAGE') return { label: '系统/平台' }
  return { label: '内网IP' }
})
const extraColumn = computed(() => {
  if (fixedType.value === 'DISK') return { label: '容量/类型' }
  if (fixedType.value === 'SNAPSHOT') return { label: '进度/容量' }
  if (fixedType.value === 'IMAGE') return { label: '镜像类型' }
  return { label: '公网IP' }
})

const { query, rows, total, loading, error, observedAt, loadData, applyFilters, resetFilters, changePage, changePageSize } = useListQuery(
  params => api.listResources({ ...params, operational_only: true, resource_type: fixedType.value || params.resource_type }), {
  page: 1,
  page_size: 20,
  keyword: '',
  cloud_type: '',
  resource_type: '',
  account_id: '',
  region: '',
  status: '',
  inventory_state: 'active',
  drift_status: '',
})
const hasFilters = computed(() => !!(query.keyword || query.cloud_type || query.region || query.status || query.drift_status || (!fixedType.value && query.resource_type)))
watch(rows, () => { selected.value = [] })

function driftType(status) {
  if (status === 'drifted') return 'danger'
  if (status === 'matched') return 'success'
  return 'warning'
}

function driftLabel(status) {
  return { drifted: '存在漂移', matched: '配置一致', unavailable: '探测不可用' }[status] || status
}

function secondaryValue(row) {
  if (['DISK', 'SNAPSHOT', 'IMAGE'].includes(row.resource_type)) {
    return row.private_ip || '-'
  }
  return row.private_ip || '-'
}

function extraValue(row) {
  const raw = row.resource_summary || {}
  if (row.resource_type === 'DISK') {
    const size = raw.size_gb
    const type = raw.category
    return [size ? `${size}GB` : '', type || ''].filter(Boolean).join(' / ') || '-'
  }
  if (row.resource_type === 'SNAPSHOT') {
    const progress = raw.progress
    const size = raw.size_gb
    return [progress ? `${progress}` : '', size ? `${size}GB` : ''].filter(Boolean).join(' / ') || '-'
  }
  if (row.resource_type === 'IMAGE') {
    return raw.image_type || raw.architecture || '-'
  }
  return row.public_ip || '-'
}

async function loadCloudTypes() {
  filterError.value = ''
  try {
    const filters = await fetchFilters()
    cloudTypes.value = filters?.cloud_types || []
    resourceTypes.value = filters?.resource_types || []
  } catch {
    cloudTypes.value = []
    resourceTypes.value = []
    filterError.value = '云厂商与类型选项读取失败，可刷新后重试。'
  }
}

async function refreshView() {
  await Promise.all([loadCloudTypes(), loadData()])
}

async function openDetail(row) {
  const version = ++detailVersion
  detail.value = null
  detailError.value = ''
  detailLoading.value = true
  detailVisible.value = true
  try { const result = await api.getResource(row.id); if(version === detailVersion) detail.value = result }
  catch { if(version === detailVersion) detailError.value = '资源详情读取失败，请关闭后重试。' }
  finally { if(version === detailVersion) detailLoading.value = false }
}

async function scanDrift() {
  if(driftLoading.value)return
  driftLoading.value = true
  driftError.value = ''
  drift.value = null
  driftVisible.value = true
  try { drift.value = await api.listDrift({ page:1, page_size:100, cloud_type:query.cloud_type || undefined, resource_type:fixedType.value || undefined }) }
  catch { driftError.value = '漂移检查读取失败，当前配置是否一致尚不能判断。' }
  finally { driftLoading.value = false }
}

async function reconcile(row) {
  const result = await api.reconcileResource(row.id)
  ElMessage[result.status === 'drifted' ? 'warning' : 'success'](`对账完成：${result.drift_count} 项差异`)
}

const ACTION_LABELS = { start: '启动', stop: '停止', restart: '重启' }

async function runAction(row, action) {
  const label = ACTION_LABELS[action] || action
  await ElMessageBox.confirm(
    `确认${label}实例 ${row.instance_name || row.instance_id}？操作将异步提交至任务中心执行。`,
    `${label}确认`,
    { type: 'warning', confirmButtonText: `确认${label}`, cancelButtonText: '取消' },
  )
  const task = await api.lifecycle(row.id, { action })
  ElMessage.success(`任务已提交：${task.task_no}（状态：${task.status}）`)
  loadData()
}

// SSH / RDP：跳转运维终端页，带上实例检索信息
function openTerminal(row) {
  router.push({
    name: 'OpsSshTerminal',
    query: { instance_id: row.instance_id, keyword: row.instance_name || row.instance_id },
  })
}

// 管理标签：跳转标签管理页并按实例检索
function openTags(row) {
  router.push({ name: 'CloudTags', query: { keyword: row.instance_name || row.instance_id } })
}

async function runBatch(action) {
  const ecsRows = selected.value.filter((row) => row.resource_type === 'ECS')
  if (!ecsRows.length) {
    ElMessage.warning('当前选择中没有可执行生命周期操作的 ECS/CVM 资源')
    return
  }
  await ElMessageBox.confirm(`确认对 ${ecsRows.length} 台 ECS/CVM 执行 ${action}？`, '批量操作', { type: 'warning' })
  const tasks = await api.batchLifecycle({ action, resource_ids: ecsRows.map((row) => row.id) })
  ElMessage.success(`已创建 ${tasks.length} 个任务`)
  loadData()
}

function applyRouteQuery() {
  query.keyword = String(route.query.keyword || '')
  query.cloud_type = String(route.query.cloud_type || '')
  query.account_id = String(route.query.account_id || '')
  query.resource_type = fixedType.value || String(route.query.resource_type || '')
  query.region = String(route.query.region || '')
  const requestedStatus = String(route.query.status || '').toLowerCase()
  query.status = { running: 'Running', available: 'Available' }[requestedStatus] || ''
  query.inventory_state = 'active'
  query.drift_status = String(route.query.drift_status || '')
  query.page = Number(route.query.page || 1)
}

watch(() => route.fullPath, () => {
  applyRouteQuery()
  query.page = 1
  refreshView()
})

onMounted(() => {
  applyRouteQuery()
  refreshView()
})
</script>

<style scoped>
.json-view{margin-top:12px;max-height:55dvh;overflow:auto;padding:14px;border:1px solid var(--border-color);border-radius:var(--radius-sm);background:var(--bg-input);color:var(--text-secondary);font:12px/1.7 var(--font-mono);white-space:pre-wrap;overflow-wrap:anywhere}
.drift-summary{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-bottom:14px}.drift-observed,.muted{color:var(--text-tertiary);font-size:12px}.raw-details{margin-top:20px}.raw-details summary{color:var(--color-primary-light);cursor:pointer;font-size:13px}.filter-error{flex-basis:100%}code{color:var(--color-primary-light);white-space:nowrap}
</style>
