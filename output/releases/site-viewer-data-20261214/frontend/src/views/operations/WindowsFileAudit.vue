<template>
  <div class="windows-file-audit ui-workbench">
    <PageHeader :title="&quot;Windows 文件审计&quot;" icon="Monitor" accent="var(--color-primary)" />
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <template #header><span>文件操作日志</span></template>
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
            <el-select v-model="filters.operation" placeholder="操作类型" clearable>
              <el-option label="读取" value="read" />
              <el-option label="写入" value="write" />
              <el-option label="删除" value="delete" />
              <el-option label="重命名" value="rename" />
            </el-select>
            <el-select v-model="filters.result" placeholder="结果" clearable>
              <el-option label="成功" value="success" />
              <el-option label="失败" value="failed" />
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
        <el-table-column prop="operation" label="操作" width="120" />
        <el-table-column prop="file_path" label="文件路径" min-width="160" show-overflow-tooltip />
        <el-table-column prop="target_path" label="目标路径" min-width="160" show-overflow-tooltip />
        <el-table-column prop="file_size" label="文件大小" width="100" />
        <el-table-column v-bind="listColumns.status" prop="result" label="结果">
          <template #default="{ row }">
            <el-tag :type="row.result === 'success' ? 'success' : 'danger'">
              {{ row.result }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="操作时间" />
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
    <el-dialog v-model="detailVisible" title="文件操作详情" width="600px">
      <el-form label-width="120px">
        <el-form-item label="操作类型">
          <el-input v-model="selectedLog.operation" disabled />
        </el-form-item>
        <el-form-item label="文件路径">
          <el-input v-model="selectedLog.file_path" disabled type="textarea" rows="2" />
        </el-form-item>
        <el-form-item v-if="selectedLog.target_path" label="目标路径">
          <el-input v-model="selectedLog.target_path" disabled type="textarea" rows="2" />
        </el-form-item>
        <el-form-item v-if="selectedLog.file_size" label="文件大小">
          <el-input v-model="selectedLog.file_size" disabled />
          <span style="margin-left: 10px">字节</span>
        </el-form-item>
        <el-form-item label="操作结果">
          <el-tag :type="selectedLog.result === 'success' ? 'success' : 'danger'">
            {{ selectedLog.result }}
          </el-tag>
        </el-form-item>
        <el-form-item v-if="selectedLog.error_message" label="错误信息">
          <el-input v-model="selectedLog.error_message" disabled type="textarea" rows="2" />
        </el-form-item>
        <el-form-item label="操作时间">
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
  operation: null,
  result: null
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
    const response = await axios.get('/api/windows/file/audit', {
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
.windows-file-audit {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>
