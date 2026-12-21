<template>
  <div class="ops-statistics ui-workbench">
    <PageHeader :title="&quot;运维统计&quot;" icon="Monitor" accent="var(--color-primary)" />
    <QueryFeedback :state="pageQueryState" />

    <!-- 统计卡片 -->
    <div class="statistics-grid">
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">服务器总数</div>
          <div class="stat-value">{{ pageQueryState.display(stats.totalResources) }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">在线服务器</div>
          <div class="stat-value success">{{ pageQueryState.display(stats.onlineResources) }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">活跃会话</div>
          <div class="stat-value info">{{ pageQueryState.display(stats.activeSessions) }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">今日登录</div>
          <div class="stat-value warning">{{ pageQueryState.display(stats.todayLogins) }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">今日命令</div>
          <div class="stat-value">{{ pageQueryState.display(stats.todayCommands) }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">高危命令</div>
          <div class="stat-value danger">{{ pageQueryState.display(stats.todayRiskyCommands) }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">异常登录</div>
          <div class="stat-value danger">{{ pageQueryState.display(stats.todayAnomalies) }}</div>
        </div>
      </el-card>
    </div>

    <!-- 趋势图表 -->
    <el-row :gutter="20" style="margin-top: 20px">
      <el-col :xs="24" :sm="12" :md="12">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">登录趋势（30天）</div>
          </template>
          <BaseChart :option="loginOption" height="300px" :loading="pageQueryState.panel('loadLoginTrend').loading" :empty="!!pageQueryState.panel('loadLoginTrend').error || !loginSamples" :empty-text="pageQueryState.panel('loadLoginTrend').error ? '登录趋势读取失败' : '暂无登录样本'" aria-label="最近30天登录次数趋势" />
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="12">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">命令趋势（30天）</div>
          </template>
          <BaseChart :option="commandOption" height="300px" :loading="pageQueryState.panel('loadCommandTrend').loading" :empty="!!pageQueryState.panel('loadCommandTrend').error || !commandSamples" :empty-text="pageQueryState.panel('loadCommandTrend').error ? '命令趋势读取失败' : '暂无命令样本'" aria-label="最近30天普通、风险和危险命令趋势" />
        </el-card>
      </el-col>
    </el-row>

    <!-- 排行榜 -->
    <el-row :gutter="20" style="margin-top: 20px">
      <el-col :xs="24" :sm="12" :md="12">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">活跃运维人员 Top 10</div>
          </template>
          <el-table :data="topActiveUsers" stripe style="width: 100%">
            <el-table-column prop="username" label="用户" min-width="180" />
            <el-table-column prop="login_count" label="登录次数" width="100" />
            <el-table-column prop="command_count" label="命令数" width="100" />
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="12">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">📊 Top 10 访问服务器</div>
          </template>
          <el-table :data="topAccessedResources" stripe style="width: 100%">
            <el-table-column prop="instance_name" label="服务器" min-width="180" />
            <el-table-column prop="login_count" label="登录次数" width="100" />
            <el-table-column prop="command_count" label="命令数" width="100" />
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </el-card>
      </el-col>
    </el-row>

    <!-- 高危命令排行 -->
    <el-row :gutter="20" style="margin-top: 20px">
      <el-col :xs="24">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">高危命令 Top 10</div>
          </template>
          <el-table :data="topRiskyCommands" stripe style="width: 100%">
            <el-table-column prop="command" label="命令" min-width="160" show-overflow-tooltip />
            <el-table-column prop="count" label="执行次数" width="100" />
            <el-table-column prop="risk_level" label="风险等级" width="110">
              <template #default="{ row }">
                <el-tag :type="row.risk_level === 'danger' ? 'danger' : 'warning'">
                  {{ row.risk_level === 'danger' ? '危险' : '警告' }}
                </el-tag>
              </template>
            </el-table-column>
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { DataAnalysis } from '@element-plus/icons-vue'
import axios from 'axios'
import BaseChart from '@/components/BaseChart.vue'
import { chartColor } from '@/utils/chart-policy'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const stats = ref({
  totalResources: 0,
  onlineResources: 0,
  activeSessions: 0,
  todayLogins: 0,
  todayCommands: 0,
  todayRiskyCommands: 0,
  todayAnomalies: 0
})

const topActiveUsers = ref([])
const topAccessedResources = ref([])
const topRiskyCommands = ref([])

const loginSeries=ref({}),commandSeries=ref({}),loginSamples=ref(0),commandSamples=ref(0)
const loginOption = computed(() => ({ ...loginSeries.value, color: [chartColor('green')] }))
const commandOption = computed(() => ({ ...commandSeries.value, color: ['green','amber','rose'].map(chartColor) }))
let refreshTimer=null

const loadDashboard = async () => {
  return pageQueryState.run("loadDashboard", async (_isCurrentQuery) => {

  try {
    const response = await axios.get('/api/ops/statistics/dashboard')
 if (!_isCurrentQuery()) return;

    stats.value = response.data.data
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadDashboard", error);

    console.error('加载仪表盘失败:', error)
  }

  })
}

const loadLoginTrend = async () => {
  return pageQueryState.run("loadLoginTrend", async (_isCurrentQuery) => {
loginSamples.value=0;loginSeries.value={}


  try {
    const response = await axios.get('/api/ops/statistics/login-trend', {
      params: { days: 30 }
    })
 if (!_isCurrentQuery()) return;


    const trendData = response.data.data || []

    const dates = trendData.map(d => d.date || '')
    const counts = trendData.map(d => d.count || 0)

    loginSamples.value=trendData.length
    const option = {
      tooltip: {
        trigger: 'axis'
      },
      grid: {
        left: '3%',
        right: '4%',
        bottom: '3%',
        containLabel: true
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: dates
      },
      yAxis: {
        type: 'value'
      },
      series: [{
        data: counts,
        type: 'line',
        smooth: true,
        areaStyle: { opacity: 0.2 }
      }]
    }
    loginSeries.value=option
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadLoginTrend", error);

    console.error('加载登录趋势失败:', error)
  }

  })
}

const loadCommandTrend = async () => {
  return pageQueryState.run("loadCommandTrend", async (_isCurrentQuery) => {
commandSamples.value=0;commandSeries.value={}


  try {
    const response = await axios.get('/api/ops/statistics/command-trend', {
      params: { days: 30 }
    })
 if (!_isCurrentQuery()) return;


    const trendData = response.data.data || []

    const dates = trendData.map(d => d.date || '')
    const normalCounts = trendData.map(d => d.normal_count || 0)
    const riskyCounts = trendData.map(d => d.risky_count || 0)
    const dangerCounts = trendData.map(d => d.danger_count || 0)

    commandSamples.value=trendData.length
    const option = {
      tooltip: {
        trigger: 'axis'
      },
      grid: {
        left: '3%',
        right: '4%',
        bottom: '3%',
        containLabel: true
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: dates
      },
      yAxis: {
        type: 'value'
      },
      legend: {
        data: ['正常', '警告', '危险']
      },
      series: [
        {
          name: '正常',
          data: normalCounts,
          type: 'line',
          smooth: true,
        },
        {
          name: '警告',
          data: riskyCounts,
          type: 'line',
          smooth: true,
        },
        {
          name: '危险',
          data: dangerCounts,
          type: 'line',
          smooth: true,
        }
      ]
    }
    commandSeries.value=option
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadCommandTrend", error);

    console.error('加载命令趋势失败:', error)
  }

  })
}

const loadTopActiveUsers = async () => {
  return pageQueryState.run("loadTopActiveUsers", async (_isCurrentQuery) => {
topActiveUsers.value=[]


  try {
    const response = await axios.get('/api/ops/statistics/top-active-users', {
      params: { limit: 10 }
    })
 if (!_isCurrentQuery()) return;

    topActiveUsers.value = response.data.data || []
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadTopActiveUsers", error);

    console.error('加载活跃用户失败:', error)
  }

  })
}

const loadTopAccessedResources = async () => {
  return pageQueryState.run("loadTopAccessedResources", async (_isCurrentQuery) => {
topAccessedResources.value=[]


  try {
    const response = await axios.get('/api/ops/statistics/top-accessed-resources', {
      params: { limit: 10 }
    })
 if (!_isCurrentQuery()) return;

    topAccessedResources.value = response.data.data || []
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadTopAccessedResources", error);

    console.error('加载热门资源失败:', error)
  }

  })
}

const loadTopRiskyCommands = async () => {
  return pageQueryState.run("loadTopRiskyCommands", async (_isCurrentQuery) => {
topRiskyCommands.value=[]


  try {
    const response = await axios.get('/api/ops/statistics/top-risky-commands', {
      params: { limit: 10 }
    })
 if (!_isCurrentQuery()) return;

    topRiskyCommands.value = response.data.data || []
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadTopRiskyCommands", error);

    console.error('加载高危命令失败:', error)
  }

  })
}

const loadStatistics = async () => {
  return pageQueryState.run("loadStatistics", async (_isCurrentQuery) => {

  try {
    await Promise.all([
      loadDashboard(),
      loadLoginTrend(),
      loadCommandTrend(),
      loadTopActiveUsers(),
      loadTopAccessedResources(),
      loadTopRiskyCommands()
    ])
 if (!_isCurrentQuery()) return;

  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadStatistics", error);

    ElMessage.error('加载统计数据失败')
  }

  })
}

onMounted(() => {
  loadStatistics()
  // 每30秒刷新一次数据，保存句柄以便卸载时清理。
  refreshTimer = setInterval(()=>{if(document.visibilityState==='visible'&&!pageQueryState.loading)loadStatistics()},30000)
})

onUnmounted(() => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
})
</script>

<style scoped>
.ops-statistics {
  padding: 20px;
}

.statistics-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 20px;
  margin-top: 20px;
}

.stat-card {
  cursor: pointer;
  transition: all 0.3s ease;
  border-radius: 4px;
}

.stat-card:hover {
  transform: translateY(-4px);
  box-shadow: 0 8px 16px rgba(0, 0, 0, 0.1);
}

.stat-content {
  padding: 20px;
  text-align: center;
}

.stat-label {
  font-size: 13px;
  color: var(--text-tertiary);
  margin-bottom: 12px;
  font-weight: 500;
}

.stat-value {
  font-size: 36px;
  font-weight: bold;
  color: var(--color-primary-light);
}

.stat-value.success {
  color: var(--color-success);
}

.stat-value.info {
  color: var(--text-tertiary);
}

.stat-value.warning {
  color: var(--color-warning);
}

.stat-value.danger {
  color: var(--color-danger);
}

.chart-card {
  width: 100%;
}

.card-header {
  font-weight: bold;
  font-size: 14px;
  color: var(--text-primary);
}
</style>
