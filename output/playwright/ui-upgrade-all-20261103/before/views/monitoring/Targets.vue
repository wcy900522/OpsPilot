<template>
  <div class="monitoring-page">
    <div class="page-head">
      <div>
        <h2>{{ route.meta.title }}</h2>
        <p>来自 Prometheus Targets 同步结果，按类型关联 CMDB、应用和 Kubernetes 对象</p>
      </div>
      <div class="actions">
        <el-input v-model="keyword" clearable placeholder="搜索 target、地址或 job" :prefix-icon="Search" @keyup.enter="loadData" />
        <el-button :icon="Refresh" type="primary" @click="loadData">刷新</el-button>
      </div>
    </div>

    <section class="panel">
      <el-table v-loading="loading" :data="rows" empty-text="暂无同步目标">
        <el-table-column prop="name" label="Target" min-width="180" show-overflow-tooltip />
        <el-table-column prop="address" label="地址" min-width="160" show-overflow-tooltip />
        <el-table-column prop="target_type" label="类型" width="110" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'up' ? 'success' : row.status === 'down' ? 'danger' : 'info'">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="last_scrape_at" label="最近采集" width="170" />
        <el-table-column label="关联对象" width="180">
          <template #default="{ row }">
            <el-space wrap>
              <el-tag v-if="row.resource_id" type="success">资源 #{{ row.resource_id }}</el-tag>
              <el-tag v-if="row.application_id" type="success">应用 #{{ row.application_id }}</el-tag>
              <el-tag v-if="row.cluster_id" type="success">集群 #{{ row.cluster_id }}</el-tag>
              <el-tag v-if="!row.resource_id && !row.application_id && !row.cluster_id" type="info">未关联</el-tag>
            </el-space>
          </template>
        </el-table-column>
        <el-table-column label="Labels" width="200">
          <template #default="{ row }">
            <el-tooltip placement="top" :content="JSON.stringify(row.labels || {})">
              <span class="labels">{{ compactLabels(row.labels) }}</span>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>
      <div class="pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100, 200]"
          layout="total, sizes, prev, pager, next"
          @size-change="loadData"
          @current-change="loadData"
        />
      </div>
    </section>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Refresh, Search } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'

const route = useRoute()
const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')

function compactLabels(labels) {
  const entries = Object.entries(labels || {}).slice(0, 4)
  return entries.length ? entries.map(([key, value]) => `${key}=${value}`).join('  ') : '-'
}

async function loadData() {
  loading.value = true
  try {
    const data = await api.listTargets({
      page: page.value,
      page_size: pageSize.value,
      keyword: keyword.value || undefined,
      target_type: route.meta.targetType,
    })
    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

watch(() => route.meta.targetType, () => {
  page.value = 1
  loadData()
})

onMounted(loadData)
</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.actions { display: flex; gap: 10px; min-width: min(520px, 100%); }
.actions .el-input { max-width: 320px; }
.panel { padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.pagination { display: flex; justify-content: flex-end; padding-top: 16px; }
.labels { color: var(--color-primary-light); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: block; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
@media (max-width: 760px) {
  .page-head, .actions { flex-direction: column; align-items: stretch; }
  .actions .el-input { max-width: none; }
}
</style>
