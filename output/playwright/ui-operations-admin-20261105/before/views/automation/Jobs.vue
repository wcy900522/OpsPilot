<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;作业模板&quot;" :description="&quot;目标来自 CMDB，支持串行、并行、分批和滚动策略&quot;" icon="Operation" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Plus" @click="openDialog()">新增作业</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel"><el-table v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无作业"><el-table-column prop="name" label="名称" min-width="160"/><el-table-column prop="script_id" label="脚本ID" width="100"/><el-table-column prop="strategy" label="策略" width="120"/><el-table-column prop="require_approval" label="审批" width="90"/><el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column><el-table-column label="操作" width="120"><template #default="{row}"><TableActions :max="1" :actions="rowActions(row)" /></template></el-table-column><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无作业&quot;" @retry="pageQueryState.retry" /></template></el-table></section>
    <el-dialog v-model="visible" :title="form.id?'编辑作业':'新增作业'" width="680px"><el-form label-width="100px"><el-form-item label="名称"><el-input v-model="form.name"/></el-form-item><el-form-item label="脚本"><el-select v-model="form.script_id"><el-option v-for="s in scripts" :key="s.id" :label="s.name" :value="s.id"/></el-select></el-form-item><el-form-item label="资源ID"><el-input v-model="targetText" placeholder="多个ID用英文逗号分隔"/></el-form-item><el-form-item label="策略"><el-select v-model="form.strategy"><el-option label="serial" value="serial"/><el-option label="parallel" value="parallel"/><el-option label="batch" value="batch"/><el-option label="rolling" value="rolling"/></el-select></el-form-item><el-form-item label="需要审批"><el-switch v-model="form.require_approval"/></el-form-item></el-form><template #footer><el-button @click="visible=false">取消</el-button><el-button type="primary" @click="save">保存</el-button></template></el-dialog>
  </div>
</template>
<script setup>
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { Plus, VideoPlay, Edit, Delete } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()

const loading=ref(false), visible=ref(false), rows=ref([]), scripts=ref([]), targetText=ref('')
const form=reactive({id:null,name:'',job_type:'script',script_id:null,target_scope:{resource_ids:[]},strategy:'parallel',timeout_seconds:600,retry_count:0,require_approval:false,status:'active'})
function ids(){return targetText.value.split(',').map(v=>Number(v.trim())).filter(Boolean)}
function openDialog(row){Object.assign(form,{id:null,name:'',job_type:'script',script_id:null,target_scope:{resource_ids:[]},strategy:'parallel',timeout_seconds:600,retry_count:0,require_approval:false,status:'active'},row||{});targetText.value=(form.target_scope?.resource_ids||[]).join(',');visible.value=true}
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
loading.value=true;try{const [j,s]=await Promise.all([api.listJobs({page_size:100}),api.listScripts({page_size:100})]);
 if (!_isCurrentQuery()) return;
rows.value=j?.items||[];scripts.value=s?.items||[]}finally{loading.value=false}
  })
}
async function save(){const payload={...form,target_scope:{resource_ids:ids()}};delete payload.id;if(form.id)await api.updateJob(form.id,payload);else await api.createJob(payload);ElMessage.success('保存成功');visible.value=false;loadData()}
async function remove(row){await ElMessageBox.confirm(`确认删除作业 ${row.name}？`,'删除作业',{type:'warning'});await api.deleteJob(row.id);ElMessage.success('已删除');loadData()}
async function run(row){await api.execute({job_id:row.id});ElMessage.success('执行记录已创建')}
function rowActions(row){return[{label:'执行',icon:VideoPlay,pinned:true,type:'primary',onClick:()=>run(row)},{label:'编辑',icon:Edit,type:'primary',onClick:()=>openDialog(row)},{label:'删除',icon:Delete,type:'danger',onClick:()=>remove(row)}]}
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
