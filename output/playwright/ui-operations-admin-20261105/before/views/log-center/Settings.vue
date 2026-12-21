<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;日志配置&quot;" :description="&quot;配置 Elasticsearch、OpenSearch、Loki、Graylog Provider&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Plus" @click="openDialog()">新增Provider</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel">
      <el-table v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无Provider">
        <el-table-column prop="name" label="名称" min-width="150" /><el-table-column prop="provider_type" label="类型" width="140" /><el-table-column prop="base_url" label="地址" min-width="260" show-overflow-tooltip /><el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column label="操作" width="120"><template #default="{ row }"><TableActions :max="1" :actions="rowActions(row)" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无Provider&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>
    <el-dialog v-model="visible" :title="form.id ? '编辑Provider' : '新增Provider'" width="680px">
      <el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型"><el-select v-model="form.provider_type" :disabled="!!form.id"><el-option label="Elasticsearch" value="elasticsearch" /><el-option label="OpenSearch" value="opensearch" /><el-option label="Loki" value="loki" /><el-option label="Graylog" value="graylog" /></el-select></el-form-item>
        <el-form-item label="地址"><el-input v-model="form.base_url" /></el-form-item>
        <el-form-item label="索引模式"><el-input v-model="form.index_pattern" /></el-form-item>
        <el-form-item label="认证"><el-select v-model="form.auth_type"><el-option label="无" value="none" /><el-option label="Basic" value="basic" /><el-option label="Bearer" value="bearer" /></el-select></el-form-item>
        <el-form-item v-if="form.auth_type==='basic'" label="用户名"><el-input v-model="form.username" /></el-form-item>
        <el-form-item v-if="form.auth_type==='basic'" label="密码"><el-input v-model="form.password" type="password" show-password /></el-form-item>
        <el-form-item v-if="form.auth_type==='bearer'" label="Token"><el-input v-model="form.token" type="password" show-password /></el-form-item>
        <el-form-item label="校验TLS"><el-switch v-model="form.verify_tls" /></el-form-item><el-form-item label="启用"><el-switch v-model="form.enabled" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="visible=false">取消</el-button><el-button type="primary" @click="save">保存</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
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
 loading.value=true; try{ const data=await api.listProviders({page_size:100});
 if (!_isCurrentQuery()) return;
 rows.value=data?.items||[] } finally{ loading.value=false } 
  })
}
async function save(){ const payload={...form}; delete payload.id; if(!payload.password) delete payload.password; if(!payload.token) delete payload.token; if(form.id) await api.updateProvider(form.id,payload); else await api.createProvider(payload); ElMessage.success('保存成功'); visible.value=false; loadData() }
async function test(row){ await api.testProvider(row.id); ElMessage.success('连接成功'); loadData() }
async function remove(row){ await ElMessageBox.confirm(`确认删除Provider ${row.name}？`,'删除Provider',{type:'warning'}); await api.deleteProvider(row.id); ElMessage.success('已删除'); loadData() }
const rowActions = (row) => [
  { label: '测试', icon: Connection, onClick: () => test(row), type: 'primary', pinned: true },
  { label: '编辑', icon: Edit, onClick: () => openDialog(row), type: 'primary' },
  { label: '删除', icon: Delete, onClick: () => remove(row), type: 'danger' },
]
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
