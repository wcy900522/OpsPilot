<template>
  <div class="monitoring-page ui-workbench">
    <PageHeader :title="(title)" :description="(subtitle)" icon="Monitor" accent="var(--color-primary)" />
    <ListFilterBar>
        <el-input class="list-filter-search" v-model="keyword" clearable placeholder="搜索名称、IP或编码" :prefix-icon="Search" @keyup.enter="loadData" />
        <template #actions>
          <el-button :icon="Refresh" type="primary" @click="loadData">刷新</el-button>
        </template>

    </ListFilterBar>
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="rows" empty-text="暂无监控对象">
        <el-table-column v-bind="listColumns.name" prop="name" label="对象名称" />
        <el-table-column prop="object_type" label="类型" width="110" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ row.status || 'unknown' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.location" prop="primary_ip" label="主地址" />
        <el-table-column label="关联信息" min-width="160">
          <template #default="{ row }">
            <el-space wrap>
              <el-tag v-for="(value, key) in row.metadata || {}" :key="key" type="info" effect="plain">
                {{ key }}: {{ value ?? '-' }}
              </el-tag>
            </el-space>
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无监控对象&quot;" @retry="pageQueryState.retry" /></template></el-table>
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
import { computed, onMounted, ref, watch } from 'vue'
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

const objectType = computed(() => route.meta.monitorObjectType || 'hosts')
const title = computed(() => route.meta.title || '监控对象')
const subtitle = computed(() => {
  if (objectType.value === 'hosts') return '自动读取资产台账中的服务器资源，优先展示内网地址和云资源属性'
  if (objectType.value === 'kubernetes') return '自动读取 Kubernetes 中心集群、命名空间、工作负载和服务统计'
  return '自动读取应用中心应用、环境和负责人信息'
})

function statusType(status) {
  const value = String(status || '').toLowerCase()
  if (['running', 'active', 'online', 'healthy'].includes(value)) return 'success'
  if (['error', 'failed', 'crashloopbackoff', 'unhealthy'].includes(value)) return 'danger'
  if (['pending', 'warning', 'unknown'].includes(value)) return 'warning'
  return 'info'
}

async function loadData() {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
rows.value=[]


  loading.value = true
  try {
    const data = await api.listObjects(objectType.value, {
      page: page.value,
      page_size: pageSize.value,
      keyword: keyword.value || undefined,
    })
 if (!_isCurrentQuery()) return;

    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }

  })
}

watch(objectType, () => {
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
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
@media (max-width: 760px) {
  .page-head, .actions { flex-direction: column; align-items: stretch; }
  .actions .el-input { max-width: none; }
}
</style>
