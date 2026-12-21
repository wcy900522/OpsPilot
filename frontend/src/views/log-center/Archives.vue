<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;日志归档&quot;" :description="&quot;查看日志归档结果，配置存储位置并创建归档任务。&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Plus" :disabled="!!busy" @click="openDialog">新增归档</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无归档任务">
        <el-table-column v-bind="listColumns.name" prop="name" label="名称" />
        <el-table-column prop="storage_type" label="存储" width="110" />
        <el-table-column prop="compression" label="压缩" width="110" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column prop="storage_path" label="路径" min-width="160" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间" />
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无归档任务&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="page" :page-size="pageSize" :total="total" :disabled="pageQueryState.panel('loadData').loading || !!pageQueryState.panel('loadData').error" show-total @page-change="value => {page=value;loadData()}" @size-change="value => {pageSize=value;page=1;loadData()}" />
      </template>
    </DataTableCard>
    <el-dialog :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" v-model="visible" title="新增归档" width="620px">
      <QueryFeedback :state="pageQueryState.panel('loadProviders')" /><el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="Provider"><el-select v-model="form.provider_id" clearable><el-option v-for="item in providers" :key="item.id" :label="item.name" :value="item.id" /></el-select></el-form-item>
        <el-form-item label="存储类型"><el-select v-model="form.storage_type"><el-option label="OSS" value="oss" /><el-option label="COS" value="cos" /><el-option label="MinIO" value="minio" /><el-option label="NAS" value="nas" /></el-select></el-form-item>
        <el-form-item label="压缩"><el-select v-model="form.compression"><el-option label="tar.gz" value="tar.gz" /><el-option label="gzip" value="gzip" /><el-option label="zip" value="zip" /></el-select></el-form-item>
        <el-form-item label="存储路径"><el-input v-model="form.storage_path" /></el-form-item>
      </el-form>
      <template #footer><el-button :disabled="!!busy" @click="visible=false">取消</el-button><el-button type="primary" :disabled="pageQueryState.panel('loadProviders').loading || !!pageQueryState.panel('loadProviders').error" :loading="!!busy" @click="save">保存</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { useBusyAction } from '@/composables/useBusyAction'
const actions = useBusyAction()
const { busy } = actions

import { ElMessage } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { Plus } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()
const page=ref(1),pageSize=ref(20),total=ref(null)

const loading=ref(false), visible=ref(false), rows=ref([]), providers=ref([])
const form=reactive({name:'',provider_id:null,storage_type:'nas',compression:'tar.gz',storage_path:''})
function openDialog(){ Object.assign(form,{name:'',provider_id:null,storage_type:'nas',compression:'tar.gz',storage_path:''}); visible.value=true }
async function loadData(){
  return Promise.allSettled([
    pageQueryState.run('loadData',async current=>{
      rows.value=[];total.value=null;loading.value=true
      try{const data=await api.listArchives({page:page.value,page_size:pageSize.value});if(!current())return;rows.value=data?.items||[];total.value=data?.total??null}
      finally{if(current())loading.value=false}
    }),
    pageQueryState.run('loadProviders',async current=>{providers.value=[];const data=await api.listProviders({page_size:100});if(current())providers.value=data?.items||[]}),
  ])
}
async function save(){
 if(!form.name.trim()||!form.storage_path.trim()){ElMessage.warning('请填写归档名称和存储路径');return}

 return actions.run('save', async () => {
 await api.createArchive({...form}); ElMessage.success('保存成功'); visible.value=false; loadData()
 })
}
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
