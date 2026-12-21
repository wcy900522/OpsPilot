<template>
  <div class="windows-command-audit ui-workbench">
    <PageHeader :title="&quot;Windows 命令审计&quot;" icon="Monitor" accent="var(--color-primary)" />
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <template #header><span>命令执行日志</span></template>
      <template #filters>
        <ListFilterBar>
            <el-select v-model="filters.resourceId" placeholder="选择服务器" clearable>
              <el-option
                v-for="resource in windowsResources"
                :key="resource.id"
                :label="resource.instance_name"
                :value="resource.id"
              />
            </el-select>
            <el-select v-model="filters.riskLevel" placeholder="风险等级" clearable>
              <el-option label="普通" value="normal" />
              <el-option label="高" value="high" />
              <el-option label="严重" value="critical" />
            </el-select>
            <template #actions>
              <el-button type="primary" @click="loadAuditLogs">查询</el-button>
            </template>
          </ListFilterBar>
      </template>

      <el-table class="list-data-table"
        v-loading="(loading) || pageQueryState.loading"
        :data="auditLogs"
        stripe
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="command" label="执行的命令" min-width="160" show-overflow-tooltip />
        <el-table-column prop="exit_code" label="退出码" width="100" />
        <el-table-column v-bind="listColumns.status" prop="risk_level" label="风险等级">
          <template #default="{ row }">
            <el-tag :type="getRiskLevelType(row.risk_level)">
              {{ getRiskLevelLabel(row.risk_level) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.quantity" prop="execution_time_ms" label="执行时间(ms)" />
        <el-table-column v-bind="listColumns.date" prop="created_at" label="执行时间" />
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination v-model:page="currentPage" v-model:page-size="pageSize" :page-sizes="[10, 20, 50, 100]" :total="total" show-total jumper />
      </template>

    </DataTableCard>

    <!-- 详情对话框 -->
    <el-dialog v-model="detailVisible" title="命令执行详情" width="700px">
      <el-form label-width="120px">
        <el-form-item label="执行命令">
          <el-input v-model="selectedLog.command" disabled type="textarea" rows="3" />
        </el-form-item>
        <el-form-item label="执行结果">
          <el-input v-model="selectedLog.result" disabled type="textarea" rows="4" />
        </el-form-item>
        <el-form-item label="退出码">
          <el-input v-model="selectedLog.exit_code" disabled />
        </el-form-item>
        <el-form-item label="风险等级">
          <el-tag :type="getRiskLevelType(selectedLog.risk_level)">
            {{ getRiskLevelLabel(selectedLog.risk_level) }}
          </el-tag>
        </el-form-item>
        <el-form-item label="执行时间">
          <el-input v-model="selectedLog.execution_time_ms" disabled />
          <span style="margin-left: 10px">毫秒</span>
        </el-form-item>
        <el-form-item label="记录时间">
          <el-input v-model="selectedLog.created_at" disabled />
        </el-form-item>
      </el-form>
    </el-dialog>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListPagination from '@/components/common/ListPagination.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { DocumentCopy, View } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const auditLogs = ref([])
const windowsResources = ref([])

const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)

const filters = ref({
  resourceId: null,
  riskLevel: null
})

const detailVisible = ref(false)
const selectedLog = ref({})

const loadWindowsResources = async () => {
  return pageQueryState.run("loadWindowsResources", async (_isCurrentQuery) => {
windowsResources.value=[]


  try {
    const response = await axios.get('/api/ops/resources', {
      params: {
        page: 1,
        page_size: 100,
        os_type: 'windows'
      }
    })
 if (!_isCurrentQuery()) return;

    windowsResources.value = response.data.data.items || []
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadWindowsResources", error);

    ElMessage.error('加载资源失败')
  }

  })
}

const loadAuditLogs = async () => {
  return pageQueryState.run("loadAuditLogs", async (_isCurrentQuery) => {
auditLogs.value=[]


  if (!filters.value.resourceId) {
    ElMessage.warning('请选择服务器')
    return
  }

  loading.value = true
  try {
    const response = await axios.get('/api/windows/command/audit', {
      params: {
        resource_id: filters.value.resourceId,
        limit: pageSize.value,
        offset: (currentPage.value - 1) * pageSize.value
      }
    })
 if (!_isCurrentQuery()) return;

    auditLogs.value = response.data.data || []
    total.value = response.data.data?.length || 0
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadAuditLogs", error);

    ElMessage.error('加载日志失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }

  })
}

const getRiskLevelType = (level) => {
  const map = {
    'normal': 'info',
    'high': 'warning',
    'critical': 'danger'
  }
  return map[level] || 'info'
}

const getRiskLevelLabel = (level) => {
  const map = {
    'normal': '普通',
    'high': '高',
    'critical': '严重'
  }
  return map[level] || level
}

const viewDetails = (row) => {
  selectedLog.value = row
  detailVisible.value = true
}

const rowActions = (row) => [
  { label: '详情', icon: View, onClick: () => viewDetails(row), pinned: true },
]

onMounted(() => {
  loadWindowsResources()
})
</script>

<style scoped>
.windows-command-audit {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>
