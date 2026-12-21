<template>
  <div class="page-container cicd-page ui-workbench">
    <PageHeader title="发布历史" icon="Clock" accent="var(--color-primary)">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="loadRecords">刷新</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="search-panel">
      <el-select v-model="query.application_id" placeholder="应用" clearable filterable class="search-select" @change="applyFilters">
        <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
      </el-select>
      <el-select v-model="query.status" placeholder="状态" clearable class="search-select-xs" @change="applyFilters">
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failed" />
        <el-option label="执行中" value="executing" />
        <el-option label="待发布" value="pending" />
        <el-option label="已取消" value="cancelled" />
      </el-select>
      <el-input v-model="query.keyword" placeholder="版本 / 构建号 / 分支" clearable class="search-keyword" @keyup.enter="applyFilters" />
      <el-button @click="applyFilters">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
    </div>

    <div class="table-panel">
      <el-table :data="records" stripe v-loading="(loading) || pageQueryState.loading">
        <el-table-column label="发布" min-width="190">
          <template #default="{ row }">
            <div class="strong">{{ row.version || row.build_number || `#${row.id}` }}</div>
            <div class="muted">{{ row.branch || '-' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="应用环境" width="200">
          <template #default="{ row }">
            <div>{{ row.application_name || row.application_id }}</div>
            <div class="muted">{{ row.environment_name || row.environment_id }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="pipeline_name" label="流水线" width="160" show-overflow-tooltip />
        <el-table-column label="状态" width="120">
          <template #default="{ row }"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column prop="creator_name" label="发布人" width="120" />
        <el-table-column prop="duration_seconds" label="耗时" width="100">
          <template #default="{ row }">{{ row.duration_seconds ? `${row.duration_seconds}s` : '-' }}</template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <div class="pager">
        <ListPagination :page="query.page" :page-size="query.page_size" :total="pageQueryState.error ? null : (total)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { query.page = value; loadRecords() }" @size-change="value => { query.page_size = value; query.page = 1; loadRecords() }" />
      </div>
    </div>

    <el-drawer v-model="detailVisible" title="发布详情" size="680px">
      <template v-if="detail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="应用">{{ detail.application_name || detail.application_id }}</el-descriptions-item>
          <el-descriptions-item label="环境">{{ detail.environment_name || detail.environment_id }}</el-descriptions-item>
          <el-descriptions-item label="版本">{{ detail.version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="构建号">{{ detail.build_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="状态"><StatusTag :status="detail.status" /></el-descriptions-item>
          <el-descriptions-item label="流水线">{{ detail.pipeline_name || '-' }}</el-descriptions-item>
        </el-descriptions>
        <div class="history-title">历史事件</div>
        <el-timeline>
          <el-timeline-item v-for="item in detail.history" :key="item.id" :timestamp="item.created_at">
            <div class="strong">{{ item.action }} / {{ item.status || '-' }}</div>
            <div class="muted">{{ item.message || '-' }}</div>
          </el-timeline-item>
        </el-timeline>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { Refresh, View } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as appApi from '@/api/applications'
import * as cicdApi from '@/api/cicd'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const records = ref([])
const total = ref(0)
const applications = ref([])
const detailVisible = ref(false)
const detail = ref(null)

const query = reactive({
  page: 1,
  page_size: 20,
  application_id: null,
  status: '',
  keyword: '',
})

const cleanPayload = (payload) => Object.fromEntries(Object.entries(payload).filter(([, value]) => value !== '' && value !== null && value !== undefined))

const loadApplications = async () => {
  return pageQueryState.run("loadApplications", async (_isCurrentQuery) => {

  const data = await appApi.listAllApplications()
 if (!_isCurrentQuery()) return;

  applications.value = data.items || []

  })
}

const loadRecords = async () => {
  return pageQueryState.run("loadRecords", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const data = await cicdApi.listReleases(cleanPayload({ ...query }))
 if (!_isCurrentQuery()) return;

    records.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }

  })
}

const applyFilters = () => {
  query.page = 1
  loadRecords()
}

const resetFilters = () => {
  query.application_id = null
  query.status = ''
  query.keyword = ''
  query.page = 1
  loadRecords()
}

const openDetail = async (record) => {
  detail.value = await cicdApi.getRelease(record.id)
  detailVisible.value = true
}

const rowActions = (row) => [
  { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
]

onMounted(async () => {
  await loadApplications()
  await loadRecords()
})
</script>

<style scoped>
.cicd-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.search-panel,
.table-panel {
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.search-panel {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.search-select {
  width: 220px;
}
.search-select-xs {
  width: 140px;
}
.search-keyword {
  width: 260px;
}
.strong {
  color: var(--txt-strong);
  font-weight: 600;
}
.muted {
  color: var(--text-secondary);
  font-size: 12px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}
.history-title {
  margin: 18px 0 12px;
  color: var(--txt-strong);
  font-weight: 700;
}
@media (max-width: 768px) {
  .search-select,
  .search-select-xs,
  .search-keyword {
    width: 100%;
  }
}
</style>
