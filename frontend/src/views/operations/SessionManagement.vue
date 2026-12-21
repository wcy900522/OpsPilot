<template>
  <div class="session-management ui-workbench">
    <PageHeader :title="&quot;会话管理&quot;" icon="Monitor" accent="var(--color-primary)" />
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <template #header><span>在线会话</span></template>
      <template #filters>
        <ListFilterBar>
            <el-select
              v-model="filterStatus"
              placeholder="会话状态"
              clearable
              @change="loadData"
            >
              <el-option label="全部" value="" />
              <el-option label="在线" value="online" />
              <el-option label="离线" value="offline" />
            </el-select>
            <template #actions>
              <el-button @click="loadData">刷新</el-button>
            </template>
          </ListFilterBar>
      </template>

      <!-- 统计卡片 -->
      <div class="statistics-row">
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">总会话数</div>
          </template>
          <div class="stat-value">{{ pageQueryState.display(statistics.total_sessions) }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">在线会话</div>
          </template>
          <div class="stat-value online">{{ pageQueryState.display(statistics.online_sessions) }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">平均时长</div>
          </template>
          <div class="stat-value">{{ pageQueryState.display(statistics.avg_duration) }}秒</div>
        </el-card>
      </div>

      <!-- 会话列表 -->
      <el-table class="list-data-table"
        v-loading="(loading) || pageQueryState.loading"
        :data="sessionList"
        stripe
        style="width: 100%; margin-top: 20px"
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column v-bind="listColumns.key" prop="session_id" label="会话ID" />
        <el-table-column prop="user_id" label="用户ID" width="80" />
        <el-table-column prop="resource_id" label="资源ID" width="80" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <el-tag :type="row.status === 'online' ? 'success' : 'info'">
              {{ row.status === 'online' ? '在线' : '离线' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="started_at" label="开始时间" />
        <el-table-column v-bind="listColumns.date" prop="ended_at" label="结束时间" />
        <el-table-column prop="duration_seconds" label="时长(秒)" width="100" />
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
    <el-dialog v-model="detailsVisible" title="会话详情" width="700px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="会话ID">{{ currentSession?.session_id }}</el-descriptions-item>
        <el-descriptions-item label="用户ID">{{ currentSession?.user_id }}</el-descriptions-item>
        <el-descriptions-item label="资源ID">{{ currentSession?.resource_id }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="currentSession?.status === 'online' ? 'success' : 'info'">
            {{ currentSession?.status === 'online' ? '在线' : '离线' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="开始时间">{{ currentSession?.started_at }}</el-descriptions-item>
        <el-descriptions-item label="结束时间">{{ currentSession?.ended_at || '-' }}</el-descriptions-item>
        <el-descriptions-item label="时长(秒)">{{ currentSession?.duration_seconds }}</el-descriptions-item>
        <el-descriptions-item label="终端行">{{ currentSession?.terminal_rows }}</el-descriptions-item>
        <el-descriptions-item label="终端列">{{ currentSession?.terminal_cols }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>

    <!-- 断开确认对话框 -->
    <el-dialog v-model="terminateVisible" title="断开会话" width="400px">
      <p>确定要断开会话 {{ currentSession?.session_id }} 吗？</p>
      <template #footer>
        <el-button @click="terminateVisible = false">取消</el-button>
        <el-button type="danger" @click="confirmTerminate" :loading="terminatingSession">
          确定断开
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListPagination from '@/components/common/ListPagination.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataAnalysis, View, SwitchButton } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const sessionList = ref([])
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)

const filterStatus = ref('')

const statistics = ref({
  total_sessions: 0,
  online_sessions: 0,
  avg_duration: 0,
})

const detailsVisible = ref(false)
const terminateVisible = ref(false)
const terminatingSession = ref(false)
const currentSession = ref(null)

const loadData = async () => {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
sessionList.value=[]


  loading.value = true
  try {
    const response = await axios.get('/api/ops/terminal/sessions', {
      params: {
        page: currentPage.value,
        page_size: pageSize.value,
        status: filterStatus.value || undefined,
      },
    })
 if (!_isCurrentQuery()) return;


    sessionList.value = response.data.data.items
    total.value = response.data.data.total

    // 计算统计信息
    const onlineSessions = sessionList.value.filter(s => s.status === 'online').length
    const totalDuration = sessionList.value.reduce((sum, s) => sum + (s.duration_seconds || 0), 0)
    const avgDuration = sessionList.value.length > 0 ? Math.floor(totalDuration / sessionList.value.length) : 0

    statistics.value = {
      total_sessions: total.value,
      online_sessions: onlineSessions,
      avg_duration: avgDuration,
    }
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadData", error);

    ElMessage.error('加载数据失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }

  })
}

const viewDetails = (row) => {
  currentSession.value = row
  detailsVisible.value = true
}

const terminateSession = (row) => {
  currentSession.value = row
  terminateVisible.value = true
}

const rowActions = (row) => [
  { label: '详情', icon: View, onClick: () => viewDetails(row), pinned: true },
  { label: '断开', icon: SwitchButton, onClick: () => terminateSession(row), type: 'danger', show: row.status === 'online' },
]

const getSessionIdentifier = (session) => {
  return session?.session_id || session?.id
}

const confirmTerminate = async () => {
  if (!currentSession.value) return
  const sessionIdentifier = getSessionIdentifier(currentSession.value)
  if (!sessionIdentifier) {
    ElMessage.error('会话标识缺失，请刷新列表后重试')
    terminateVisible.value = false
    loadData()
    return
  }

  terminatingSession.value = true
  try {
    await axios.post(`/api/ops/terminal/sessions/${encodeURIComponent(sessionIdentifier)}/terminate`)
    ElMessage.success('会话已断开')
    terminateVisible.value = false
    loadData()
  } catch (error) {
    ElMessage.error('断开失败: ' + (error.response?.data?.message || error.message))
  } finally {
    terminatingSession.value = false
  }
}

onMounted(() => {
  loadData()
})
</script>

<style scoped>
.session-management {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.statistics-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 15px;
  margin-bottom: 20px;
}

.stat-card {
  text-align: center;
}

.stat-header {
  text-align: center;
  font-size: 12px;
  color: var(--text-tertiary);
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: var(--color-primary-light);
  padding: 20px 0;
}

.stat-value.online {
  color: var(--color-success);
}
</style>
