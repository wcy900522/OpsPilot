<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;作业工作台&quot;" :description="&quot;从场景模板生成草稿，选择授权主机后启用并执行&quot;" icon="Operation" accent="var(--color-primary)"><template #actions><el-button v-if="can('automation_job:edit')" type="primary" :icon="Plus" :disabled="!!busy" @click="openDialog()">新增作业</el-button></template></PageHeader>
    <SetupGuide v-if="!rows.length && !loading && !pageQueryState.error" title="建立第一个作业" :steps="['准备脚本，或从场景模板生成草稿。','选择授权主机，确认参数与审批策略。','启用后执行，在执行中心查看结果。']"><el-button v-if="can('automation_template:view')" link @click="router.push('/automation/templates')">查看场景模板</el-button></SetupGuide><QueryFeedback :state="pageQueryState" />
    <DataTableCard><el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无作业"><el-table-column v-bind="listColumns.name" prop="name" label="名称"/><el-table-column prop="script_id" label="脚本ID" width="100"/><el-table-column prop="strategy" label="策略" width="120"/><el-table-column prop="require_approval" label="审批" width="90"/><el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column><el-table-column v-bind="listColumns.action" label="操作"><template #default="{row}"><TableActions :actions="rowActions(row)" /></template></el-table-column><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无作业&quot;" @retry="pageQueryState.retry" /></template></el-table>
    <template #footer>
      <ListPagination :page="page" :page-size="pageSize" :total="total" :disabled="pageQueryState.panel('loadData').loading || !!pageQueryState.panel('loadData').error" show-total @page-change="value => {page=value;loadData()}" @size-change="value => {pageSize=value;page=1;loadData()}" />
    </template></DataTableCard>
    <el-dialog :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" v-model="visible" :title="form.id?'编辑作业':'新增作业'" width="min(680px,94vw)"><QueryFeedback :state="pageQueryState.panel('loadScripts')" /><el-alert v-if="!form.id && form.template_id" title="生成草稿后请核对配置，再编辑为启用状态；保存不会执行。" type="info" :closable="false"/><el-form label-width="100px"><el-form-item label="名称"><el-input v-model="form.name"/></el-form-item><el-form-item label="脚本"><el-select filterable remote :remote-method="searchScripts" v-model="form.script_id" :disabled="!can('automation_script:view')"><el-option v-if="form.script_id && !scripts.some(s=>s.id===form.script_id)" :value="form.script_id" :label="`脚本 #${form.script_id}`"/><el-option v-for="s in scripts" :key="s.id" :label="s.name" :value="s.id"/></el-select></el-form-item><el-form-item label="目标主机"><ResourcePicker v-model="targetIds" /></el-form-item><el-form-item v-if="advancedScope" label="原目标范围"><el-input v-model="scopeText" type="textarea" :rows="4"/><el-button link @click="advancedScope=false">改用主机选择</el-button></el-form-item><el-form-item label="策略"><el-select v-model="form.strategy"><el-option label="serial" value="serial"/><el-option label="parallel" value="parallel"/><el-option label="batch" value="batch"/><el-option label="rolling" value="rolling"/></el-select></el-form-item><el-form-item v-if="['batch','rolling'].includes(form.strategy)" label="每批数量"><el-input-number v-model="form.batch_size" :min="1" :max="1000"/></el-form-item><el-form-item label="超时（秒）"><el-input-number v-model="form.timeout_seconds" :min="1" :max="86400"/></el-form-item><el-form-item label="重试次数"><el-input-number v-model="form.retry_count" :min="0" :max="10"/></el-form-item><el-form-item label="参数 JSON"><el-input v-model="parameterText" type="textarea" :rows="4"/></el-form-item><el-form-item v-if="form.id || !form.template_id" label="状态"><el-select v-model="form.status"><el-option label="草稿" value="draft"/><el-option label="启用" value="active"/><el-option label="停用" value="disabled"/></el-select></el-form-item><el-form-item label="需要审批"><el-switch v-model="form.require_approval"/></el-form-item></el-form><template #footer><el-button :disabled="!!busy" @click="visible=false">取消</el-button><el-button type="primary" :disabled="pageQueryState.panel('loadScripts').loading || !!pageQueryState.panel('loadScripts').error" :loading="!!busy" @click="save">保存</el-button></template></el-dialog>
  </div>
</template>
<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { useBusyAction } from '@/composables/useBusyAction'
const actions = useBusyAction()
const { busy } = actions

import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePermission } from '@/composables/usePermission'
import ResourcePicker from '@/components/common/ResourcePicker.vue'
import SetupGuide from '@/components/common/SetupGuide.vue'
const {can}=usePermission(), route=useRoute(), router=useRouter()
import { Plus, VideoPlay, Edit, Delete } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()
const page=ref(1), pageSize=ref(20), total=ref(null)

