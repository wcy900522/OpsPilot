<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;日志概览&quot;" :description="&quot;统一查看日志 Provider、日志源和归档任务状态&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <el-row :gutter="16">
      <el-col v-for="item in cards" :key="item.key" :xs="24" :sm="8">
        <section class="tile"><span>{{ item.label }}</span><strong>{{ item.value }}</strong></section>
      </el-col>
    </el-row>
    <section class="panel">
      <div class="title">Provider状态</div>
      <el-table v-loading="(loading) || pageQueryState.loading" :data="providers" empty-text="暂无日志Provider">
        <el-table-column prop="name" label="名称" min-width="180" />
        <el-table-column prop="provider_type" label="类型" width="110" />
        <el-table-column prop="base_url" label="地址" min-width="160" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无日志Provider&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const overview = ref({})
const providers = ref([])
const cards = computed(() => [
  { key: 'providers', label: 'Provider', value: pageQueryState.display(overview.value.provider_count ?? 0) },
  { key: 'sources', label: '日志源', value: pageQueryState.display(overview.value.source_count ?? 0) },
  { key: 'archives', label: '归档任务', value: pageQueryState.display(overview.value.archive_count ?? 0) },
])

async function loadData() {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
  providers.value=[];overview.value={}


  loading.value = true
  try {
    const [summary, providerPage] = await Promise.all([api.getOverview(), api.listProviders({ page_size: 20 })])
 if (!_isCurrentQuery()) return;

    overview.value = summary || {}
    providers.value = providerPage?.items || []
  } finally {
    loading.value = false
  }

  })
}
onMounted(loadData)
</script>

<style scoped>
.page { color: var(--text-secondary); }
.head { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
h2 { margin: 0; font-size: 22px; }
p { margin: 6px 0 0; color: var(--text-tertiary); }
.tile, .panel { border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.tile { min-height: 92px; padding: 16px; display: flex; flex-direction: column; justify-content: space-between; margin-bottom: 16px; }
.tile span { color: var(--text-tertiary); }
.tile strong { font-size: 30px; color: var(--text-primary); }
.panel { padding: 16px; }
.title { margin-bottom: 12px; font-weight: 700; color: var(--text-primary); }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
