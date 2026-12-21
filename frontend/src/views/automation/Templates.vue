<template>
  <div class="page ui-workbench">
    <PageHeader :title="(route.meta.title || '模板管理')" :description="&quot;管理巡检、自动修复与发布场景的模板配置。&quot;" icon="Operation" accent="var(--color-primary)"><template #actions><el-button v-if="can('automation_template:edit')" type="primary" :icon="Plus" :disabled="!!busy" @click="openDialog()">新增模板</el-button></template></PageHeader>
<SetupGuide title="使用指引" description="场景模板保存可重复使用的作业蓝图。生成草稿作业后选择授权主机、确认参数，再启用执行。"/>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard><el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无模板"><el-table-column v-bind="listColumns.name" prop="name" label="名称"/><el-table-column prop="template_type" label="类型" width="110"/><el-table-column prop="enabled" label="启用" width="120"><template #default="{row}"><el-switch v-model="row.enabled" disabled/></template></el-table-column><el-table-column v-bind="listColumns.actionWide" label="操作"><template #default="{row}"><TableActions :actions="[
        { label: '生成草稿作业', type: 'primary', show: can('automation_job:edit') && can('automation_job:view'), disabled: !row.enabled, onClick: () => router.push({path:'/automation/jobs',query:{template_id:row.id}}) },
        { label: '编辑', show: can('automation_template:edit'), onClick: () => openDialog(row) },
        { label: '删除', type: 'danger', show: can('automation_template:delete'), onClick: () => remove(row) },
      ]" /></template></el-table-column><el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间"/><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无模板&quot;" @retry="pageQueryState.retry" /></template></el-table>
    <template #footer>
      <ListPagination :page="page" :page-size="pageSize" :total="total" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => {page=value;loadData()}" @size-change="value => {pageSize=value;page=1;loadData()}" />
    </template></DataTableCard>
    <el-dialog :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" v-model="visible" :title="editingId?'编辑模板':'新增模板'" width="min(680px,94vw)"><el-form label-width="100px"><el-form-item label="名称"><el-input v-model="form.name"/></el-form-item><el-form-item label="类型"><el-input v-model="form.template_type"/></el-form-item><el-alert title="模板保存作业蓝图；在列表生成草稿后选择主机并确认参数。支持 job 下的脚本、目标、参数和执行策略。" type="info" :closable="false"/><el-form-item label="配置方式"><el-switch @change="switchConfigMode" v-model="advancedConfig" active-text="高级 JSON" inactive-text="表单"/></el-form-item><template v-if="!advancedConfig"><el-form-item label="脚本" required><el-select v-model="blueprint.script_id" filterable remote :remote-method="searchScripts"><el-option v-if="blueprint.script_id && !scripts.some(item=>item.id===blueprint.script_id)" :value="blueprint.script_id" :label="`脚本 #${blueprint.script_id}`"/><el-option v-for="script in scripts" :key="script.id" :value="script.id" :label="script.name"/></el-select></el-form-item><el-form-item label="执行策略"><el-select v-model="blueprint.strategy"><el-option v-for="value in ['serial','parallel','batch','rolling']" :key="value" :value="value" :label="value"/></el-select></el-form-item><el-form-item label="超时（秒）"><el-input-number v-model="blueprint.timeout_seconds" :min="1" :max="86400"/></el-form-item><el-form-item label="需要审批"><el-switch v-model="blueprint.require_approval"/></el-form-item></template><el-form-item v-if="advancedConfig" label="配置JSON"><el-input v-model="configText" type="textarea" :rows="8"/></el-form-item><el-form-item label="启用"><el-switch v-model="form.enabled"/></el-form-item></el-form><template #footer><el-button :disabled="!!busy" @click="visible=false">取消</el-button><el-button type="primary" :loading="!!busy" @click="save">保存</el-button></template></el-dialog>

  </div>
