<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;执行审批&quot;" :description="&quot;审批高风险或生产环境自动化执行&quot;" icon="Operation" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard><el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无待审批执行"><el-table-column v-bind="listColumns.key" prop="execution_id" label="执行ID"/><el-table-column prop="script_id" label="脚本" width="90"/><el-table-column prop="approval_status" label="审批" width="120"><template #default="{row}"><StatusTag :status="row.approval_status" /></template></el-table-column><el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间"/><el-table-column v-bind="listColumns.action" label="操作"><template #default="{row}"><TableActions :actions="rowActions(row)" /></template></el-table-column><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无待审批执行&quot;" @retry="pageQueryState.retry" /></template></el-table>
    <template #footer>
      <ListPagination :page="page" :page-size="pageSize" show-total @size-change="value => {pageSize=value;page=1;loadData()}" :total="total" :disabled="pageQueryState.loading || !!pageQueryState.error" @page-change="value => {page=value;loadData()}" />
    </template></DataTableCard>
  </div>
</template>
<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'
import { Refresh, Check, Close } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import { useBusyAction } from '@/composables/useBusyAction'
const pageQueryState = usePageQuery()
const { busy, run } = useBusyAction()
const page = ref(1), pageSize=ref(20), total = ref(null)

const loading=ref(false), rows=ref([])
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
loading.value=true;rows.value=[];total.value=null;try{const data=await api.listExecutions({status:'pending_approval',page:page.value,page_size:pageSize.value});
 if (!_isCurrentQuery()) return;
rows.value=data?.items||[];total.value=data?.total??null}finally{loading.value=false}
  })
}
function approve(row,approved){return run(`approve-${row.id}`,async()=>{
  let comment='审批通过'
  if(approved)await ElMessageBox.confirm(`批准执行 ${row.execution_id}？`,'批准执行',{type:'warning',confirmButtonText:'批准',cancelButtonText:'取消'})
  else {const result=await ElMessageBox.prompt('填写拒绝原因，便于申请人修改后重新提交。','拒绝执行',{inputType:'textarea',inputValidator:value=>!!value?.trim(),inputErrorMessage:'请填写拒绝原因',confirmButtonText:'拒绝',cancelButtonText:'取消'});comment=result.value.trim()}
  await api.approveExecution(row.id,{approved,comment});ElMessage.success('审批已处理');await loadData()
})}
function rowActions(row){return[{label:'通过',icon:Check,pinned:true,type:'success',disabled:!!busy.value,onClick:()=>approve(row,true)},{label:'拒绝',icon:Close,type:'danger',disabled:!!busy.value,onClick:()=>approve(row,false)}]}
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
