<template>
  <div class="page ui-workbench">
    <PageHeader :title="(route.meta.title || 'Script仓库')" :description="&quot;脚本真实落库，执行目标必须来自 CMDB 服务器资源&quot;" icon="Operation" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Plus" @click="openDialog()">新增脚本</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel">
      <el-table v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无脚本">
        <el-table-column prop="name" label="名称" min-width="160" /><el-table-column prop="script_type" label="类型" width="120" /><el-table-column prop="version" label="版本" width="110" /><el-table-column prop="risk_level" label="风险" width="110" /><el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column label="操作" width="120"><template #default="{ row }"><TableActions :max="1" :actions="rowActions(row)" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无脚本&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>
    <el-dialog v-model="visible" :title="form.id ? '编辑脚本' : '新增脚本'" width="760px">
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型"><el-select v-model="form.script_type"><el-option label="Shell" value="shell" /><el-option label="Python" value="python" /><el-option label="PowerShell" value="powershell" /><el-option label="Ansible" value="ansible" /><el-option label="CMD" value="cmd" /><el-option label="SQL" value="sql" /><el-option label="K8S Job" value="kubernetes_job" /></el-select></el-form-item>
        <el-form-item label="风险"><el-select v-model="form.risk_level"><el-option label="normal" value="normal" /><el-option label="high" value="high" /><el-option label="critical" value="critical" /></el-select></el-form-item>
        <el-form-item label="内容"><el-input v-model="form.content" type="textarea" :rows="12" spellcheck="false" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="visible=false">取消</el-button><el-button type="primary" @click="save">保存</el-button></template>
    </el-dialog>
    <el-dialog v-model="execVisible" title="执行脚本" width="560px">
      <el-form label-width="110px"><el-form-item label="资源ID"><el-input v-model="targetText" placeholder="多个ID用英文逗号分隔" /></el-form-item></el-form>
      <template #footer><el-button @click="execVisible=false">取消</el-button><el-button type="primary" @click="submitExecution">执行</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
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
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()

const route=useRoute(), loading=ref(false), visible=ref(false), execVisible=ref(false), rows=ref([]), targetText=ref(''), selectedScript=ref(null)
const selectedType=computed(()=>String(route.query.type||route.meta.scriptType||''))
const form=reactive({id:null,name:'',script_type:'shell',description:'',content:'',version:'1.0.0',risk_level:'normal',status:'active'})
function openDialog(row){ Object.assign(form,{id:null,name:'',script_type:selectedType.value||'shell',description:'',content:'',version:'1.0.0',risk_level:'normal',status:'active'},row||{}); visible.value=true }
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
 loading.value=true; try{ const data=await api.listScripts({script_type:selectedType.value||undefined,page_size:100});
 if (!_isCurrentQuery()) return;
 rows.value=data?.items||[] } finally{ loading.value=false } 
  })
}
async function save(){ const payload={...form}; delete payload.id; if(form.id) await api.updateScript(form.id,payload); else await api.createScript(payload); ElMessage.success('保存成功'); visible.value=false; loadData() }
async function remove(row){ await ElMessageBox.confirm(`确认删除脚本 ${row.name}？`,'删除脚本',{type:'warning'}); await api.deleteScript(row.id); ElMessage.success('已删除'); loadData() }
function execute(row){ selectedScript.value=row; targetText.value=''; execVisible.value=true }
function rowActions(row){return[{label:'执行',icon:VideoPlay,pinned:true,type:'primary',onClick:()=>execute(row)},{label:'编辑',icon:Edit,type:'primary',onClick:()=>openDialog(row)},{label:'删除',icon:Delete,type:'danger',onClick:()=>remove(row)}]}
async function submitExecution(){ const ids=targetText.value.split(',').map(v=>Number(v.trim())).filter(Boolean); await api.execute({script_id:selectedScript.value.id,target_scope:{resource_ids:ids},strategy:'parallel'}); ElMessage.success('执行记录已创建'); execVisible.value=false }
watch(()=>[route.meta.scriptType,route.query.type], loadData); onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
