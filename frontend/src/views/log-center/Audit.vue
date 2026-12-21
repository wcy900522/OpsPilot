<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;统一审计视图&quot;" :description="&quot;聚合操作日志、应用审计、命令审计、自动化、发布、资源和监控审计。&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></template></PageHeader>
    <section class="toolbar"><el-button v-if="can('audit:read')" @click="router.push('/system/audit-logs')">平台操作与变更详情</el-button><el-button v-if="can('ops:audit_read')" @click="router.push({path:'/operations/command-audit',query:{resource_id:route.query.resource_id}})">命令审计</el-button><el-button v-if="can('ops:audit_read')" @click="router.push('/operations/login-audit')">登录审计</el-button><el-button v-if="can('ops:audit_read')" @click="router.push('/operations/replay')">会话回放</el-button></section>
    <SetupGuide v-if="!canReadAudit" title="当前角色无审计读取权限" description="请联系管理员核对平台审计或运维审计权限。"/>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard v-if="canReadAudit">
      <ListFilterBar>
        <el-input v-model="query.keyword" clearable placeholder="关键字" class="list-filter-search" @keyup.enter="applyFilters" />
        <el-select v-model="query.source" clearable placeholder="来源" @change="applyFilters">
          <el-option label="资源变更" value="resource_change" />
          <el-option label="监控告警" value="monitoring" />
          <el-option label="发布" value="cicd" />
          <el-option label="自动化" value="automation" />
          <el-option label="日志中心" value="log_center" />
          <el-option label="操作日志" value="operation_log" />
          <el-option label="应用审计" value="application_audit" />
          <el-option label="统一命令审计" value="ops_unified" />
          <el-option label="发布历史" value="release_history" />
          <el-option label="监控注释" value="monitor_annotation" />
        </el-select>
        <el-select v-model="query.severity" clearable placeholder="级别" @change="applyFilters">
          <el-option label="info" value="info" />
          <el-option label="warning" value="warning" />
          <el-option label="critical" value="critical" />
        </el-select>
      </ListFilterBar>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" height="620" empty-text="暂无审计记录">
        <el-table-column v-bind="listColumns.date" prop="created_at" label="时间" />
        <el-table-column prop="source" label="来源" width="110" />
        <el-table-column prop="event_type" label="事件类型" width="110" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.status" prop="severity" label="级别">
          <template #default="{ row }">
            <el-tag :type="row.severity === 'critical' ? 'danger' : row.severity === 'warning' ? 'warning' : 'info'">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="标题" min-width="180" show-overflow-tooltip />
        <el-table-column prop="summary" label="摘要" min-width="160" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column prop="actor_id" label="操作者" width="120" />
        <el-table-column v-bind="listColumns.action" label="详情" fixed="right">
          <template #default="{ row }">
            <TableActions>
              <el-button link type="primary" @click.stop="current = row; visible = true">查看</el-button>
            </TableActions>
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无审计记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="query.page" :page-size="query.page_size" :total="pageQueryState.error ? null : (total)" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { query.page = value; loadData() }" @size-change="value => { query.page_size = value; query.page = 1; loadData() }" />
      </template>
    </DataTableCard>
    <RecordDrawer v-if="canReadAudit" v-model="visible" title="审计详情" :record="current" :fields="[{key:'created_at',label:'发生时间',time:true},{key:'id',label:'聚合事件 ID'},{key:'source',label:'来源'},{key:'event_type',label:'事件类型'},{key:'actor_id',label:'操作者'},{key:'summary',label:'摘要'}]">
      <nav v-if="current" class="evidence-links" aria-label="关联对象">
        <AssetReference v-if="current.resource_id" :resource-id="current.resource_id" />
        <router-link v-if="current.source === 'resource_change' && current.resource_id && can('cloud_resource:view')" :to="{name:'CloudHistory',query:{resource_id:current.resource_id,event_type:current.event_type}}">该资产的同类变更</router-link>
        <router-link v-if="current.application_id && can('app:read')" :to="{name:'Environments',query:{app_id:current.application_id}}">应用 #{{ current.application_id }} 的环境</router-link>
      </nav>
    </RecordDrawer>
  </div>
</template>

<script setup>
import TableActions from '@/components/common/TableActions.vue'
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { computed, reactive, ref, watch } from 'vue'
import AssetReference from '@/components/common/AssetReference.vue'
import { useRoute, useRouter } from 'vue-router'
import { usePermission } from '@/composables/usePermission'
import { useAuthStore } from '@/stores/auth'
import SetupGuide from '@/components/common/SetupGuide.vue'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import RecordDrawer from '@/components/common/RecordDrawer.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()
const {can}=usePermission(),route=useRoute(),router=useRouter()
const auth = useAuthStore()
const canReadAudit = computed(() => can('audit:read') || can('ops:audit_read'))


const loading = ref(false)
const rows = ref([])
const total = ref(0)
const visible = ref(false)
const current = ref(null)
const query = reactive({ page: 1, page_size: 20, keyword: String(route.query.keyword||''), source: String(route.query.source||''), severity: String(route.query.severity||'') })

async function loadData() {
  if(!canReadAudit.value)return
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
  rows.value=[];total.value=null


  loading.value = true
  try {
    const page = await api.listAuditViews({
      ...query, resource_id:route.query.resource_id||undefined,
      keyword: query.keyword || undefined,
      source: query.source || undefined,
      severity: query.severity || undefined,
    })
 if (!_isCurrentQuery()) return;

    if (!Array.isArray(page?.items) || !Number.isSafeInteger(page.total) || page.total < 0) throw new Error('Invalid audit page')
    rows.value = page.items
    total.value = page.total
  } finally {
    if (_isCurrentQuery()) loading.value = false
  }

  })
}

function applyFilters(){query.page=1;const unchanged=['keyword','source','severity'].every(key=>String(route.query[key]||'')===query[key]);if(unchanged)loadData();else router.replace({query:{...route.query,keyword:query.keyword||undefined,source:query.source||undefined,severity:query.severity||undefined}})}
watch(()=>[route.query.keyword,route.query.source,route.query.severity,route.query.resource_id,auth.user?.id,auth.user?.role,can('audit:read'),can('ops:audit_read')],()=>{
  visible.value=false;current.value=null
  Object.assign(query,{keyword:String(route.query.keyword||''),source:String(route.query.source||''),severity:String(route.query.severity||''),page:1})
  if(canReadAudit.value) void loadData()
  else {pageQueryState.clear('loadData');rows.value=[];total.value=null;loading.value=false}
},{immediate:true})
</script>

<style scoped>
.page { color: var(--text-secondary); }
.head { display:flex; justify-content:space-between; gap:16px; margin-bottom:16px; }
h2{margin:0;font-size:22px}
p{margin:6px 0 0;color:var(--text-tertiary)}
.toolbar { display:flex; flex-wrap:wrap; gap:10px; margin-bottom:14px; }
.evidence-links { display:flex; flex-wrap:wrap; gap:12px; }.evidence-links a { color:var(--color-primary-light); }
.footer { display:flex; justify-content:flex-end; margin-top:14px; }
.json-view { max-height: 520px; overflow:auto; padding:12px; border-radius:8px; background:var(--bg-container); color:var(--text-primary); font-size:12px; line-height:1.5; }
:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
