<template>
  <div class="page ui-workbench">
    <PageHeader :title="(route.meta.title || '日志检索')" :description="&quot;通过已配置 Provider 执行全文检索、关键字和 DSL 查询&quot;" icon="Document" accent="var(--color-primary)" />
    <QueryFeedback :state="pageQueryState.panel('loadProviders')" />
    <p v-if="pageQueryState.panel('loadProviders').hasData && !pageQueryState.panel('loadProviders').error && !providers.length" class="setup-note">尚未接入日志数据源，完成接入后才能检索真实日志。<router-link v-if="can('log_provider:manage')" to="/log-center/settings">配置并测试数据源 →</router-link><span v-else>请联系日志管理员完成接入。</span></p>
    <ListFilterBar>
      <el-select v-model="form.provider_id" clearable filterable placeholder="选择日志数据源">
        <el-option v-for="item in providers" :key="item.id" :label="`${item.name} (${item.provider_type})`" :value="item.id" />
      </el-select>
      <el-input class="list-filter-search" v-model="form.query" placeholder="Query / Lucene / LogQL" clearable />
      <el-input v-model="form.keyword" placeholder="关键字" clearable />
      <el-select v-model="form.level" clearable placeholder="级别">
        <el-option label="DEBUG" value="debug" /><el-option label="INFO" value="info" /><el-option label="WARN" value="warn" /><el-option label="ERROR" value="error" /><el-option label="FATAL" value="fatal" />
      </el-select>
      <template #actions><el-button type="primary" :icon="Search" :loading="pageQueryState.panel('runSearch').loading" @click="runSearch">检索</el-button></template>
    </ListFilterBar>
    <DataTableCard>
      <QueryFeedback :state="pageQueryState.panel('runSearch')" />
      <div class="title">检索结果 <span>{{ searched ? pageQueryState.display(total,'runSearch') : '等待检索' }}</span></div>
      <el-table class="list-data-table" v-loading="pageQueryState.panel('runSearch').loading" :data="rows" empty-text="暂无日志结果">
        <el-table-column v-bind="listColumns.date" label="时间">
          <template #default="{ row }">{{ row['@timestamp'] || row.timestamp || row.time || '-' }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="级别">
          <template #default="{ row }">{{ row.level || row.severity || '-' }}</template>
        </el-table-column>
        <el-table-column label="消息" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.message || row.msg || row.log || JSON.stringify(row) }}</template>
        </el-table-column>
      <el-table-column v-bind="listColumns.action" label="详情" fixed="right"><template #default="{row}"><TableActions><el-button link type="primary" @click="currentLog=row;logVisible=true">查看</el-button></TableActions></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.panel('runSearch').error" :loading="pageQueryState.panel('runSearch').loading" :title="&quot;暂无日志结果&quot;" @retry="runSearch" /></template></el-table>
    </DataTableCard>
    <RecordDrawer v-model="logVisible" title="日志详情" :record="currentLog" :fields="[{key:'timestamp',label:'时间'},{key:'level',label:'级别'}]"><pre class="log-detail">{{ currentLog?.message || currentLog?.msg || currentLog?.log }}</pre></RecordDrawer>
  </div>
</template>

<script setup>
import TableActions from '@/components/common/TableActions.vue'
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import RecordDrawer from '@/components/common/RecordDrawer.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { usePermission } from '@/composables/usePermission'
const pageQueryState = usePageQuery()


const route = useRoute()
const { can } = usePermission()
const loading = ref(false)
const providers = ref([])
const rows = ref([])
const total = ref(0)
const searched = ref(false)
const currentLog=ref(null),logVisible=ref(false)
const form = reactive({ provider_id: Number(route.query.provider_id) || null, query: String(route.query.query || ''), keyword: String(route.query.keyword || ''), level: '', page: 1, page_size: 100 })

async function loadProviders() {
  return pageQueryState.run("loadProviders", async (_isCurrentQuery) => {
  providers.value=[]


  const data = await api.listProviders({ page_size: 100 })
 if (!_isCurrentQuery()) return;

  providers.value = data?.items || []

  })
}
async function runSearch() {
  return pageQueryState.run("runSearch", async (_isCurrentQuery) => {
  rows.value=[];total.value=null


  loading.value = true
  try {
    searched.value = true
    const payload = { ...form, provider_id: form.provider_id || null, query: form.query || null, keyword: form.keyword || null, level: form.level || null }
    const data = await api.searchLogs(payload)
 if (!_isCurrentQuery()) return;

    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }

  })
}
watch(()=>[route.query.provider_id,route.query.query,route.query.keyword],()=>{Object.assign(form,{provider_id:Number(route.query.provider_id)||null,query:String(route.query.query||''),keyword:String(route.query.keyword||''),page:1});rows.value=[];total.value=0;searched.value=false})
onMounted(loadProviders)
</script>

<style scoped>
.setup-note{padding:14px 16px;border:1px solid var(--border-color);line-height:1.8;font-size:13px;color:var(--text-secondary)}.setup-note a,.setup-note span{display:block}.setup-note a{color:var(--color-primary)}
.log-detail{white-space:pre-wrap;overflow-wrap:anywhere;color:var(--text-primary);font:13px/1.8 var(--font-mono)}
.page { color: var(--text-secondary); }
.head { display: flex; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
h2 { margin: 0; font-size: 22px; } p { margin: 6px 0 0; color: var(--text-tertiary); }
.title { margin-bottom: 12px; font-weight: 700; color: var(--text-primary); }
.title span { color: var(--color-accent); }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
@media (max-width: 900px) { .head { flex-direction: column; } }
</style>
