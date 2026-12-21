<template>
  <div class="page ui-workbench">
    <PageHeader :title="(route.meta.title || '模板管理')" :description="&quot;巡检、自动修复、自动发布等模板配置真实落库&quot;" icon="Operation" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Plus" @click="openDialog">新增模板</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel"><el-table v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无模板"><el-table-column prop="name" label="名称" min-width="180"/><el-table-column prop="template_type" label="类型" width="110"/><el-table-column prop="enabled" label="启用" width="120"><template #default="{row}"><el-switch v-model="row.enabled" disabled/></template></el-table-column><el-table-column prop="created_at" label="创建时间" width="170"/><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无模板&quot;" @retry="pageQueryState.retry" /></template></el-table></section>
    <el-dialog v-model="visible" title="新增模板" width="680px"><el-form label-width="100px"><el-form-item label="名称"><el-input v-model="form.name"/></el-form-item><el-form-item label="类型"><el-input v-model="form.template_type"/></el-form-item><el-form-item label="配置JSON"><el-input v-model="configText" type="textarea" :rows="8"/></el-form-item><el-form-item label="启用"><el-switch v-model="form.enabled"/></el-form-item></el-form><template #footer><el-button @click="visible=false">取消</el-button><el-button type="primary" @click="save">保存</el-button></template></el-dialog>
  </div>
</template>
<script setup>
import { ElMessage } from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Plus } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()

const route=useRoute(), loading=ref(false), visible=ref(false), rows=ref([]), configText=ref('{}')
const selectedType=computed(()=>String(route.query.type||route.meta.templateType||''))
const form=reactive({name:'',template_type:'inspection',description:'',enabled:true})
function openDialog(){Object.assign(form,{name:'',template_type:selectedType.value||'inspection',description:'',enabled:true});configText.value='{}';visible.value=true}
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
loading.value=true;try{const data=await api.listTemplates({page_size:100});
 if (!_isCurrentQuery()) return;
rows.value=(data?.items||[]).filter(i=>!selectedType.value||i.template_type===selectedType.value)}finally{loading.value=false}
  })
}
async function save(){let config;try{config=JSON.parse(configText.value||'{}')}catch{ElMessage.error('配置JSON格式不正确');return}await api.createTemplate({...form,config});ElMessage.success('保存成功');visible.value=false;loadData()}
watch(()=>[route.meta.templateType,route.query.type],loadData);onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
