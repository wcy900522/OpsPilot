<template>
  <div class="page ui-workbench">
    <PageHeader title="日志源管理" description="统一管理 Linux、Windows、Kubernetes 与应用日志源，配置后进入对应数据源检索。" icon="Document" accent="var(--color-primary)"><template #actions><el-button v-if="can('log:manage')" type="primary" :icon="Plus" :disabled="!!busy" @click="openDialog()">新增日志源</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <p v-if="pageQueryState.panel('loadProviders').hasData && !pageQueryState.panel('loadProviders').error && !providers.length" class="setup-note">尚未接入日志数据源。先配置并测试数据源，再创建日志源和检索日志。<router-link v-if="can('log_provider:manage')" to="/log-center/settings">配置日志数据源 →</router-link><span v-else>请联系日志管理员完成接入。</span></p>
    <DataTableCard>
      <ListFilterBar>
        <el-select :model-value="selectedType" clearable placeholder="全部日志源类型" aria-label="日志源类型" @change="changeType"><el-option v-for="(label,type) in sourceTypes" :key="type" :label="label" :value="type" /></el-select>
      </ListFilterBar>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无日志源">
        <el-table-column v-bind="listColumns.name" prop="name" label="名称" />
        <el-table-column prop="source_type" label="类型" width="130" />
        <el-table-column prop="collection_mode" label="采集方式" width="130" />
        <el-table-column prop="path_pattern" label="路径/模式" min-width="260" show-overflow-tooltip />
        <el-table-column prop="enabled" label="启用" width="120"><template #default="{ row }"><el-switch v-model="row.enabled" disabled /></template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作"><template #default="{ row }"><TableActions :actions="rowActions(row)" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无日志源&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="page" :page-size="pageSize" :total="total" :disabled="pageQueryState.panel('loadData').loading || !!pageQueryState.panel('loadData').error" show-total @page-change="value => {page=value;loadData()}" @size-change="value => {pageSize=value;page=1;loadData()}" />
      </template>
    </DataTableCard>
    <el-dialog :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" v-model="visible" :title="form.id ? '编辑日志源' : '新增日志源'" width="680px">
      <QueryFeedback :state="pageQueryState.panel('loadProviders')" /><el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型"><el-select v-model="form.source_type" :disabled="!!form.id"><el-option v-for="(label,type) in sourceTypes" :key="type" :label="label" :value="type" /></el-select></el-form-item>
        <el-form-item label="Provider"><el-select v-model="form.provider_id" clearable filterable><el-option v-for="item in providers" :key="item.id" :label="item.name" :value="item.id" /></el-select></el-form-item>
        <el-form-item label="采集方式"><el-select v-model="form.collection_mode"><el-option label="Provider" value="provider" /><el-option label="Agent" value="agent" /><el-option label="Tail" value="tail" /><el-option label="Journalctl" value="journalctl" /><el-option label="WinRM" value="winrm" /><el-option label="kubectl" value="kubectl" /></el-select></el-form-item>
        <el-form-item label="路径模式"><el-input v-model="form.path_pattern" /></el-form-item>
        <el-form-item label="查询模板"><el-input v-model="form.query_template" type="textarea" :rows="4" /></el-form-item>
        <el-form-item label="启用"><el-switch v-model="form.enabled" /></el-form-item>
      </el-form>
      <template #footer><el-button :disabled="!!busy" @click="visible = false">取消</el-button><el-button type="primary" :disabled="pageQueryState.panel('loadProviders').loading || !!pageQueryState.panel('loadProviders').error" :loading="!!busy" @click="save">保存</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup>
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { useBusyAction } from '@/composables/useBusyAction'
const actions = useBusyAction()
const { busy } = actions

import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Plus, Edit, Delete } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import { usePermission } from '@/composables/usePermission'
const pageQueryState = usePageQuery()
const page=ref(1),pageSize=ref(20),total=ref(null)


const route = useRoute(), router = useRouter()
const { can } = usePermission()
const sourceTypes = { linux: 'Linux', windows: 'Windows', kubernetes: 'Kubernetes', application: '应用', audit: '审计', custom: '自定义' }
const selectedType = computed(() => Object.hasOwn(sourceTypes, String(route.query.source_type || '')) ? String(route.query.source_type) : '')
function changeType(value) { return router.replace({ path: route.path, query: { ...route.query, source_type: value || undefined } }) }
const loading = ref(false)
const visible = ref(false)
const rows = ref([])
const providers = ref([])
const form = reactive({ id: null, provider_id: null, name: '', source_type: 'linux', collection_mode: 'provider', path_pattern: '', query_template: '', enabled: true })
function reset(row) { Object.assign(form, { id: null, provider_id: null, name: '', source_type: selectedType.value || 'custom', collection_mode: 'provider', path_pattern: '', query_template: '', enabled: true }, row || {}) }
function openDialog(row) { reset(row); visible.value = true }
async function loadData(){
  return Promise.allSettled([
    pageQueryState.run('loadData',async current=>{
      rows.value=[];total.value=null;loading.value=true
      try{const data=await api.listSources({source_type:selectedType.value || undefined,page:page.value,page_size:pageSize.value});if(!current())return;rows.value=data?.items||[];total.value=data?.total??null}
      finally{if(current())loading.value=false}
    }),
    pageQueryState.run('loadProviders',async current=>{providers.value=[];const data=await api.listProviders({page_size:100});if(current())providers.value=data?.items||[]}),
  ])
}
async function save() {
 if(!form.name.trim()){ElMessage.warning('请填写日志源名称');return}
 if(form.collection_mode==='provider'&&!form.provider_id){ElMessage.warning('请选择日志数据源');return}

 return actions.run('save', async () => {

  const payload = { ...form }; delete payload.id
  if (form.id) await api.updateSource(form.id, payload); else await api.createSource(payload)
  ElMessage.success('保存成功'); visible.value = false; loadData()

 })
}
async function remove(row) {
 return actions.run('remove', async () => {
 await ElMessageBox.confirm(`确认删除日志源 ${row.name}？`, '删除日志源', { type: 'warning' }); await api.deleteSource(row.id); ElMessage.success('已删除'); loadData()
 })
}
const rowActions = (row) => [
  { label: '检索日志', type: 'primary', pinned: true, disabled: !row.provider_id, onClick: () => router.push({ name: 'LogSearch', query: { provider_id: row.provider_id, query: row.query_template || undefined } }) },
  ...(can('log:manage') ? [
    { label: '编辑', icon: Edit, disabled:!!busy.value,onClick: () => openDialog(row), type: 'primary' },
    { label: '删除', icon: Delete, disabled:!!busy.value,onClick: () => remove(row), type: 'danger' },
  ] : []),
]
watch(() => route.query.source_type, () => {page.value=1;loadData()})
onMounted(loadData)
</script>

<style scoped>
.setup-note{padding:14px 16px;border:1px solid var(--border-color);line-height:1.8;font-size:13px;color:var(--text-secondary)}.setup-note a,.setup-note span{display:block}.setup-note a{color:var(--color-primary)}
.page { color: var(--text-secondary); }
.head { display: flex; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
h2 { margin: 0; font-size: 22px; } p { margin: 6px 0 0; color: var(--text-tertiary); }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
