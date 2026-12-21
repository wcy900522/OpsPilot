<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;日志配置&quot;" :description="&quot;配置 Elasticsearch、OpenSearch、Loki、Graylog Provider&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Plus" :disabled="!!busy" @click="openDialog()">新增数据源</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无Provider">
        <el-table-column v-bind="listColumns.name" prop="name" label="名称" /><el-table-column prop="provider_type" label="类型" width="140" /><el-table-column prop="base_url" label="地址" min-width="260" show-overflow-tooltip /><el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作"><template #default="{ row }"><TableActions :actions="rowActions(row)" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无Provider&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </DataTableCard>
    <el-dialog :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" v-model="visible" :title="form.id ? '编辑数据源' : '新增数据源'" width="680px">
      <el-form class="grouped-form" label-width="110px">
        <h3 class="form-section-title">数据源连接</h3>
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型"><el-select v-model="form.provider_type" :disabled="!!form.id"><el-option label="Elasticsearch" value="elasticsearch" /><el-option label="OpenSearch" value="opensearch" /><el-option label="Loki" value="loki" /><el-option label="Graylog" value="graylog" /></el-select></el-form-item>
        <el-form-item label="地址"><el-input v-model="form.base_url" /></el-form-item>
        <el-form-item label="索引模式"><el-input v-model="form.index_pattern" /></el-form-item>
        <h3 class="form-section-title">认证与连接状态</h3>
        <el-form-item label="认证"><el-select v-model="form.auth_type"><el-option label="无" value="none" /><el-option label="Basic" value="basic" /><el-option label="Bearer" value="bearer" /></el-select></el-form-item>
        <el-form-item v-if="form.auth_type==='basic'" label="用户名"><el-input v-model="form.username" /></el-form-item>
        <el-form-item v-if="form.auth_type==='basic'" label="密码"><el-input v-model="form.password" type="password" show-password /></el-form-item>
        <el-form-item v-if="form.auth_type==='bearer'" label="Token"><el-input v-model="form.token" type="password" show-password /></el-form-item>
        <el-form-item label="校验TLS"><el-switch v-model="form.verify_tls" /></el-form-item><el-form-item label="启用"><el-switch v-model="form.enabled" /></el-form-item>
      </el-form>
      <template #footer><el-button :disabled="!!busy" @click="visible=false">取消</el-button><el-button type="primary" :loading="!!busy" @click="save">保存</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { useBusyAction } from '@/composables/useBusyAction'
const actions = useBusyAction()
const { busy } = actions

import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { Plus, Connection, Edit, Delete } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()

const loading=ref(false), visible=ref(false), rows=ref([])
const form=reactive({id:null,name:'',provider_type:'elasticsearch',base_url:'',auth_type:'none',username:'',password:'',token:'',index_pattern:'',verify_tls:true,enabled:true})
function openDialog(row){ Object.assign(form,{id:null,name:'',provider_type:'elasticsearch',base_url:'',auth_type:'none',username:'',password:'',token:'',index_pattern:'',verify_tls:true,enabled:true},row||{},{password:'',token:''}); visible.value=true }
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
  rows.value=[]

 loading.value=true; try{ const data=await api.listProviders({page_size:100});
 if (!_isCurrentQuery()) return;
 rows.value=data?.items||[] } finally{ loading.value=false }
  })
}
async function save(){
 if(!form.name.trim()||!/^https?:\/\//i.test(form.base_url.trim())){ElMessage.warning('请填写数据源名称和有效的 HTTP(S) 地址');return}

 return actions.run('save', async () => {
 const payload={...form}; delete payload.id; if(!payload.password) delete payload.password; if(!payload.token) delete payload.token; if(form.id) await api.updateProvider(form.id,payload); else await api.createProvider(payload); ElMessage.success('保存成功'); visible.value=false; loadData()
 })
}
async function test(row){
 return actions.run('test', async () => {
 await api.testProvider(row.id); ElMessage.success('连接成功'); loadData()
 })
}
async function remove(row){
 return actions.run('remove', async () => {
 await ElMessageBox.confirm(`确认删除数据源 ${row.name}？`,'删除数据源',{type:'warning'}); await api.deleteProvider(row.id); ElMessage.success('已删除'); loadData()
 })
}
const rowActions = (row) => [
  { label: '测试', icon: Connection, disabled:!!busy.value,onClick: () => test(row), type: 'primary', pinned: true },
  { label: '编辑', icon: Edit, disabled:!!busy.value,onClick: () => openDialog(row), type: 'primary' },
  { label: '删除', icon: Delete, disabled:!!busy.value,onClick: () => remove(row), type: 'danger' },
]
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
