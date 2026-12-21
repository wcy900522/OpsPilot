<template>
  <div class="page ui-workbench">
    <PageHeader :title="(route.meta.title)" :description="&quot;日志源配置来自真实 Provider、Agent、WinRM、kubectl 或文件路径&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Plus" @click="openDialog()">新增日志源</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel">
      <el-table v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无日志源">
        <el-table-column prop="name" label="名称" min-width="160" />
        <el-table-column prop="source_type" label="类型" width="130" />
        <el-table-column prop="collection_mode" label="采集方式" width="130" />
        <el-table-column prop="path_pattern" label="路径/模式" min-width="260" show-overflow-tooltip />
        <el-table-column prop="enabled" label="启用" width="120"><template #default="{ row }"><el-switch v-model="row.enabled" disabled /></template></el-table-column>
        <el-table-column label="操作" width="120"><template #default="{ row }"><TableActions :max="1" :actions="rowActions(row)" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无日志源&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>
    <el-dialog v-model="visible" :title="form.id ? '编辑日志源' : '新增日志源'" width="680px">
      <el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型"><el-input v-model="form.source_type" disabled /></el-form-item>
        <el-form-item label="Provider"><el-select v-model="form.provider_id" clearable filterable><el-option v-for="item in providers" :key="item.id" :label="item.name" :value="item.id" /></el-select></el-form-item>
        <el-form-item label="采集方式"><el-select v-model="form.collection_mode"><el-option label="Provider" value="provider" /><el-option label="Agent" value="agent" /><el-option label="Tail" value="tail" /><el-option label="Journalctl" value="journalctl" /><el-option label="WinRM" value="winrm" /><el-option label="kubectl" value="kubectl" /></el-select></el-form-item>
        <el-form-item label="路径模式"><el-input v-model="form.path_pattern" /></el-form-item>
        <el-form-item label="查询模板"><el-input v-model="form.query_template" type="textarea" :rows="4" /></el-form-item>
        <el-form-item label="启用"><el-switch v-model="form.enabled" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="visible = false">取消</el-button><el-button type="primary" @click="save">保存</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Plus, Edit, Delete } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const route = useRoute()
const loading = ref(false)
const visible = ref(false)
const rows = ref([])
const providers = ref([])
const form = reactive({ id: null, provider_id: null, name: '', source_type: 'linux', collection_mode: 'provider', path_pattern: '', query_template: '', enabled: true })
function reset(row) { Object.assign(form, { id: null, provider_id: null, name: '', source_type: route.meta.sourceType || 'custom', collection_mode: 'provider', path_pattern: '', query_template: '', enabled: true }, row || {}) }
function openDialog(row) { reset(row); visible.value = true }
async function loadData() {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const [sourcePage, providerPage] = await Promise.all([api.listSources({ source_type: route.meta.sourceType, page_size: 100 }), api.listProviders({ page_size: 100 })])
 if (!_isCurrentQuery()) return;

    rows.value = sourcePage?.items || []
    providers.value = providerPage?.items || []
  } finally { loading.value = false }

  })
}
async function save() {
  const payload = { ...form }; delete payload.id
  if (form.id) await api.updateSource(form.id, payload); else await api.createSource(payload)
  ElMessage.success('保存成功'); visible.value = false; loadData()
}
async function remove(row) { await ElMessageBox.confirm(`确认删除日志源 ${row.name}？`, '删除日志源', { type: 'warning' }); await api.deleteSource(row.id); ElMessage.success('已删除'); loadData() }
const rowActions = (row) => [
  { label: '编辑', icon: Edit, onClick: () => openDialog(row), type: 'primary', pinned: true },
  { label: '删除', icon: Delete, onClick: () => remove(row), type: 'danger' },
]
watch(() => route.meta.sourceType, loadData)
onMounted(loadData)
</script>

<style scoped>
.page { color: var(--text-secondary); }
.head { display: flex; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
h2 { margin: 0; font-size: 22px; } p { margin: 6px 0 0; color: var(--text-tertiary); }
.panel { padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
