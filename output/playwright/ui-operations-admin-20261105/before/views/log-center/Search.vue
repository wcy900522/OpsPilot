<template>
  <div class="page ui-workbench">
    <PageHeader :title="(route.meta.title || '日志检索')" :description="&quot;通过已配置 Provider 执行全文检索、关键字和 DSL 查询&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Search" @click="runSearch">检索</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel filters">
      <el-select v-model="form.provider_id" clearable filterable placeholder="选择日志数据源">
        <el-option v-for="item in providers" :key="item.id" :label="`${item.name} (${item.provider_type})`" :value="item.id" />
      </el-select>
      <el-input v-model="form.query" placeholder="Query / Lucene / LogQL" clearable />
      <el-input v-model="form.keyword" placeholder="关键字" clearable />
      <el-select v-model="form.level" clearable placeholder="级别">
        <el-option label="DEBUG" value="debug" /><el-option label="INFO" value="info" /><el-option label="WARN" value="warn" /><el-option label="ERROR" value="error" /><el-option label="FATAL" value="fatal" />
      </el-select>
    </section>
    <section class="panel">
      <div class="title">检索结果 <span>{{ searched ? pageQueryState.display(total) : '等待检索' }}</span></div>
      <el-table v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无日志结果">
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ row['@timestamp'] || row.timestamp || row.time || '-' }}</template>
        </el-table-column>
        <el-table-column label="级别" width="110">
          <template #default="{ row }">{{ row.level || row.severity || '-' }}</template>
        </el-table-column>
        <el-table-column label="消息" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.message || row.msg || row.log || JSON.stringify(row) }}</template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无日志结果&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const route = useRoute()
const loading = ref(false)
const providers = ref([])
const rows = ref([])
const total = ref(0)
const searched = ref(false)
const form = reactive({ provider_id: Number(route.query.provider_id) || null, query: '', keyword: '', level: '', page: 1, page_size: 100 })

async function loadProviders() {
  return pageQueryState.run("loadProviders", async (_isCurrentQuery) => {

  const data = await api.listProviders({ page_size: 100 })
 if (!_isCurrentQuery()) return;

  providers.value = data?.items || []

  })
}
async function runSearch() {
  return pageQueryState.run("runSearch", async (_isCurrentQuery) => {

  loading.value = true
  try {
    searched.value = true
    const payload = { ...form, provider_id: form.provider_id || null, query: form.query || null, keyword: form.keyword || null, level: form.level || null }
    const data = await api.searchLogs(payload)
 if (!_isCurrentQuery()) return;

    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }

  })
}
onMounted(loadProviders)
</script>

<style scoped>
.page { color: var(--text-secondary); }
.head { display: flex; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
h2 { margin: 0; font-size: 22px; } p { margin: 6px 0 0; color: var(--text-tertiary); }
.panel { margin-bottom: 16px; padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.filters { display: grid; grid-template-columns: 220px 1fr 220px 140px; gap: 12px; }
.title { margin-bottom: 12px; font-weight: 700; color: var(--text-primary); }
.title span { color: var(--color-accent); }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
@media (max-width: 900px) { .filters { grid-template-columns: 1fr; } .head { flex-direction: column; } }
</style>
