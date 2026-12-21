<template>
  <div class="login-audit ui-workbench">
    <PageHeader :title="&quot;登录审计&quot;" icon="Monitor" accent="var(--color-primary)" />
<el-alert v-if="route.query.resource_id" :title="`当前主机 #${route.query.resource_id} 的审计记录；统计卡片为全部授权主机范围`" type="info" :closable="false"/>
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <template #header><span>登录日志</span></template>
      <template #filters>
        <ListFilterBar>
            <el-select
              v-model="filterStatus"
              placeholder="登录状态"
              clearable
              @change="loadLogs"
            >
              <el-option label="全部" value="" />
              <el-option label="成功" value="success" />
              <el-option label="失败" value="failed" />
            </el-select>
            <el-select
              v-model="filterAnomalyType"
              placeholder="异常类型"
              clearable
              @change="loadLogs"
            >
              <el-option label="全部" value="" />
              <el-option label="连续失败" value="failed_attempts" />
              <el-option label="异地登录" value="unusual_location" />
              <el-option label="高频登录" value="high_frequency" />
              <el-option label="非工作时间" value="off_hours" />
            </el-select>
            <el-button @click="loadLogs">搜索</el-button>
            <el-button type="primary" @click="detectAnomalies" :loading="detectingAnomalies">检测异常</el-button>
            <el-button @click="exportData">导出</el-button>
          </ListFilterBar>
      </template>

      <!-- 统计卡片 -->
      <div class="statistics-row">
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">总登录数</div>
          </template>
          <div class="stat-value">{{ pageQueryState.display(statistics.total_logins) }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">成功登录</div>
          </template>
          <div class="stat-value success">{{ pageQueryState.display(statistics.success_logins) }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">失败登录</div>
          </template>
          <div class="stat-value danger">{{ pageQueryState.display(statistics.failed_logins) }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">成功率</div>
          </template>
          <div class="stat-value">{{ pageQueryState.display(statistics.success_rate.toFixed(1)) }}%</div>
        </el-card>
      </div>

      <!-- 登录日志表格 -->
      <el-table class="list-data-table"
        v-loading="(loading) || pageQueryState.loading"
        :data="logList"
        stripe
        style="width: 100%; margin-top: 20px"
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="user_id" label="用户ID" width="80" />
        <el-table-column v-bind="listColumns.name" prop="username" label="远程用户" />
        <el-table-column prop="resource_id" label="资源ID" width="80" />
        <el-table-column prop="client_ip" label="客户端IP" width="140" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <el-tag :type="row.status === 'success' ? 'success' : 'danger'">
              {{ row.status === 'success' ? '成功' : '失败' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="anomaly_type" label="异常类型" width="110">
          <template #default="{ row }">
            <el-tag v-if="row.anomaly_type" type="warning">
              {{ getAnomalyLabel(row.anomaly_type) }}
            </el-tag>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="login_at" label="登录时间" />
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
    <el-dialog v-model="detailsVisible" title="登录详情" width="700px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="ID">{{ currentLog?.id }}</el-descriptions-item>
        <el-descriptions-item label="用户ID">{{ currentLog?.user_id }}</el-descriptions-item>
        <el-descriptions-item label="远程用户">{{ currentLog?.username }}</el-descriptions-item>
        <el-descriptions-item label="资源ID">{{ currentLog?.resource_id }}</el-descriptions-item>
        <el-descriptions-item label="客户端IP">{{ currentLog?.client_ip }}</el-descriptions-item>
        <el-descriptions-item label="登录状态">
          <el-tag :type="currentLog?.status === 'success' ? 'success' : 'danger'">
            {{ currentLog?.status === 'success' ? '成功' : '失败' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="异常类型">
          <el-tag v-if="currentLog?.anomaly_type" type="warning">
            {{ getAnomalyLabel(currentLog?.anomaly_type) }}
          </el-tag>
          <span v-else>-</span>
        </el-descriptions-item>
        <el-descriptions-item label="登录时间">{{ currentLog?.login_at }}</el-descriptions-item>
        <el-descriptions-item label="登出时间">{{ currentLog?.logout_at || '-' }}</el-descriptions-item>
        <el-descriptions-item label="时长(秒)">{{ currentLog?.duration_seconds || '-' }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>

    <!-- 异常检测结果对话框 -->
    <el-dialog v-model="anomaliesVisible" title="异常检测结果" width="800px">
      <el-alert
        v-if="anomalies.length === 0"
        title="没有发现异常登录"
        type="success"
        :closable="false"
      />
      <el-table v-else :data="anomalies" stripe style="width: 100%">
        <el-table-column prop="log_id" label="日志ID" width="80" />
        <el-table-column prop="user_id" label="用户ID" width="80" />
        <el-table-column prop="anomaly_type" label="异常类型" width="110">
          <template #default="{ row }">
            <el-tag type="warning">{{ getAnomalyLabel(row.anomaly_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="risk_score" label="风险分数" width="100" />
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </el-dialog>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListPagination from '@/components/common/ListPagination.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { useRoute } from 'vue-router'
const route=useRoute()
import { ref, onMounted, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { DataAnalysis, View } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const logList = ref([])
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)

const filterStatus = ref('')
const filterAnomalyType = ref('')

const statistics = ref({
  total_logins: 0,
  success_logins: 0,
  failed_logins: 0,
  success_rate: 0,
})

const detailsVisible = ref(false)
const currentLog = ref(null)

const anomaliesVisible = ref(false)
const detectingAnomalies = ref(false)
const anomalies = ref([])

const getAnomalyLabel = (type) => {
  const labels = {
    failed_attempts: '连续失败',
    unusual_location: '异地登录',
    high_frequency: '高频登录',
    off_hours: '非工作时间',
  }
  return labels[type] || type
}

const loadLogs = async () => {
  return pageQueryState.run("loadLogs", async (_isCurrentQuery) => {
logList.value=[]


  loading.value = true
  try {
    const response = await axios.get('/api/ops/login-logs', {
      params: {
        resource_id: route.query.resource_id || undefined,
        page: currentPage.value,
        page_size: pageSize.value,
        status: filterStatus.value || undefined,
        anomaly_type: filterAnomalyType.value || undefined,
      },
    })
 if (!_isCurrentQuery()) return;


    logList.value = response.data.data.items
    total.value = response.data.data.total
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadLogs", error);

    ElMessage.error('加载数据失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }

  })
}

const loadStatistics = async () => {
  return pageQueryState.run("loadStatistics", async (_isCurrentQuery) => {

  try {
    const response = await axios.get('/api/ops/login-logs/statistics', {
      params: { days: 30 },
    })
 if (!_isCurrentQuery()) return;

    statistics.value = response.data.data
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadStatistics", error);

    console.error('加载统计失败:', error)
  }

  })
}

const detectAnomalies = async () => {
  detectingAnomalies.value = true
  try {
    const response = await axios.post('/api/ops/login-logs/detect-anomalies', null, {
      params: { lookback_days: 30 },
    })
    anomalies.value = response.data.data.anomalies || []
    anomaliesVisible.value = true
    ElMessage.success(`检测完成，发现 ${anomalies.value.length} 条异常`)
  } catch (error) {
    ElMessage.error('异常检测失败: ' + (error.response?.data?.message || error.message))
  } finally {
    detectingAnomalies.value = false
  }
}

const csvEscape = (value) => {
  const text = value === null || value === undefined ? '' : String(value)
  return `"${text.replace(/"/g, '""')}"`
}

const downloadCsv = (filename, headers, rows) => {
  const content = [
    headers.map(header => csvEscape(header.label)).join(','),
    ...rows.map(row => headers.map(header => csvEscape(row[header.key])).join(','))
  ].join('\n')
  const blob = new Blob([`\uFEFF${content}`], { type: 'text/csv;charset=utf-8;' })
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(url)
}

const fetchAllLogsForExport = async () => {
  return pageQueryState.run("fetchAllLogsForExport", async (_isCurrentQuery) => {

  const pageSize = 200
  let page = 1
  let totalCount = 0
  const items = []

  do {
    const response = await axios.get('/api/ops/login-logs', {
      params: {
        resource_id: route.query.resource_id || undefined,
        page,
        page_size: pageSize,
        status: filterStatus.value || undefined,
        anomaly_type: filterAnomalyType.value || undefined,
      },
    })
 if (!_isCurrentQuery()) return;

    const data = response.data.data || {}
    const pageItems = data.items || []
    totalCount = data.total || pageItems.length
    items.push(...pageItems)
    page += 1
  } while (items.length < totalCount && page <= 100)

  return items

  })
}

const exportData = async () => {
  try {
    const rows = await fetchAllLogsForExport()
    downloadCsv(
      `login-audit-${new Date().toISOString().slice(0, 10)}.csv`,
      [
        { key: 'id', label: 'ID' },
        { key: 'user_id', label: '用户ID' },
        { key: 'username', label: '远程用户' },
        { key: 'resource_id', label: '资源ID' },
        { key: 'client_ip', label: '客户端IP' },
        { key: 'status', label: '状态' },
        { key: 'anomaly_type', label: '异常类型' },
        { key: 'login_at', label: '登录时间' },
        { key: 'logout_at', label: '登出时间' },
        { key: 'duration_seconds', label: '时长秒' },
      ],
      rows
    )
    ElMessage.success(`已导出 ${rows.length} 条登录审计记录`)
  } catch (error) {
    ElMessage.error('导出失败: ' + (error.response?.data?.message || error.message))
  }
}

const viewDetails = (row) => {
  currentLog.value = row
  detailsVisible.value = true
}

const rowActions = (row) => [
  { label: '详情', icon: View, onClick: () => viewDetails(row), pinned: true },
]

watch(()=>route.query.resource_id,()=>{currentPage.value=1;loadLogs()})
onMounted(() => {
  loadLogs()
  loadStatistics()
})
</script>

<style scoped>
.login-audit {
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

.stat-value.success {
  color: var(--color-success);
}

.stat-value.danger {
  color: var(--color-danger);
}
</style>
