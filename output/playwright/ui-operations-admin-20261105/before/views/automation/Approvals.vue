<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;执行审批&quot;" :description="&quot;审批高风险或生产环境自动化执行&quot;" icon="Operation" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel"><el-table v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无待审批执行"><el-table-column prop="execution_id" label="执行ID" min-width="180"/><el-table-column prop="script_id" label="脚本" width="90"/><el-table-column prop="approval_status" label="审批" width="120"><template #default="{row}"><StatusTag :status="row.approval_status" /></template></el-table-column><el-table-column prop="created_at" label="创建时间" min-width="180"/><el-table-column label="操作" width="120"><template #default="{row}"><TableActions :max="1" :actions="rowActions(row)" /></template></el-table-column><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无待审批执行&quot;" @retry="pageQueryState.retry" /></template></el-table></section>
  </div>
</template>
<script setup>
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { Refresh, Check, Close } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()

const loading=ref(false), rows=ref([])
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
loading.value=true;try{const data=await api.listExecutions({status:'pending_approval',page_size:100});
 if (!_isCurrentQuery()) return;
rows.value=data?.items||[]}finally{loading.value=false}
  })
}
async function approve(row,approved){await api.approveExecution(row.id,{approved,comment:approved?'审批通过':'审批拒绝'});ElMessage.success('处理完成');loadData()}
function rowActions(row){return[{label:'通过',icon:Check,pinned:true,type:'success',onClick:()=>approve(row,true)},{label:'拒绝',icon:Close,type:'danger',onClick:()=>approve(row,false)}]}
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
