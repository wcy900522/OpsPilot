<template>
  <ListWorkbench title="资源变更历史" description="追溯资源配置变化，对照变更前后的实际数据。" icon="Clock" :total="total" :count="rows.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadData">
    <template #filters>
      <el-input-number v-model="query.resource_id" :min="1" :controls="false" placeholder="资源 ID" aria-label="变更资源 ID" @keyup.enter="applyFilters" />
      <el-input v-model="query.event_type" clearable placeholder="事件类型" aria-label="变更事件类型" @keyup.enter="applyFilters" @clear="applyFilters" />
      <div class="list-filter-actions"><el-button @click="resetFilters">重置</el-button><el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button></div>
    </template>
    <el-table class="list-data-table" :data="rows" v-loading="loading" :max-height="560" row-key="id">
      <el-table-column prop="event_type" label="事件类型" min-width="210" />
      <el-table-column v-bind="listColumns.key" prop="resource_id" label="资源 ID" />
      <el-table-column v-bind="listColumns.person" prop="operator_id" label="操作人 ID"><template #default="{row}">{{ row.operator_id ?? '—' }}</template></el-table-column>
      <el-table-column v-bind="listColumns.date" label="变更时间"><template #default="{row}">{{ formatTime(row.created_at) }}</template></el-table-column>
      <el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{row}"><TableActions :actions="[
          { label: '对比变更', type: 'primary', onClick: () => { current=row;visible=true } },
        ]" /></template></el-table-column>
      <template #empty><ListEmptyState :loading="loading" :error="error" :filtered="!!(query.resource_id || query.event_type)" title="暂无资源变更记录" @retry="loadData" @reset="resetFilters" /></template>
    </el-table>
    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" /></template>
    <template #overlays><RecordDrawer v-model="visible" title="资源变更详情" :record="current" :fields="fields"><div class="change-comparison"><section v-for="item in [{key:'before_data',label:'变更前'},{key:'after_data',label:'变更后'}]" :key="item.key"><h3>{{ item.label }}</h3><pre>{{ current?.[item.key] == null ? '没有记录该侧快照' : JSON.stringify(current[item.key],null,2) }}</pre></section></div></RecordDrawer></template>
  </ListWorkbench>
</template>
<script setup>
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import { onMounted,ref } from 'vue'
import { Search } from '@element-plus/icons-vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import RecordDrawer from '@/components/common/RecordDrawer.vue'
import { useListQuery } from '@/composables/useListQuery'
import { formatTime } from '@/utils/format'
import * as api from '@/api/cloudResourceCenter'
const {query,rows,total,loading,error,observedAt,loadData,applyFilters,resetFilters,changePage,changePageSize}=useListQuery(api.listHistory,{resource_id:null,event_type:''},{routeKeys:['resource_id','event_type']})
const visible=ref(false),current=ref(null)
const fields=[{key:'resource_id',label:'资源 ID'},{key:'event_type',label:'事件类型'},{key:'operator_id',label:'操作人 ID'},{key:'created_at',label:'变更时间',time:true}]
onMounted(loadData)
</script>
<style scoped>
.change-comparison{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:20px}.change-comparison section{min-width:0;border:1px solid var(--border-color);border-radius:var(--radius-sm);overflow:hidden}.change-comparison h3{margin:0;padding:12px;background:var(--surface-muted);font-size:13px;color:var(--text-primary)}.change-comparison pre{margin:0;padding:12px;background:var(--bg-input);min-height:150px;max-height:380px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.7 var(--font-mono);color:var(--text-secondary)}@media(max-width:600px){.change-comparison{grid-template-columns:minmax(0,1fr)}}
</style>
