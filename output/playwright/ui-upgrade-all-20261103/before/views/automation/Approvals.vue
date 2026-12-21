<template>
  <div class="page">
    <div class="head"><div><h2>执行审批</h2><p>审批高风险或生产环境自动化执行</p></div><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></div>
    <section class="panel"><el-table v-loading="loading" :data="rows" empty-text="暂无待审批执行"><el-table-column prop="execution_id" label="执行ID" min-width="180"/><el-table-column prop="script_id" label="脚本" width="90"/><el-table-column prop="approval_status" label="审批" width="120"/><el-table-column prop="created_at" label="创建时间" min-width="180"/><el-table-column label="操作" width="120"><template #default="{row}"><TableActions :max="1" :actions="rowActions(row)" /></template></el-table-column></el-table></section>
  </div>
</template>
<script setup>
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { Refresh, Check, Close } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import TableActions from '@/components/common/TableActions.vue'
const loading=ref(false), rows=ref([])
async function loadData(){loading.value=true;try{const data=await api.listExecutions({status:'pending_approval',page_size:100});rows.value=data?.items||[]}finally{loading.value=false}}
async function approve(row,approved){await api.approveExecution(row.id,{approved,comment:approved?'审批通过':'审批拒绝'});ElMessage.success('处理完成');loadData()}
function rowActions(row){return[{label:'通过',icon:Check,pinned:true,type:'success',onClick:()=>approve(row,true)},{label:'拒绝',icon:Close,type:'danger',onClick:()=>approve(row,false)}]}
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
