<template>
  <ListWorkbench title="异步任务中心" description="追踪云资源操作的执行状态、结果与失败原因。" icon="Clock" :total="total" :count="rows.length" :loading="loading" :error="error" :observed-at="observedAt" note="状态与耗时来自实际任务记录；重试会创建新的执行请求。" @refresh="loadData">
    <template #filters>
      <el-select v-model="query.status" clearable placeholder="全部状态" aria-label="任务状态" @change="applyFilters"><el-option v-for="item in statuses" :key="item.value" :label="item.label" :value="item.value" /></el-select>
      <el-input v-model="query.action" clearable placeholder="操作，如 start / restart" aria-label="任务操作" @keyup.enter="applyFilters" @clear="applyFilters" />
      <div class="list-filter-actions"><el-button @click="resetFilters">重置</el-button><el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button></div>
    </template>
    <el-table class="list-data-table" :data="rows" v-loading="loading" :max-height="560" row-key="id">
      <el-table-column prop="task_no" label="任务" min-width="225"><template #default="{row}"><button class="record-link mono" @click="openDetail(row)">{{ row.task_no || row.id }}</button></template></el-table-column>
      <el-table-column prop="action" label="操作" width="110" />
      <el-table-column v-bind="listColumns.status" prop="status" label="执行状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
      <el-table-column prop="cloud_type" label="云厂商" width="120"><template #default="{row}">{{ CLOUD_LABELS[row.cloud_type] || row.cloud_type || '—' }}</template></el-table-column>
      <el-table-column prop="resource_id" label="资源 ID" width="100" />
      <el-table-column prop="resource_type" label="类型" width="110" />
      <el-table-column v-bind="listColumns.location" prop="region" label="地域" />
      <el-table-column prop="duration_ms" label="耗时 / ms" width="110" align="right"><template #default="{row}">{{ row.duration_ms ?? '—' }}</template></el-table-column>
      <el-table-column prop="error_message" label="失败原因" min-width="220" show-overflow-tooltip />
      <el-table-column v-bind="listColumns.date" label="创建时间"><template #default="{row}">{{ formatTime(row.created_at) }}</template></el-table-column>
      <el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{row}"><TableActions :actions="rowActions(row)" /></template></el-table-column>
      <template #empty><ListEmptyState :loading="loading" :error="error" :filtered="!!(query.status || query.action)" title="暂无任务记录" description="云资源操作提交后，可在这里跟踪执行结果。" @retry="loadData" @reset="resetFilters" /></template>
    </el-table>
    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" /></template>
    <template #overlays><RecordDrawer v-model="visible" title="任务详情" :record="current" identity="task_no" :fields="fields" /></template>
  </ListWorkbench>
</template>
<script setup>
import { listColumns } from '@/components/common/listColumns'
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Search, RefreshRight, View } from '@element-plus/icons-vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import RecordDrawer from '@/components/common/RecordDrawer.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import { useListQuery } from '@/composables/useListQuery'
import { CLOUD_LABELS } from '@/constants'
import { formatTime } from '@/utils/format'
import * as api from '@/api/cloudResourceCenter'
const {query,rows,total,loading,error,observedAt,loadData,applyFilters,resetFilters,changePage,changePageSize} = useListQuery(api.listTasks,{status:'',action:''},{routeKeys:['status','action']})
const visible=ref(false),current=ref(null),retrying=ref(null)
const statuses=[{value:'queued',label:'排队中'},{value:'running',label:'执行中'},{value:'success',label:'成功'},{value:'failed',label:'失败'},{value:'cancelled',label:'已取消'}]
const fields=[{key:'task_no',label:'任务号'},{key:'action',label:'操作'},{key:'resource_id',label:'资源 ID'},{key:'cloud_type',label:'云厂商'},{key:'region',label:'地域'},{key:'duration_ms',label:'耗时 / ms'},{key:'created_at',label:'创建时间',time:true},{key:'ended_at',label:'结束时间',time:true}]
function openDetail(row){current.value=row;visible.value=true}
const rowActions=row=>[
  {label:'查看',icon:View,type:'primary',onClick:()=>openDetail(row)},
  {label:'重试',icon:RefreshRight,type:'warning',show:row.status==='failed',loading:retrying.value===row.id,confirm:`确认重试任务 ${row.task_no || row.id}？`,onClick:()=>retry(row)},
]
async function retry(row){
  if(retrying.value!=null)return
  retrying.value=row.id
  try{await api.retryTask(row.id);ElMessage.success('重试任务已提交');await loadData()}catch{/* API interceptor reports the request failure. */}finally{retrying.value=null}
}
onMounted(loadData)
</script>
<style scoped>
.record-link{border:0;background:none;color:var(--color-primary-light);cursor:pointer;text-align:left;overflow-wrap:anywhere;font-size:13px}.record-link:hover{text-decoration:underline}
</style>
