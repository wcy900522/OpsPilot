<template>
  <ListWorkbench title="运营事件流" description="按来源与级别追踪资源变更、告警、发布和自动化事件。" icon="Bell" :total="total" :count="rows.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadData">
    <template #filters>
      <el-input v-model="query.keyword" clearable class="list-filter-search" placeholder="搜索事件标题或摘要" aria-label="搜索运营事件" :prefix-icon="Search" @keyup.enter="applyFilters" @clear="applyFilters" />
      <el-select v-model="query.source" clearable placeholder="全部来源" aria-label="事件来源" @change="applyFilters"><el-option v-for="(label,key) in sources" :key="key" :label="label" :value="key" /></el-select>
      <el-select v-model="query.severity" clearable placeholder="全部级别" aria-label="事件级别" @change="applyFilters"><el-option label="信息" value="info" /><el-option label="警告" value="warning" /><el-option label="严重" value="critical" /></el-select>
      <div class="list-filter-actions"><el-button @click="resetFilters">重置</el-button><el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button></div>
    </template>
    <el-table class="list-data-table" :data="rows" v-loading="loading" :max-height="560" row-key="id">
      <el-table-column prop="title" label="事件" min-width="260"><template #default="{row}"><strong class="event-title">{{ row.title }}</strong><p class="event-summary" :title="row.summary">{{ row.summary || '没有附加说明' }}</p></template></el-table-column>
      <el-table-column prop="source" label="来源" width="130"><template #default="{row}">{{ sources[row.source] || row.source || '—' }}</template></el-table-column>
      <el-table-column v-bind="listColumns.status" prop="severity" label="级别"><template #default="{row}"><el-tag :type="row.severity==='critical'?'danger':row.severity==='warning'?'warning':'info'">{{ {info:'信息',warning:'警告',critical:'严重'}[row.severity] || row.severity || '未知' }}</el-tag></template></el-table-column>
      <el-table-column prop="event_type" label="事件类型" min-width="160" show-overflow-tooltip />
      <el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
      <el-table-column v-bind="listColumns.date" label="发生时间"><template #default="{row}">{{ formatTime(row.created_at) }}</template></el-table-column>
      <el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{row}"><TableActions :actions="[
          { label: '查看详情', type: 'primary', onClick: () => { current=row;visible=true } },
        ]" /></template></el-table-column>
      <template #empty><ListEmptyState :loading="loading" :error="error" :filtered="!!(query.keyword || query.source || query.severity)" title="暂无运营事件" @retry="loadData" @reset="resetFilters" /></template>
    </el-table>
    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" /></template>
    <template #overlays><RecordDrawer v-model="visible" title="事件详情" :record="current" identity="title" :fields="fields" /></template>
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
import StatusTag from '@/components/common/StatusTag.vue'
import { useListQuery } from '@/composables/useListQuery'
import { formatTime } from '@/utils/format'
import * as api from '@/api/cloudResourceCenter'
const {query,rows,total,loading,error,observedAt,loadData,applyFilters,resetFilters,changePage,changePageSize}=useListQuery(api.listEvents,{keyword:'',source:'',severity:''},{routeKeys:['keyword','source','severity']})
const visible=ref(false),current=ref(null)
const sources={resource_change:'资源变更',cloud_resource:'云资源',monitoring:'监控',cicd:'发布',automation:'自动化',log_center:'日志中心',operation_log:'操作日志',application_audit:'应用审计',ops_unified:'运维操作',release_history:'发布历史',monitor_annotation:'监控注释'}
const fields=[{key:'source',label:'来源'},{key:'event_type',label:'事件类型'},{key:'severity',label:'事件级别'},{key:'created_at',label:'发生时间',time:true},{key:'summary',label:'事件摘要'}]
onMounted(loadData)
</script>
<style scoped>
.event-title{color:var(--text-primary);font-weight:550}.event-summary{margin-top:5px;color:var(--text-tertiary);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style>
