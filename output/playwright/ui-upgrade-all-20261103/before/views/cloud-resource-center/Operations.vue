<template>
  <ListWorkbench title="操作记录" description="按操作人、请求标识与执行结果追溯云资源操作。" icon="DocumentCopy" :total="total" :count="rows.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadData">
    <template #filters>
      <el-input v-model="query.keyword" clearable class="search" placeholder="关键字 / RequestID / 错误" aria-label="检索操作记录" :prefix-icon="Search" @keyup.enter="applyFilters" @clear="applyFilters" />
      <el-select v-model="query.status" clearable placeholder="全部状态" aria-label="操作状态" @change="applyFilters"><el-option label="成功" value="success" /><el-option label="失败" value="failed" /><el-option label="执行中" value="running" /></el-select>
      <el-input v-model="query.operation" clearable placeholder="操作名称" aria-label="操作名称" @keyup.enter="applyFilters" />
      <div class="filter-actions"><el-button @click="resetFilters">重置</el-button><el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button></div>
    </template>
    <el-table :data="rows" v-loading="loading" :max-height="560" row-key="id">
      <el-table-column prop="operation" label="操作" min-width="150" />
      <el-table-column prop="status" label="执行状态" width="125"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
      <el-table-column prop="resource_id" label="资源 ID" width="100" />
      <el-table-column prop="cloud_type" label="云厂商" width="120"><template #default="{row}">{{ CLOUD_LABELS[row.cloud_type] || row.cloud_type || '—' }}</template></el-table-column>
      <el-table-column prop="region" label="地域" width="130" />
      <el-table-column prop="request_id" label="RequestID" min-width="200" show-overflow-tooltip />
      <el-table-column prop="duration_ms" label="耗时 / ms" width="110" align="right"><template #default="{row}">{{ row.duration_ms ?? '—' }}</template></el-table-column>
      <el-table-column prop="error_message" label="错误信息" min-width="220" show-overflow-tooltip />
      <el-table-column label="操作时间" width="180"><template #default="{row}">{{ formatTime(row.created_at) }}</template></el-table-column>
      <el-table-column label="操作" width="100" fixed="right"><template #default="{row}"><el-button link type="primary" @click="current=row;visible=true">查看详情</el-button></template></el-table-column>
      <template #empty><ListEmptyState :loading="loading" :error="error" :filtered="!!(query.keyword || query.status || query.operation)" title="暂无操作记录" @retry="loadData" @reset="resetFilters" /></template>
    </el-table>
    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" /></template>
    <template #overlays><RecordDrawer v-model="visible" title="操作详情" :record="current" identity="request_id" :fields="fields" /></template>
  </ListWorkbench>
</template>
<script setup>
import { onMounted,ref } from 'vue'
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
const {query,rows,total,loading,error,observedAt,loadData,applyFilters,resetFilters,changePage,changePageSize}=useListQuery(api.listOperations,{keyword:'',status:'',operation:''},{routeKeys:['keyword','status','operation']})
const visible=ref(false),current=ref(null)
const fields=[{key:'operation',label:'操作'},{key:'request_id',label:'RequestID'},{key:'resource_id',label:'资源 ID'},{key:'operator_id',label:'操作人 ID'},{key:'cloud_type',label:'云厂商'},{key:'region',label:'地域'},{key:'duration_ms',label:'耗时 / ms'},{key:'created_at',label:'操作时间',time:true}]
onMounted(loadData)
</script>
