<template>
  <ListWorkbench title="云适配器" description="查看云厂商接入、账号覆盖与最近一次连接检查结果。" icon="Connection" :total="error || total == null ? null : filteredRows.length" :count="null" unit="个" :loading="loading" :error="error" :observed-at="observedAt" note="连接状态不代表资源同步全部成功；检查时间与本次列表读取时间分别展示。" @refresh="loadData">
    <template #actions>
      <el-button :icon="MapLocation" :loading="refreshingRegions" :disabled="checking" @click="refreshRegionCatalogues">刷新资源区</el-button>
      <el-button :icon="Connection" :loading="checking" :disabled="refreshingRegions" @click="checkAll">检查连接</el-button>
    </template>
    <template #filters><el-input v-model="keyword" clearable class="list-filter-search" placeholder="搜索云厂商或适配器" aria-label="搜索云适配器" :prefix-icon="Search" /><div class="list-filter-actions"><el-button :disabled="!keyword" @click="keyword=''">清空筛选</el-button></div></template>
    <el-table class="list-data-table" :data="filteredRows" v-loading="loading" :max-height="560" row-key="provider_type">
      <el-table-column v-bind="listColumns.name" prop="name" label="云适配器"><template #default="{row}"><strong class="provider-name">{{ row.name }}</strong><small class="provider-code">{{ row.provider_type }}</small></template></el-table-column>
      <el-table-column v-bind="listColumns.quantity" prop="account_count" label="账号数" align="right" />
      <el-table-column v-bind="listColumns.quantity" prop="region_count" label="资源区" align="right" />
      <el-table-column v-bind="listColumns.quantity" prop="resource_count" label="资源数" align="right" />
      <el-table-column v-bind="listColumns.status" prop="status" label="连接状态"><template #default="{row}"><StatusTag :status="row.last_checked_at ? row.status : 'unknown'" :label="!row.last_checked_at ? row.account_count === 0 ? '未配置账号' : '未检查' : ''" /></template></el-table-column>
      <el-table-column prop="health_message" label="检查说明" min-width="250" show-overflow-tooltip />
      <el-table-column label="最近检查" width="180"><template #default="{row}">{{ formatTime(row.last_checked_at) }}</template></el-table-column>
      <template #empty><ListEmptyState :loading="loading" :error="error" :filtered="!!keyword" title="暂无云适配器数据" description="配置云账号后，可在这里查看接入情况。" @retry="loadData" @reset="keyword=''" /></template>
    </el-table>
  </ListWorkbench>
</template>
<script setup>
import { listColumns } from '@/components/common/listColumns'
import { computed,onMounted,ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Connection,MapLocation,Search } from '@element-plus/icons-vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { useListQuery } from '@/composables/useListQuery'
import { formatTime } from '@/utils/format'
import * as api from '@/api/cloudResourceCenter'
const {rows,total,loading,error,observedAt,loadData}=useListQuery(api.listProviders,{}, {paged:false})
const keyword=ref(''),checking=ref(false),refreshingRegions=ref(false)
const filteredRows=computed(()=>rows.value.filter(item=>`${item.name} ${item.provider_type}`.toLowerCase().includes(keyword.value.trim().toLowerCase())))
async function checkAll(){
  if(checking.value)return
  checking.value=true
  try{const result=await api.checkProviders({});ElMessage.success(`检查完成：${result.items?.length ?? 0} 个账号`);await loadData()}catch{/* API errors are already shown by the interceptor. */}finally{checking.value=false}
}
async function refreshRegionCatalogues(){
  if(refreshingRegions.value)return
  refreshingRegions.value=true
  try{const result=await api.refreshRegions();const count=Object.values(result).reduce((sum,item)=>sum+(item.regions?.length||0),0);ElMessage.success(`资源区刷新完成：${count} 个`);await loadData()}catch{/* API errors are already shown by the interceptor. */}finally{refreshingRegions.value=false}
}
onMounted(loadData)
</script>
<style scoped>
.provider-name{color:var(--text-primary);font-weight:550}.provider-code{display:block;margin-top:5px;color:var(--text-tertiary);font:12px var(--font-mono)}
</style>
