<template>
  <div class="page-container ui-workbench">
    <PageHeader :title="&quot;操作审计日志&quot;" icon="Setting" accent="var(--color-primary)"></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard>


      <!-- 筛选 -->
      <ListFilterBar>
        <el-input v-model="filters.user" placeholder="操作人" clearable @keyup.enter="handleSearch" />
        <el-input v-model="filters.action" placeholder="操作/方法，如 POST" clearable @keyup.enter="handleSearch" />
        <el-input v-model="filters.resource" placeholder="请求路径" clearable @keyup.enter="handleSearch" />
        <div class="list-filter-actions">
          <el-button @click="handleReset">重置</el-button>
          <el-button type="primary" @click="handleSearch">查询</el-button>
        </div>
      </ListFilterBar>

      <!-- 日志列表 -->
      <el-table class="list-data-table" :data="logs" stripe v-loading="(loading) || pageQueryState.loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column v-bind="listColumns.person" prop="user_id" label="操作人" />
        <el-table-column prop="action" label="操作" width="120" />
        <el-table-column prop="resource" label="资源/路径" min-width="160" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <el-tag :type="row.status === 'success' ? 'success' : 'danger'">
              {{ row.status === 'success' ? '成功' : '失败' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="时间" />
        <el-table-column v-bind="listColumns.action" label="详情" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="pagination.current" :page-size="pagination.size" :total="pageQueryState.error ? null : (pagination.total)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { pagination.current = value; loadLogs() }" @size-change="value => { pagination.size = value; pagination.current = 1; handleSearch() }" />
      </template>

    </DataTableCard>

    <!-- 详情对话框 -->
    <el-dialog v-model="showDetailDialog" title="审计日志详情" width="700px">
      <el-descriptions v-if="selectedLog" :column="2" border>
        <el-descriptions-item label="操作ID">{{ selectedLog.id }}</el-descriptions-item>
        <el-descriptions-item label="操作人">{{ selectedLog.user_id }}</el-descriptions-item>
        <el-descriptions-item label="操作">{{ selectedLog.action }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ selectedLog.status }}</el-descriptions-item>
        <el-descriptions-item label="资源/路径" :span="2">
          {{ selectedLog.resource }}
        </el-descriptions-item>
        <el-descriptions-item label="操作时间" :span="2">
          {{ selectedLog.created_at }}
        </el-descriptions-item>
        <el-descriptions-item label="变更内容" :span="2">
          <el-input :model-value="selectedLog.changes" type="textarea" :rows="6" readonly />
        </el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ref, reactive, onMounted } from 'vue'
import { View } from '@element-plus/icons-vue'
import * as systemApi from '@/api/system'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const logs = ref<any[]>([])
const showDetailDialog = ref(false)
const selectedLog = ref<any>(null)

const pagination = reactive({ current: 1, size: 20, total: 0 })
const filters = reactive({ user: '', action: '', resource: '' })

const loadLogs = async () => {
  return pageQueryState.run("loadLogs", async (_isCurrentQuery) => {
  logs.value=[];pagination.total=0


  loading.value = true
  try {
    const data = await systemApi.listAuditLogs({
      skip: (pagination.current - 1) * pagination.size,
      limit: pagination.size,
      user: filters.user || undefined,
      action: filters.action || undefined,
      resource: filters.resource || undefined,
    })
 if (!_isCurrentQuery()) return;

    logs.value = data?.items || []
    pagination.total = data?.total || 0
  } catch (queryCause) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadLogs", queryCause);

    /* handled by interceptor */
  } finally {
    loading.value = false
  }

  })
}

const handleSearch = () => {
  pagination.current = 1
  loadLogs()
}

const handleReset = () => {
  filters.user = ''
  filters.action = ''
  filters.resource = ''
  handleSearch()
}

const handleViewDetail = (log: any) => {
  selectedLog.value = log
  showDetailDialog.value = true
}

const rowActions = (row: any) => [
  { label: '查看', icon: View, onClick: () => handleViewDetail(row), type: 'primary', pinned: true },
]

onMounted(() => {
  loadLogs()
})
</script>

<style scoped lang="less">
.page-container {
  h2 {
    margin: 0;
    font-size: 18px;
  }

  .filter-row {
    margin-bottom: 20px;
  }
}
</style>
