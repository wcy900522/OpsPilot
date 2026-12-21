<template>
  <div class="session-management">
    <el-page-header :icon="DataAnalysis" title="会话管理" content="运维中心" />

    <el-card class="box-card">
      <template #header>
        <div class="card-header">
          <span>在线会话</span>
          <div class="header-actions">
            <el-select
              v-model="filterStatus"
              placeholder="会话状态"
              style="width: 120px"
              clearable
              @change="loadData"
            >
              <el-option label="全部" value="" />
              <el-option label="在线" value="online" />
              <el-option label="离线" value="offline" />
            </el-select>
            <el-button @click="loadData">刷新</el-button>
          </div>
        </div>
      </template>

      <!-- 统计卡片 -->
      <div class="statistics-row">
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">总会话数</div>
          </template>
          <div class="stat-value">{{ statistics.total_sessions }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">在线会话</div>
          </template>
          <div class="stat-value online">{{ statistics.online_sessions }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">平均时长</div>
          </template>
          <div class="stat-value">{{ statistics.avg_duration }}秒</div>
        </el-card>
      </div>

      <!-- 会话列表 -->
      <el-table
        v-loading="loading"
        :data="sessionList"
        stripe
        style="width: 100%; margin-top: 20px"
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="session_id" label="会话ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="user_id" label="用户ID" width="80" />
        <el-table-column prop="resource_id" label="资源ID" width="80" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'online' ? 'success' : 'info'">
              {{ row.status === 'online' ? '在线' : '离线' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="started_at" label="开始时间" width="170" />
        <el-table-column prop="ended_at" label="结束时间" width="170" />
        <el-table-column prop="duration_seconds" label="时长(秒)" width="100" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-model:current-page="currentPage"
        v-model:page-size="pageSize"
        :page-sizes="[10, 20, 50, 100]"
        :total="total"
        layout="total, sizes, prev, pager, next, jumper"
        style="margin-top: 20px; text-align: right"
      />
    </el-card>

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
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataAnalysis, View, SwitchButton } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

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
  loading.value = true
  try {
    const response = await axios.get('/api/ops/terminal/sessions', {
      params: {
        page: currentPage.value,
        page_size: pageSize.value,
        status: filterStatus.value || undefined,
      },
    })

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
    ElMessage.error('加载数据失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }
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

.header-actions {
  display: flex;
  gap: 10px;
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
  color: #666;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #1677ff;
  padding: 20px 0;
}

.stat-value.online {
  color: #67c23a;
}
</style>
