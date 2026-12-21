<template>
  <div class="monitoring-page ui-workbench">
    <PageHeader :title="&quot;告警中心&quot;" :description="&quot;展示从 Prometheus 或 AlertManager 同步的真实告警事件&quot;" icon="Monitor" accent="var(--color-primary)" />
    <ListFilterBar>
        <el-input class="list-filter-search" v-model="keyword" clearable aria-label="搜索告警名称或摘要" placeholder="搜索告警名称或摘要" :prefix-icon="Search" @keyup.enter="submitSearch" @clear="submitSearch" />
        <el-select :model-value="status" clearable aria-label="状态" placeholder="状态" @change="setFilter('status', $event)">
          <el-option label="全部活动告警" value="firing,active" />
          <el-option label="firing" value="firing" />
          <el-option label="active" value="active" />
          <el-option label="acknowledged" value="acknowledged" />
          <el-option label="resolved" value="resolved" />
          <el-option label="closed" value="closed" />
        </el-select>
        <el-select :model-value="severity" clearable aria-label="等级" placeholder="等级" @change="setFilter('severity', $event)">
          <el-option label="全部严重等级（critical / fatal）" value="critical,fatal" />
          <el-option label="critical" value="critical" />
          <el-option label="fatal" value="fatal" />
          <el-option label="warning" value="warning" />
          <el-option label="info" value="info" />
        </el-select>
        <template #actions>
          <el-button :icon="Refresh" type="primary" @click="submitSearch">查询 / 刷新</el-button>
        </template>

    </ListFilterBar>
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <div v-if="canManage" class="bulk">
        <el-button :disabled="!selected.length || !!bulkBusy || pageQueryState.loading" @click="runAction('ack')">确认</el-button>
        <el-button :disabled="!selected.length || !!bulkBusy || pageQueryState.loading" @click="runAction('recover')">恢复</el-button>
        <el-button :disabled="!selected.length || !!bulkBusy || pageQueryState.loading" type="danger" plain @click="runAction('close')">关闭</el-button>
      </div>
      <el-table class="list-data-table" row-key="id" v-loading="pageQueryState.loading" :data="rows" empty-text="暂无告警" @selection-change="selected = $event">
        <el-table-column v-if="canManage" type="selection" width="48" />
        <el-table-column v-bind="listColumns.name" class-name="list-pinned-identity" label-class-name="list-pinned-identity" prop="name" label="告警名称"><template #default="{row}"><el-button link type="primary" @click="inspectAlert(row)">{{ row.name || `告警 #${row.id}` }}</el-button></template></el-table-column>
        <el-table-column v-bind="listColumns.status" prop="severity" label="等级">
          <template #default="{ row }">
            <el-tag :type="severityType(row.severity)">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column prop="source" label="来源" width="120" />
        <el-table-column prop="summary" label="摘要" min-width="160" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.date" prop="starts_at" label="开始时间" />
        <el-table-column v-bind="listColumns.date" prop="ends_at" label="恢复时间" />
        <template #empty>
          <ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :filtered="filtered" title="暂无告警" @retry="pageQueryState.retry" @reset="resetFilters" />
        </template>
      </el-table>
      <template #footer>
        <ListPagination v-if="total !== null" :page="page" :page-size="pageSize" :total="total" :page-sizes="pageSizes" show-total @page-change="changePage" @size-change="changeSize" />
      </template>
    </DataTableCard>
    <RecordDrawer v-model="detailOpen" title="告警详情" :record="detail" identity="name" :fields="evidenceFields">
      <section v-if="detail" aria-label="事件指纹"><h3>事件指纹</h3><RecordIdentifier :value="detail.fingerprint" label="事件指纹" /></section>
      <p v-if="detail">CMDB 档案：<AssetReference :resource-id="detail.resource_id" /></p>
      <nav v-if="relatedLinks.length" aria-label="关联对象" class="related-links">
        <router-link v-for="link in relatedLinks" :key="link.to.name" :to="link.to">{{ link.label }}</router-link>
      </nav>
    </RecordDrawer>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ElMessage } from 'element-plus'
import { useBusyAction } from '@/composables/useBusyAction'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePermission } from '@/composables/usePermission'
import { useAuthStore } from '@/stores/auth'
import { Refresh, Search } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import RecordDrawer from '@/components/common/RecordDrawer.vue'
import RecordIdentifier from '@/components/common/RecordIdentifier.vue'
import AssetReference from '@/components/common/AssetReference.vue'
const pageQueryState = usePageQuery()
const {busy:bulkBusy,run:runBulk}=useBusyAction()


