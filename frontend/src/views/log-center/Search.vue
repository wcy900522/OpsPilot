<template>
  <div class="page">
    <div class="head">
      <div><h2>{{ route.meta.title || '日志检索' }}</h2><p>通过已配置 Provider 执行全文检索、关键字和 DSL 查询</p></div>
      <el-button type="primary" :icon="Search" @click="runSearch">检索</el-button>
    </div>
    <section class="panel filters">
      <el-select v-model="form.provider_id" clearable filterable placeholder="选择Provider">
        <el-option v-for="item in providers" :key="item.id" :label="`${item.name} (${item.provider_type})`" :value="item.id" />
      </el-select>
      <el-input v-model="form.query" placeholder="Query / Lucene / LogQL" clearable />
      <el-input v-model="form.keyword" placeholder="关键字" clearable />
      <el-select v-model="form.level" clearable placeholder="级别">
        <el-option label="DEBUG" value="debug" /><el-option label="INFO" value="info" /><el-option label="WARN" value="warn" /><el-option label="ERROR" value="error" /><el-option label="FATAL" value="fatal" />
      </el-select>
    </section>
    <section class="panel">
      <div class="title">检索结果 <span>{{ total }}</span></div>
      <el-table v-loading="loading" :data="rows" empty-text="暂无日志结果">
        <el-table-column label="时间" min-width="180">
          <template #default="{ row }">{{ row['@timestamp'] || row.timestamp || row.time || '-' }}</template>
        </el-table-column>
        <el-table-column label="级别" width="100">
          <template #default="{ row }">{{ row.level || row.severity || '-' }}</template>
        </el-table-column>
        <el-table-column label="消息" min-width="420" show-overflow-tooltip>
          <template #default="{ row }">{{ row.message || row.msg || row.log || JSON.stringify(row) }}</template>
        </el-table-column>
      </el-table>
    </section>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'

const route = useRoute()
const loading = ref(false)
const providers = ref([])
const rows = ref([])
const total = ref(0)
const form = reactive({ provider_id: null, query: '', keyword: '', level: '', page: 1, page_size: 100 })

async function loadProviders() {
  const data = await api.listProviders({ page_size: 100 })
  providers.value = data?.items || []
}
async function runSearch() {
  loading.value = true
  try {
    const payload = { ...form, provider_id: form.provider_id || null, query: form.query || null, keyword: form.keyword || null, level: form.level || null }
    const data = await api.searchLogs(payload)
    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}
onMounted(loadProviders)
</script>

<style scoped>
.page { color: #dbeafe; }
.head { display: flex; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
h2 { margin: 0; font-size: 22px; } p { margin: 6px 0 0; color: #94a3b8; }
.panel { margin-bottom: 16px; padding: 16px; border: 1px solid #1f3a5f; border-radius: 8px; background: #0b1220; }
.filters { display: grid; grid-template-columns: 220px 1fr 220px 140px; gap: 12px; }
.title { margin-bottom: 12px; font-weight: 700; color: #f8fafc; }
.title span { color: #38bdf8; }
:deep(.el-table) { --el-table-bg-color: #0b1220; --el-table-tr-bg-color: #0b1220; --el-table-header-bg-color: #111c31; --el-table-border-color: #1f3a5f; color: #dbeafe; }
@media (max-width: 900px) { .filters { grid-template-columns: 1fr; } .head { flex-direction: column; } }
</style>
