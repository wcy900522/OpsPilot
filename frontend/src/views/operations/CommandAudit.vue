<template>
  <div class="command-audit ui-workbench">
    <PageHeader :title="&quot;命令审计&quot;" icon="Monitor" accent="var(--color-primary)" />
<el-alert v-if="route.query.resource_id" :title="`当前主机 #${route.query.resource_id} 的审计记录；统计卡片为全部授权主机范围`" type="info" :closable="false"/>
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <template #header><span>命令执行记录</span></template>
      <template #filters>
        <ListFilterBar>
            <el-input class="list-filter-search"
              v-model="searchKeyword"
              placeholder="搜索命令"
              clearable
              @keyup.enter="loadLogs"
            />
            <el-select
              v-model="filterRiskLevel"
              placeholder="高危程度"
              clearable
              @change="loadLogs"
            >
              <el-option label="全部" value="" />
              <el-option label="正常" value="normal" />
              <el-option label="警告" value="warning" />
              <el-option label="危险" value="danger" />
            </el-select>
            <el-button @click="loadLogs">搜索</el-button>
            <el-button @click="exportLogs">导出</el-button>
            <el-button @click="refreshLogs">刷新</el-button>
          </ListFilterBar>
      </template>

      <!-- 统计卡片 -->
      <div class="statistics-row">
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">总命令数</div>
          </template>
          <div class="stat-value">{{ pageQueryState.display(statistics.total_commands) }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">高危命令</div>
          </template>
          <div class="stat-value danger">{{ pageQueryState.display(statistics.danger_commands) }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">警告命令</div>
          </template>
          <div class="stat-value warning">{{ pageQueryState.display(statistics.risky_commands) }}</div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <div class="stat-header">正常率</div>
          </template>
          <div class="stat-value">{{ pageQueryState.display(statistics.normal_percentage.toFixed(1)) }}%</div>
        </el-card>
      </div>

      <!-- 命令日志表格 -->
      <el-table class="list-data-table"
        v-loading="(loading) || pageQueryState.loading"
        :data="logList"
        stripe
        style="width: 100%; margin-top: 20px"
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="command" label="命令" min-width="160" show-overflow-tooltip />
        <el-table-column prop="user_id" label="用户ID" width="80" />
        <el-table-column prop="resource_id" label="资源ID" width="80" />
        <el-table-column v-bind="listColumns.status" prop="risk_level" label="高危程度">
          <template #default="{ row }">
            <el-tag
              :type="
                row.risk_level === 'danger'
                  ? 'danger'
                  : row.risk_level === 'warning'
                  ? 'warning'
                  : 'success'
              "
            >
              {{ row.risk_level === 'normal' ? '正常' : row.risk_level === 'warning' ? '警告' : '危险' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="risk_reason" label="风险原因" min-width="160" show-overflow-tooltip />
        <el-table-column prop="exit_code" label="返回码" width="100" />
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
    <el-dialog v-model="detailsVisible" title="命令详情" width="700px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="ID">{{ currentLog?.id }}</el-descriptions-item>
        <el-descriptions-item label="命令">{{ currentLog?.command }}</el-descriptions-item>
        <el-descriptions-item label="执行结果">{{ currentLog?.result }}</el-descriptions-item>
        <el-descriptions-item label="返回码">{{ currentLog?.exit_code }}</el-descriptions-item>
        <el-descriptions-item label="高危程度">
          <el-tag :type="riskLevelType(currentLog?.risk_level)">
            {{ currentLog?.risk_level }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="风险原因">{{ currentLog?.risk_reason }}</el-descriptions-item>
        <el-descriptions-item label="客户端IP">{{ currentLog?.client_ip }}</el-descriptions-item>
        <el-descriptions-item label="执行时间">{{ currentLog?.created_at }}</el-descriptions-item>
      </el-descriptions>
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
import { DataAnalysis, View, Warning, Close } from '@element-plus/icons-vue'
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

const searchKeyword = ref('')
const filterRiskLevel = ref('')

const statistics = ref({
  total_commands: 0,
  danger_commands: 0,
  risky_commands: 0,
  normal_percentage: 0,
})

const detailsVisible = ref(false)
const currentLog = ref(null)

const loadLogs = async () => {
  return pageQueryState.run("loadLogs", async (_isCurrentQuery) => {
logList.value=[]


  loading.value = true
  try {
    const response = await axios.get('/api/ops/command-logs', {
      params: {
        resource_id: route.query.resource_id || undefined,
        page: currentPage.value,
        page_size: pageSize.value,
        keyword: searchKeyword.value || undefined,
        risk_level: filterRiskLevel.value || undefined,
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
    const response = await axios.get('/api/ops/command-logs/statistics', {
      params: { days: 30 },
    })
 if (!_isCurrentQuery()) return;

    const data = response.data.data || {}
    const total = data.total_commands || 0
    const risky = data.risky_commands || 0
    const danger = data.danger_commands || 0
    statistics.value = {
      total_commands: total,
      danger_commands: danger,
      risky_commands: risky,
      normal_percentage: data.normal_percentage ?? (total > 0 ? ((total - risky) / total) * 100 : 0),
    }
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadStatistics", error);

    console.error('加载统计失败:', error)
  }

  })
}

const refreshLogs = () => {
  currentPage.value = 1
  loadLogs()
  loadStatistics()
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
    const response = await axios.get('/api/ops/command-logs', {
      params: {
        resource_id: route.query.resource_id || undefined,
        page,
        page_size: pageSize,
        keyword: searchKeyword.value || undefined,
        risk_level: filterRiskLevel.value || undefined,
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

const exportLogs = async () => {
  try {
    const rows = await fetchAllLogsForExport()
    downloadCsv(
      `command-audit-${new Date().toISOString().slice(0, 10)}.csv`,
      [
        { key: 'id', label: 'ID' },
        { key: 'command', label: '命令' },
        { key: 'user_id', label: '用户ID' },
        { key: 'resource_id', label: '资源ID' },
        { key: 'risk_level', label: '风险等级' },
        { key: 'risk_reason', label: '风险原因' },
        { key: 'exit_code', label: '返回码' },
        { key: 'created_at', label: '执行时间' },
      ],
      rows
    )
    ElMessage.success(`已导出 ${rows.length} 条命令审计记录`)
  } catch (error) {
    ElMessage.error('导出失败: ' + (error.response?.data?.message || error.message))
  }
}

const viewDetails = (row) => {
  currentLog.value = row
  detailsVisible.value = true
}

const markDanger = async (row) => {
  try {
    await axios.post(`/api/ops/command-logs-v2/${row.id}/mark-risky`, null, {
      params: { risk_level: 'danger', risk_reason: '管理员标记' },
    })
    ElMessage.success('已标记为危险命令')
    loadLogs()
  } catch (error) {
    ElMessage.error('标记失败')
  }
}

const unmark = async (row) => {
  try {
    await axios.post(`/api/ops/command-logs-v2/${row.id}/unmark-risky`)
    ElMessage.success('已取消标记')
    loadLogs()
  } catch (error) {
    ElMessage.error('取消标记失败')
  }
}

const rowActions = (row) => [
  { label: '详情', icon: View, onClick: () => viewDetails(row), pinned: true },
  { label: '标记为危险', icon: Warning, onClick: () => markDanger(row), type: 'warning', show: row.risk_level === 'normal' },
  { label: '取消标记', icon: Close, onClick: () => unmark(row), show: row.risk_level !== 'normal' },
]

const riskLevelType = (level) => {
  return level === 'danger' ? 'danger' : level === 'warning' ? 'warning' : 'success'
}

watch(()=>route.query.resource_id,()=>{currentPage.value=1;loadLogs()})
onMounted(() => {
  loadLogs()
  loadStatistics()
})
</script>

<style scoped>
.command-audit {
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

.stat-value.danger {
  color: var(--color-danger);
}

.stat-value.warning {
  color: var(--color-warning);
}
</style>