const detailOpen = ref(false), detail = ref(null)
const { can } = usePermission()
const auth = useAuthStore()
const canManage = computed(() => can('alert:manage'))
const relatedLinks = computed(() => {
  const {application_id: app, cluster_id: cluster} = detail.value || {}
  const links = []
  if (Number.isSafeInteger(app) && app > 0 && can('app:read')) {
    links.push({label: `应用 #${app} 的环境`, to: {name:'Environments', query:{app_id:String(app)}}})
  }
  if (Number.isSafeInteger(cluster) && cluster > 0 && can('k8s:read')) {
    links.push({label: `集群 #${cluster} 的事件`, to: {name:'K8sEvents', query:{cluster_id:String(cluster)}}})
  }
  return links
})
const evidenceFields = [
  {key:'id', label:'告警 ID'}, {key:'severity', label:'等级'}, {key:'source', label:'来源'},
  {key:'summary', label:'摘要'}, {key:'description', label:'说明'},
  {key:'starts_at', label:'开始时间', time:true}, {key:'acknowledged_at', label:'确认时间', time:true},
  {key:'acknowledged_by', label:'确认人 ID'}, {key:'ends_at', label:'恢复时间', time:true}, {key:'closed_at', label:'关闭时间', time:true},
  {key:'resource_id', label:'关联资源 ID'}, {key:'application_id', label:'受影响应用 ID'}, {key:'cluster_id', label:'关联集群 ID'},
]
function inspectAlert(row) {
  detail.value = Object.fromEntries(['name','status','fingerprint', ...evidenceFields.map(f => f.key)].map(key => [key, row[key]]))
  detailOpen.value = true
}
const rows = ref([])
const selected = ref([])
const total = ref(null)
const pageSizes = [20, 50, 100, 200]
const keyword = ref('')
const route = useRoute()
const router = useRouter()
const status = computed(() => stringParam(route.query.status))
const severity = computed(() => stringParam(route.query.severity))
const appliedKeyword = computed(() => stringParam(route.query.keyword))
const page = computed(() => positiveInt(route.query.page) || 1)
const pageSize = computed(() => {
  const size = positiveInt(route.query.page_size)
  return pageSizes.includes(size) ? size : pageSizes[0]
})
const filtered = computed(() => Boolean(appliedKeyword.value || status.value || severity.value))

function stringParam(value) {
  return typeof value === 'string' ? value : ''
}

function positiveInt(value) {
  if (typeof value !== 'string' || !/^[1-9]\d*$/.test(value)) return null
  const number = Number(value)
  return Number.isSafeInteger(number) ? number : null
}

function replaceQuery(changes) {
  return router.replace({ path: route.path, query: { ...route.query, ...changes }, hash: route.hash })
}

function setFilter(key, value) {
  return replaceQuery({ [key]: value || undefined, page: undefined })
}

function submitSearch() {
  const term = keyword.value.trim()
  return term === appliedKeyword.value ? loadData() : setFilter('keyword', term)
}

function resetFilters() {
  keyword.value = ''
  return replaceQuery({ keyword: undefined, status: undefined, severity: undefined, page: undefined })
}

function changePage(value) {
  if (value !== page.value) return replaceQuery({ page: value === 1 ? undefined : String(value) })
}

function changeSize(value) {
  if (value !== pageSize.value) return replaceQuery({ page_size: String(value), page: undefined })
}

function severityType(value) {
  return ['critical', 'fatal'].includes(value) ? 'danger' : value === 'warning' ? 'warning' : 'info'
}

async function loadData() {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
    selected.value = []; rows.value = []; total.value = null; detailOpen.value = false; detail.value = null
    const data = await api.listAlerts({
      page: page.value,
      page_size: pageSize.value,
      keyword: appliedKeyword.value || undefined,
      status: status.value || undefined,
      severity: severity.value || undefined,
    })
    if (!_isCurrentQuery()) return
    if (!Array.isArray(data?.items) || !Number.isSafeInteger(data.total) || data.total < 0) throw new Error('Invalid alert page')
    const lastPage = Math.max(1, Math.ceil(data.total / pageSize.value))
    if (page.value > lastPage) return changePage(lastPage)
    rows.value = data.items
    total.value = data.total
  })
}

async function runAction(action) {
 if (!canManage.value || pageQueryState.loading || pageQueryState.error) return
 return runBulk(action,async()=>{
  const ids=selected.value.map(item=>item.id)
  if(!ids.length)return
  const operation={ack:api.ackAlerts,recover:api.recoverAlerts,close:api.closeAlerts}[action]
  if(!operation)return
  await operation(ids)
  ElMessage.success('操作完成')
  selected.value=[]
  await loadData()
 })
}

watch([() => route.name, status, severity, appliedKeyword, page, pageSize,
  () => auth.user?.id, () => auth.user?.role, () => auth.user?.permissions?.join(',')], () => {
  keyword.value = appliedKeyword.value
  if (route.name === 'MonitoringAlerts') loadData()
}, { immediate: true })
</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 10px; }
.actions .el-input { width: 260px; }
.actions .el-select { width: 140px; }
.bulk { display: flex; gap: 10px; margin-bottom: 12px; }
.related-links { display: flex; flex-wrap: wrap; gap: 12px; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
@media (max-width: 760px) {
  .page-head, .actions { flex-direction: column; align-items: stretch; }
  .actions .el-input, .actions .el-select { width: 100%; }
}
</style>
