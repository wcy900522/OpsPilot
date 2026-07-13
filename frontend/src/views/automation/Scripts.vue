<template>
  <div class="page">
    <div class="head"><div><h2>{{ route.meta.title || 'Script仓库' }}</h2><p>脚本真实落库，执行目标必须来自 CMDB 服务器资源</p></div><el-button type="primary" :icon="Plus" @click="openDialog()">新增脚本</el-button></div>
    <section class="panel">
      <el-table v-loading="loading" :data="rows" empty-text="暂无脚本">
        <el-table-column prop="name" label="名称" min-width="160" /><el-table-column prop="script_type" label="类型" width="120" /><el-table-column prop="version" label="版本" width="110" /><el-table-column prop="risk_level" label="风险" width="110" /><el-table-column prop="status" label="状态" width="120" />
        <el-table-column label="操作" width="120"><template #default="{ row }"><TableActions :max="1" :actions="rowActions(row)" /></template></el-table-column>
      </el-table>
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
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Plus, VideoPlay, Edit, Delete } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import TableActions from '@/components/common/TableActions.vue'
const route=useRoute(), loading=ref(false), visible=ref(false), execVisible=ref(false), rows=ref([]), targetText=ref(''), selectedScript=ref(null)
const form=reactive({id:null,name:'',script_type:'shell',description:'',content:'',version:'1.0.0',risk_level:'normal',status:'active'})
function openDialog(row){ Object.assign(form,{id:null,name:'',script_type:route.meta.scriptType||'shell',description:'',content:'',version:'1.0.0',risk_level:'normal',status:'active'},row||{}); visible.value=true }
async function loadData(){ loading.value=true; try{ const data=await api.listScripts({script_type:route.meta.scriptType,page_size:100}); rows.value=data?.items||[] } finally{ loading.value=false } }
async function save(){ const payload={...form}; delete payload.id; if(form.id) await api.updateScript(form.id,payload); else await api.createScript(payload); ElMessage.success('保存成功'); visible.value=false; loadData() }
async function remove(row){ await ElMessageBox.confirm(`确认删除脚本 ${row.name}？`,'删除脚本',{type:'warning'}); await api.deleteScript(row.id); ElMessage.success('已删除'); loadData() }
function execute(row){ selectedScript.value=row; targetText.value=''; execVisible.value=true }
function rowActions(row){return[{label:'执行',icon:VideoPlay,pinned:true,type:'primary',onClick:()=>execute(row)},{label:'编辑',icon:Edit,type:'primary',onClick:()=>openDialog(row)},{label:'删除',icon:Delete,type:'danger',onClick:()=>remove(row)}]}
async function submitExecution(){ const ids=targetText.value.split(',').map(v=>Number(v.trim())).filter(Boolean); await api.execute({script_id:selectedScript.value.id,target_scope:{resource_ids:ids},strategy:'parallel'}); ElMessage.success('执行记录已创建'); execVisible.value=false }
watch(()=>route.meta.scriptType, loadData); onMounted(loadData)
</script>
<style scoped>
.page{color:#dbeafe}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:#94a3b8}.panel{padding:16px;border:1px solid #1f3a5f;border-radius:8px;background:#0b1220}:deep(.el-table){--el-table-bg-color:#0b1220;--el-table-tr-bg-color:#0b1220;--el-table-header-bg-color:#111c31;--el-table-border-color:#1f3a5f;color:#dbeafe}
</style>
