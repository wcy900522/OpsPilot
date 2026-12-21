<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;日志分析&quot;" :description="&quot;查看可用日志数据源，进入检索后分析实际日志；趋势与排行需数据源提供对应统计。&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Search" @click="loadData">加载</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel">
      <el-empty v-if="!providers.length" :description="pageQueryState.error ? '数据读取失败，请重新读取' : (&quot;暂无日志Provider，配置后可进行日志分析&quot;)" />
      <el-table v-else :data="providers">
        <el-table-column label="操作" width="120" fixed="right"><template #default="{row}"><el-button link type="primary" @click="$router.push({path:'/log-center/search',query:{provider_id:row.id}})">检索日志</el-button></template></el-table-column>
        <el-table-column prop="name" label="Provider" min-width="180" />
        <el-table-column prop="provider_type" label="类型" width="110" />
        <el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>
  </div>
</template>
<script setup>
import { onMounted, ref } from 'vue'
import { Search } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()

const providers = ref([])
async function loadData(){
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
 const data = await api.listProviders({ page_size: 100 });
 if (!_isCurrentQuery()) return;
 providers.value = data?.items || [] 
  })
}
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