</template>
<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import SetupGuide from '@/components/common/SetupGuide.vue'
import { useBusyAction } from '@/composables/useBusyAction'
const actions = useBusyAction()
const { busy } = actions

import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { usePermission } from '@/composables/usePermission'
import { Plus } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()
const page=ref(1), pageSize=ref(20), total=ref(null)

const router=useRouter(), {can}=usePermission(), route=useRoute(), loading=ref(false), visible=ref(false), rows=ref([]), configText=ref('{}')
const selectedType=computed(()=>String(route.query.type||route.meta.templateType||''))
const editingId=ref(null),advancedConfig=ref(false),scripts=ref([]),blueprint=reactive({script_id:null,strategy:'parallel',timeout_seconds:600,require_approval:true})
async function searchScripts(keyword=''){if(!can('automation_script:view'))return;await pageQueryState.run('scripts',async current=>{const data=await api.listScripts({keyword,page_size:200});if(current())scripts.value=data?.items||[]})}
const form=reactive({name:'',template_type:'inspection',description:'',enabled:true})
function openDialog(row){editingId.value=row?.id||null;Object.assign(form,{name:'',template_type:selectedType.value||'inspection',description:'',enabled:true},row||{});delete form.id;delete form.config;configText.value=JSON.stringify(row?.config||{job:{target_scope:{resource_ids:[]}}},null,2);Object.assign(blueprint,{script_id:null,strategy:'parallel',timeout_seconds:600,require_approval:true},row?.config?.job||row?.config||{});advancedConfig.value=!!row||!can('automation_script:view');visible.value=true;searchScripts()}
function switchConfigMode(advanced){if(advanced)configText.value=JSON.stringify({job:{...JSON.parse(configText.value||'{}').job||JSON.parse(configText.value||'{}'),script_id:blueprint.script_id,strategy:blueprint.strategy,timeout_seconds:blueprint.timeout_seconds,require_approval:blueprint.require_approval,target_scope:blueprint.target_scope||{resource_ids:[]}}},null,2);else{try{const parsed=JSON.parse(configText.value);Object.assign(blueprint,parsed.job||parsed)}catch{advancedConfig.value=true;ElMessage.warning('请先修正 JSON 配置')}}}
async function remove(row){return actions.run('remove',async()=>{await ElMessageBox.confirm(`确认删除模板 ${row.name}？已生成的作业保留原配置。`,'删除模板',{type:'warning'});await api.deleteTemplate(row.id);loadData()})}
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
  rows.value=[];total.value=null

loading.value=true;try{const data=await api.listTemplates({page:page.value,page_size:pageSize.value,template_type:selectedType.value||undefined});
 if (!_isCurrentQuery()) return;
rows.value=data?.items||[];total.value=data?.total??null}finally{loading.value=false}
  })
}
async function save(){
 if(!form.name.trim()||!form.template_type.trim()){ElMessage.warning('请填写模板名称和类型');return}

 return actions.run('save', async () => {
let config;if(!advancedConfig.value&&!blueprint.script_id){ElMessage.warning('请选择脚本');return}try{config=advancedConfig.value?JSON.parse(configText.value||'{}'):{job:{...JSON.parse(configText.value||'{}').job||JSON.parse(configText.value||'{}'),script_id:blueprint.script_id,strategy:blueprint.strategy,timeout_seconds:blueprint.timeout_seconds,require_approval:blueprint.require_approval,target_scope:blueprint.target_scope||{resource_ids:[]}}}}catch{ElMessage.error('配置JSON格式不正确');return}if(!config||Array.isArray(config)||typeof config!=='object'){ElMessage.warning('模板配置必须是 JSON 对象');return}const payload={name:form.name,template_type:form.template_type,description:form.description,enabled:form.enabled,config};if(editingId.value)await api.updateTemplate(editingId.value,payload);else await api.createTemplate(payload);ElMessage.success('保存成功');visible.value=false;loadData()
 })
}
watch(()=>[route.meta.templateType,route.query.type],()=>{page.value=1;loadData()});onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