const loading=ref(false), visible=ref(false), rows=ref([]), scripts=ref([]), targetIds=ref([]), parameterText=ref('{}'), scopeText=ref('{}'), advancedScope=ref(false)
const form=reactive({id:null,name:'',job_type:'script',script_id:null,target_scope:{resource_ids:[]},strategy:'parallel',timeout_seconds:600,retry_count:0,batch_size:1,template_id:null,require_approval:false,status:'draft'})

function openDialog(row){Object.assign(form,{id:null,name:'',job_type:'script',script_id:null,target_scope:{resource_ids:[]},strategy:'parallel',timeout_seconds:600,retry_count:0,batch_size:1,template_id:null,require_approval:false,status:'draft'},row||{});targetIds.value=[...(form.target_scope?.resource_ids||[])];scopeText.value=JSON.stringify(form.target_scope||{},null,2);advancedScope.value=Object.entries(form.target_scope||{}).some(([k,v])=>k!=='resource_ids'&&v!=null);parameterText.value=JSON.stringify(row?.parameters||{},null,2);visible.value=true}
async function searchScripts(keyword=''){if(!can('automation_script:view'))return;await pageQueryState.run('loadScripts',async current=>{const data=await api.listScripts({keyword,page_size:200});if(current())scripts.value=data?.items||[]})}
async function loadData(){
  return Promise.allSettled([
    pageQueryState.run('loadData',async current=>{
      rows.value=[];total.value=null;loading.value=true
      try{const data=await api.listJobs({page:page.value,page_size:pageSize.value});if(!current())return;rows.value=data?.items||[];total.value=data?.total??null}
      finally{if(current())loading.value=false}
    }),
    pageQueryState.run('loadScripts',async current=>{if(!can('automation_script:view'))return;scripts.value=[];const data=await api.listScripts({page_size:100});if(current())scripts.value=data?.items||[]}),
  ])
}
async function save(){
 if(!form.name.trim()||!form.script_id){ElMessage.warning('请填写作业名称并选择脚本');return}
 let parameters,target_scope
 try{parameters=JSON.parse(parameterText.value||'{}');target_scope=advancedScope.value?JSON.parse(scopeText.value):{resource_ids:targetIds.value};if(!parameters||Array.isArray(parameters)||typeof parameters!=='object'||!target_scope||Array.isArray(target_scope)||typeof target_scope!=='object')throw Error()}catch{ElMessage.warning('参数和目标范围必须是有效 JSON 对象');return}
 if(!advancedScope.value&&!targetIds.value.length){ElMessage.warning('请选择目标主机');return}

 return actions.run('save', async () => {
const payload=Object.fromEntries(['name','job_type','script_id','template_id','strategy','batch_size','timeout_seconds','retry_count','require_approval','status'].map(key=>[key,form[key]]));payload.target_scope=target_scope;payload.parameters=parameters;if(form.id)await api.updateJob(form.id,payload);else if(form.template_id){const {job_type,status,template_id,...overrides}=payload;await api.instantiateTemplate(form.template_id,overrides)}else await api.createJob(payload);ElMessage.success('保存成功');visible.value=false;if(route.query.template_id)router.replace({query:{...route.query,template_id:undefined}});loadData()
 })
}
async function remove(row){
 return actions.run('remove', async () => {
await ElMessageBox.confirm(`确认删除作业 ${row.name}？`,'删除作业',{type:'warning'});await api.deleteJob(row.id);ElMessage.success('已删除');loadData()
 })
}
async function run(row){
 return actions.run('run', async () => {
await ElMessageBox.confirm(`执行作业 ${row.name}？`,'执行作业',{type:'warning',confirmButtonText:'执行',cancelButtonText:'取消'});await api.execute({job_id:row.id});ElMessage.success('执行记录已创建');if(can('automation_execution:view'))router.push({path:'/automation/executions',query:{job_id:row.id}})
 })
}
function rowActions(row){return[{label:'执行',icon:VideoPlay,pinned:true,type:'primary',show:can('automation_execution:execute'),disabled:!!busy.value||row.status!=='active',onClick:()=>run(row)},{label:'编辑',icon:Edit,show:can('automation_job:edit'),type:'primary',disabled:!!busy.value,onClick:()=>openDialog(row)},{label:'删除',icon:Delete,show:can('automation_job:delete'),type:'danger',disabled:!!busy.value,onClick:()=>remove(row)}]}
async function fromTemplate(){const id=Number(route.query.template_id);if(!Number.isSafeInteger(id)||id<=0||!can('automation_job:edit')||!can('automation_template:view'))return;await pageQueryState.run('loadTemplate',async current=>{const template=await api.getTemplate(id);if(!current())return;if(!template.enabled){ElMessage.warning('模板已停用');return}openDialog({...template.config?.job||template.config,id:null,name:`${template.name}作业`,template_id:id,status:'draft'})})}
watch(()=>route.query.template_id,fromTemplate)
onMounted(()=>{loadData();fromTemplate()})
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
