<template>
  <ListWorkbench title="操作记录" description="按操作人、请求标识与执行结果追溯云资源操作。" icon="DocumentCopy" :total="total" :count="rows.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadData">
    <template #filters>
      <el-tag v-if="query.observed_at" closable @close="replaceFilters({observed_at:undefined})">截至 {{ formatTime(query.observed_at) }} 的 24 小时</el-tag>
      <el-input v-model="query.keyword" clearable class="list-filter-search" placeholder="关键字 / RequestID / 错误" aria-label="检索操作记录" :prefix-icon="Search" @keyup.enter="applyFilters" @clear="applyFilters" />
      <el-select v-model="query.status" clearable placeholder="全部状态" aria-label="操作状态" @change="applyFilters"><el-option label="成功" value="success" /><el-option label="失败" value="failed" /><el-option label="执行中" value="running" /></el-select>
      <el-input v-model="query.operation" clearable placeholder="操作名称" aria-label="操作名称" @keyup.enter="applyFilters" />
      <div class="list-filter-actions"><el-button @click="resetFilters">重置</el-button><el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button></div>
    </template>
    <el-table class="list-data-table" :data="rows" v-loading="loading" :max-height="560" row-key="id">
      <el-table-column prop="operation" label="操作" min-width="150" />
      <el-table-column v-bind="listColumns.status" prop="status" label="执行状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
      <el-table-column prop="resource_id" label="资源 ID" width="100" />
      <el-table-column prop="cloud_type" label="云厂商" width="120"><template #default="{row}">{{ CLOUD_LABELS[row.cloud_type] || row.cloud_type || '—' }}</template></el-table-column>
      <el-table-column v-bind="listColumns.location" prop="region" label="地域" />
      <el-table-column v-bind="listColumns.key" prop="request_id" label="RequestID" />
      <el-table-column prop="duration_ms" label="耗时 / ms" width="110" align="right"><template #default="{row}">{{ row.duration_ms ?? '—' }}</template></el-table-column>
      <el-table-column prop="error_message" label="错误信息" min-width="220" show-overflow-tooltip />
      <el-table-column v-bind="listColumns.date" label="操作时间"><template #default="{row}">{{ formatTime(row.created_at) }}</template></el-table-column>
      <el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{row}"><TableActions :actions="[
          { label: '查看详情', type: 'primary', onClick: () => { current=row;visible=true } },
        ]" /></template></el-table-column>
      <template #empty><ListEmptyState :loading="loading" :error="error" :filtered="!!(query.keyword || query.status || query.operation)" title="暂无操作记录" @retry="loadData" @reset="resetFilters" /></template>
    </el-table>
    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" /></template>
    <template #overlays><RecordDrawer v-model="visible" title="操作详情" :record="current" identity="request_id" :fields="fields" /></template>
  </ListWorkbench>
</template>
<script setup>
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import { onMounted,ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import RecordDrawer from '@/components/common/RecordDrawer.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { useListQuery } from '@/composables/useListQuery'
import { CLOUD_LABELS } from '@/constants'
import { formatTime } from '@/utils/format'
import * as api from '@/api/cloudResourceCenter'
const route=useRoute(), router=useRouter()
const defaults={keyword:'',status:'',operation:'',observed_at:''}
const {query,rows,total,loading,error,observedAt,loadData,applyFilters,resetFilters:resetLocal,changePage,changePageSize}=useListQuery(api.listOperations,defaults,{routeKeys:Object.keys(defaults)})
function replaceFilters(changes){return router.replace({query:{...route.query,...Object.fromEntries(Object.keys(defaults).map(k=>[k,query[k] || undefined])),...changes}})}
function resetFilters(){return Object.keys(defaults).some(k=>route.query[k]!=null) ? replaceFilters(Object.fromEntries(Object.keys(defaults).map(k=>[k,undefined]))) : resetLocal()}
const visible=ref(false),current=ref(null)
const fields=[{key:'operation',label:'操作'},{key:'request_id',label:'RequestID'},{key:'resource_id',label:'资源 ID'},{key:'operator_id',label:'操作人 ID'},{key:'cloud_type',label:'云厂商'},{key:'region',label:'地域'},{key:'duration_ms',label:'耗时 / ms'},{key:'created_at',label:'操作时间',time:true}]
onMounted(loadData)
</script>
