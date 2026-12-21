<template>
  <div class="page ui-workbench">
    <PageHeader :title="(route.meta.title || 'Script仓库')" :description="&quot;管理脚本版本与风险级别，选择 CMDB 服务器后提交执行。&quot;" icon="Operation" accent="var(--color-primary)"><template #actions><el-button v-if="can('automation_script:edit')" type="primary" :icon="Plus" :disabled="!!busy" @click="openDialog()">新增脚本</el-button></template></PageHeader>
    <SetupGuide v-if="!rows.length && !loading && !pageQueryState.error" title="准备自动化脚本" description="创建脚本并维护版本与风险等级。随后直接选择授权主机执行，或在作业工作台保存重复使用的参数与审批策略。"/><QueryFeedback :state="pageQueryState" />
    <DataTableCard>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无脚本">
        <el-table-column v-bind="listColumns.name" prop="name" label="名称" /><el-table-column prop="script_type" label="类型" width="120" /><el-table-column prop="version" label="版本" width="110" /><el-table-column v-bind="listColumns.status" prop="risk_level" label="风险" /><el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作"><template #default="{ row }"><TableActions :actions="rowActions(row)" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无脚本&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="page" :page-size="pageSize" :total="total" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => {page=value;loadData()}" @size-change="value => {pageSize=value;page=1;loadData()}" />
      </template>
    </DataTableCard>
    <el-dialog :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" v-model="visible" :title="form.id ? '编辑脚本' : '新增脚本'" width="min(760px,94vw)">
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型"><el-select v-model="form.script_type"><el-option label="Shell" value="shell" /><el-option label="Python" value="python" /><el-option label="PowerShell" value="powershell" /><el-option label="Ansible" value="ansible" /><el-option label="CMD" value="cmd" /><el-option label="SQL" value="sql" /><el-option label="K8S Job" value="kubernetes_job" /></el-select></el-form-item>
        <el-form-item label="风险"><el-select v-model="form.risk_level"><el-option label="normal" value="normal" /><el-option label="high" value="high" /><el-option label="critical" value="critical" /></el-select></el-form-item>
        <el-form-item label="内容"><el-input v-model="form.content" type="textarea" :rows="12" spellcheck="false" /></el-form-item>
      </el-form>
      <template #footer><el-button :disabled="!!busy" @click="visible=false">取消</el-button><el-button type="primary" :loading="!!busy" @click="save">保存</el-button></template>
    </el-dialog>
    <el-dialog :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" v-model="execVisible" title="执行脚本" width="min(560px,94vw)">
      <el-form label-width="110px"><el-form-item label="目标主机"><ResourcePicker v-model="targetIds" /></el-form-item></el-form>
      <template #footer><el-button @click="execVisible=false">取消</el-button><el-button type="primary" :loading="!!busy" @click="submitExecution">执行</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ResourcePicker from '@/components/common/ResourcePicker.vue'
import SetupGuide from '@/components/common/SetupGuide.vue'
import { usePermission } from '@/composables/usePermission'
const {can}=usePermission()
import { useBusyAction } from '@/composables/useBusyAction'
const actions = useBusyAction()
const { busy } = actions

import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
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

const route=useRoute(), loading=ref(false), visible=ref(false), execVisible=ref(false), rows=ref([]), targetIds=ref([]), selectedScript=ref(null)
const selectedType=computed(()=>String(route.query.type||route.meta.scriptType||''))
const form=reactive({id:null,name:'',script_type:'shell',description:'',content:'',version:'1.0.0',risk_level:'normal',status:'active'})
function openDialog(row){ Object.assign(form,{id:null,name:'',script_type:selectedType.value||'shell',description:'',content:'',version:'1.0.0',risk_level:'normal',status:'active'},row||{}); visible.value=true }
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
  rows.value=[];total.value=null

 loading.value=true; try{ const data=await api.listScripts({script_type:selectedType.value||undefined,page:page.value,page_size:pageSize.value});
 if (!_isCurrentQuery()) return;
 rows.value=data?.items||[];total.value=data?.total??null } finally{ loading.value=false }
  })
}
async function save(){
 if(!form.name.trim()||!form.content.trim()){ElMessage.warning('请填写脚本名称和内容');return}

 return actions.run('save', async () => {
 const payload={...form}; delete payload.id; if(form.id) await api.updateScript(form.id,payload); else await api.createScript(payload); ElMessage.success('保存成功'); visible.value=false; loadData()
 })
}
async function remove(row){
 return actions.run('remove', async () => {
 await ElMessageBox.confirm(`确认删除脚本 ${row.name}？`,'删除脚本',{type:'warning'}); await api.deleteScript(row.id); ElMessage.success('已删除'); loadData()
 })
}
function execute(row){ selectedScript.value=row; targetIds.value=[]; execVisible.value=true }
function rowActions(row){return[{label:'执行',show:can('automation_execution:execute'),icon:VideoPlay,pinned:true,type:'primary',disabled:!!busy.value,onClick:()=>execute(row)},{label:'编辑',show:can('automation_script:edit'),icon:Edit,type:'primary',disabled:!!busy.value,onClick:()=>openDialog(row)},{label:'删除',show:can('automation_script:delete'),icon:Delete,type:'danger',disabled:!!busy.value,onClick:()=>remove(row)}]}
async function submitExecution(){
 return actions.run('submitExecution', async () => {
 if(!targetIds.value.length){ElMessage.warning('请选择目标主机');return};const ids=[...new Set(targetIds.value)]; await api.execute({script_id:selectedScript.value.id,target_scope:{resource_ids:ids},strategy:'parallel'}); ElMessage.success('执行记录已创建'); execVisible.value=false
 })
}
watch(()=>[route.meta.scriptType,route.query.type],()=>{page.value=1;loadData()}); onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
