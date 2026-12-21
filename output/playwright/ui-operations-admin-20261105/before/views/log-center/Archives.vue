<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;日志归档&quot;" :description="&quot;创建按时间范围归档到 OSS/COS/MinIO/NAS 的真实任务记录&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Plus" @click="openDialog">新增归档</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel">
      <el-table v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无归档任务">
        <el-table-column prop="name" label="名称" min-width="180" />
        <el-table-column prop="storage_type" label="存储" width="110" />
        <el-table-column prop="compression" label="压缩" width="110" />
        <el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column prop="storage_path" label="路径" min-width="160" show-overflow-tooltip />
        <el-table-column prop="created_at" label="创建时间" width="170" />
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无归档任务&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>
    <el-dialog v-model="visible" title="新增归档" width="620px">
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="Provider"><el-select v-model="form.provider_id" clearable><el-option v-for="item in providers" :key="item.id" :label="item.name" :value="item.id" /></el-select></el-form-item>
        <el-form-item label="存储类型"><el-select v-model="form.storage_type"><el-option label="OSS" value="oss" /><el-option label="COS" value="cos" /><el-option label="MinIO" value="minio" /><el-option label="NAS" value="nas" /></el-select></el-form-item>
        <el-form-item label="压缩"><el-select v-model="form.compression"><el-option label="tar.gz" value="tar.gz" /><el-option label="gzip" value="gzip" /><el-option label="zip" value="zip" /></el-select></el-form-item>
        <el-form-item label="存储路径"><el-input v-model="form.storage_path" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="visible=false">取消</el-button><el-button type="primary" @click="save">保存</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
import { ElMessage } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { Plus } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()

const loading=ref(false), visible=ref(false), rows=ref([]), providers=ref([])
const form=reactive({name:'',provider_id:null,storage_type:'nas',compression:'tar.gz',storage_path:''})
function openDialog(){ Object.assign(form,{name:'',provider_id:null,storage_type:'nas',compression:'tar.gz',storage_path:''}); visible.value=true }
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
 loading.value=true; try{ const [a,p]=await Promise.all([api.listArchives({page_size:100}),api.listProviders({page_size:100})]);
 if (!_isCurrentQuery()) return;
 rows.value=a?.items||[]; providers.value=p?.items||[] } finally{ loading.value=false } 
  })
}
async function save(){ await api.createArchive({...form}); ElMessage.success('保存成功'); visible.value=false; loadData() }
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
