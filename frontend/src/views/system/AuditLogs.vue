<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <h2>操作审计日志</h2>
      </template>

      <!-- 筛选 -->
      <el-row :gutter="20" class="filter-row">
        <el-col :span="6">
          <el-input v-model="filters.user" placeholder="操作人" clearable @keyup.enter="handleSearch" />
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.action" placeholder="操作/方法，如 POST" clearable @keyup.enter="handleSearch" />
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.resource" placeholder="请求路径" clearable @keyup.enter="handleSearch" />
        </el-col>
        <el-col :span="6">
          <el-button type="primary" @click="handleSearch">查询</el-button>
          <el-button @click="handleReset">重置</el-button>
        </el-col>
      </el-row>

      <!-- 日志列表 -->
      <el-table :data="logs" stripe style="margin-top: 20px" v-loading="loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="user_id" label="操作人" width="120" />
        <el-table-column prop="action" label="操作" width="120" />
        <el-table-column prop="resource" label="资源/路径" min-width="160" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'success' ? 'success' : 'danger'">
              {{ row.status === 'success' ? '成功' : '失败' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="时间" width="170" />
        <el-table-column label="详情" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>

      <!-- 分页 -->
      <el-pagination
        v-model:current-page="pagination.current"
        v-model:page-size="pagination.size"
        :page-sizes="[10, 20, 50, 100]"
        :total="pagination.total"
        layout="total, sizes, prev, pager, next, jumper"
        style="margin-top: 20px; justify-content: flex-end"
        @size-change="handleSearch"
        @current-change="loadLogs"
      />
    </el-card>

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
import { ref, reactive, onMounted } from 'vue'
import { View } from '@element-plus/icons-vue'
import * as systemApi from '@/api/system'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const logs = ref<any[]>([])
const showDetailDialog = ref(false)
const selectedLog = ref<any>(null)

const pagination = reactive({ current: 1, size: 20, total: 0 })
const filters = reactive({ user: '', action: '', resource: '' })

const loadLogs = async () => {
  loading.value = true
  try {
    const data = await systemApi.listAuditLogs({
      skip: (pagination.current - 1) * pagination.size,
      limit: pagination.size,
      user: filters.user || undefined,
      action: filters.action || undefined,
      resource: filters.resource || undefined,
    })
    logs.value = data?.items || []
    pagination.total = data?.total || 0
  } catch {
    /* handled by interceptor */
  } finally {
    loading.value = false
  }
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
