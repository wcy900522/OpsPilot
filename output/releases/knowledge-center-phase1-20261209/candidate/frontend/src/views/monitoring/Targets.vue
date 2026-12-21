<template>
  <div class="monitoring-page ui-workbench">
    <PageHeader :title="(route.meta.title)" :description="&quot;来自 Prometheus Targets 同步结果，按类型关联 CMDB、应用和 Kubernetes 对象&quot;" icon="Monitor" accent="var(--color-primary)" />
    <ListFilterBar>
        <el-input class="list-filter-search" v-model="keyword" clearable placeholder="搜索 target、地址或 job" :prefix-icon="Search" @keyup.enter="loadData" />
        <template #actions>
          <el-button :icon="Refresh" type="primary" @click="loadData">刷新</el-button>
        </template>

    </ListFilterBar>
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无同步目标">
        <el-table-column v-bind="listColumns.name" prop="name" label="Target" />
        <el-table-column v-bind="listColumns.location" prop="address" label="地址" />
        <el-table-column prop="target_type" label="类型" width="110" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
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
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无同步目标&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="page" :page-size="pageSize" :total="pageQueryState.error ? null : (total)" :page-sizes="[20, 50, 100, 200]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { page = value; loadData(value) }" @size-change="value => { pageSize = value; page = 1; loadData(value) }" />
      </template>
    </DataTableCard>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Refresh, Search } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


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
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
rows.value=[]


  loading.value = true
  try {
    const data = await api.listTargets({
      page: page.value,
      page_size: pageSize.value,
      keyword: keyword.value || undefined,
      target_type: route.meta.targetType,
    })
 if (!_isCurrentQuery()) return;

    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }

  })
}

watch(() => route.meta.targetType, () => {
  page.value = 1
  loadData()
})

watch([keyword],()=>{page.value=1})
onMounted(loadData)
</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.actions { display: flex; gap: 10px; min-width: min(520px, 100%); }
.actions .el-input { max-width: 320px; }
.labels { color: var(--color-primary-light); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: block; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
@media (max-width: 760px) {
  .page-head, .actions { flex-direction: column; align-items: stretch; }
  .actions .el-input { max-width: none; }
}
</style>
