<template>
  <div class="ops-statistics">
    <el-page-header :icon="DataAnalysis" title="运维统计" content="运维中心" />

    <!-- 统计卡片 -->
    <div class="statistics-grid">
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">服务器总数</div>
          <div class="stat-value">{{ stats.totalResources }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">在线服务器</div>
          <div class="stat-value success">{{ stats.onlineResources }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">活跃会话</div>
          <div class="stat-value info">{{ stats.activeSessions }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">今日登录</div>
          <div class="stat-value warning">{{ stats.todayLogins }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">今日命令</div>
          <div class="stat-value">{{ stats.todayCommands }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">高危命令</div>
          <div class="stat-value danger">{{ stats.todayRiskyCommands }}</div>
        </div>
      </el-card>
      <el-card class="stat-card">
        <div class="stat-content">
          <div class="stat-label">异常登录</div>
          <div class="stat-value danger">{{ stats.todayAnomalies }}</div>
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
          <div id="login-trend-chart" style="height: 300px" />
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="12">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">命令趋势（30天）</div>
          </template>
          <div id="command-trend-chart" style="height: 300px" />
        </el-card>
      </el-col>
    </el-row>

    <!-- 排行榜 -->
    <el-row :gutter="20" style="margin-top: 20px">
      <el-col :xs="24" :sm="12" :md="12">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">🎯 Top 10 活跃运维人员</div>
          </template>
          <el-table :data="topActiveUsers" stripe style="width: 100%">
            <el-table-column prop="username" label="用户" min-width="180" />
            <el-table-column prop="login_count" label="登录次数" width="100" />
            <el-table-column prop="command_count" label="命令数" width="100" />
          </el-table>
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
          </el-table>
        </el-card>
      </el-col>
    </el-row>

    <!-- 高危命令排行 -->
    <el-row :gutter="20" style="margin-top: 20px">
      <el-col :xs="24">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">⚠️ Top 10 高危命令</div>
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
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { DataAnalysis } from '@element-plus/icons-vue'
import axios from 'axios'
import * as echarts from 'echarts'
import '@/utils/chart-policy'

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

// echarts 实例与定时器句柄：统一在 onUnmounted 释放，避免内存泄漏。
let loginChart = null
let commandChart = null
let refreshTimer = null

const handleResize = () => {
  loginChart?.resize()
  commandChart?.resize()
}

const loadDashboard = async () => {
  try {
    const response = await axios.get('/api/ops/statistics/dashboard')
    stats.value = response.data.data
  } catch (error) {
    console.error('加载仪表盘失败:', error)
  }
}

const loadLoginTrend = async () => {
  try {
    const response = await axios.get('/api/ops/statistics/login-trend', {
      params: { days: 30 }
    })

    const trendData = response.data.data || []

    const dates = trendData.map(d => d.date || '')
    const counts = trendData.map(d => d.count || 0)

    const el = document.getElementById('login-trend-chart')
    if (!el) return
    loginChart?.dispose()
    loginChart = echarts.init(el)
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
        itemStyle: { color: '#67c23a' },
        areaStyle: { color: 'rgba(103, 194, 58, 0.2)' }
      }]
    }
    loginChart.setOption(option)
  } catch (error) {
    console.error('加载登录趋势失败:', error)
  }
}

const loadCommandTrend = async () => {
  try {
    const response = await axios.get('/api/ops/statistics/command-trend', {
      params: { days: 30 }
    })

    const trendData = response.data.data || []

    const dates = trendData.map(d => d.date || '')
    const normalCounts = trendData.map(d => d.normal_count || 0)
    const riskyCounts = trendData.map(d => d.risky_count || 0)
    const dangerCounts = trendData.map(d => d.danger_count || 0)

    const el = document.getElementById('command-trend-chart')
    if (!el) return
    commandChart?.dispose()
    commandChart = echarts.init(el)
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
          itemStyle: { color: '#67c23a' }
        },
        {
          name: '警告',
          data: riskyCounts,
          type: 'line',
          smooth: true,
          itemStyle: { color: '#e6a23c' }
        },
        {
          name: '危险',
          data: dangerCounts,
          type: 'line',
          smooth: true,
          itemStyle: { color: '#f56c6c' }
        }
      ]
    }
    commandChart.setOption(option)
  } catch (error) {
    console.error('加载命令趋势失败:', error)
  }
}

const loadTopActiveUsers = async () => {
  try {
    const response = await axios.get('/api/ops/statistics/top-active-users', {
      params: { limit: 10 }
    })
    topActiveUsers.value = response.data.data || []
  } catch (error) {
    console.error('加载活跃用户失败:', error)
  }
}

const loadTopAccessedResources = async () => {
  try {
    const response = await axios.get('/api/ops/statistics/top-accessed-resources', {
      params: { limit: 10 }
    })
    topAccessedResources.value = response.data.data || []
  } catch (error) {
    console.error('加载热门资源失败:', error)
  }
}

const loadTopRiskyCommands = async () => {
  try {
    const response = await axios.get('/api/ops/statistics/top-risky-commands', {
      params: { limit: 10 }
    })
    topRiskyCommands.value = response.data.data || []
  } catch (error) {
    console.error('加载高危命令失败:', error)
  }
}

const loadStatistics = async () => {
  try {
    await Promise.all([
      loadDashboard(),
      loadLoginTrend(),
      loadCommandTrend(),
      loadTopActiveUsers(),
      loadTopAccessedResources(),
      loadTopRiskyCommands()
    ])
  } catch (error) {
    ElMessage.error('加载统计数据失败')
  }
}

onMounted(() => {
  loadStatistics()
  // resize 监听只加一次（此前每次图表初始化都重复添加，造成泄漏）。
  window.addEventListener('resize', handleResize)
  // 每30秒刷新一次数据，保存句柄以便卸载时清理。
  refreshTimer = setInterval(loadStatistics, 30000)
})

onUnmounted(() => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
  window.removeEventListener('resize', handleResize)
  loginChart?.dispose()
  loginChart = null
  commandChart?.dispose()
  commandChart = null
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
  color: #909399;
  margin-bottom: 12px;
  font-weight: 500;
}

.stat-value {
  font-size: 36px;
  font-weight: bold;
  color: #1677ff;
}

.stat-value.success {
  color: #67c23a;
}

.stat-value.info {
  color: #909399;
}

.stat-value.warning {
  color: #e6a23c;
}

.stat-value.danger {
  color: #f56c6c;
}

.chart-card {
  width: 100%;
}

.card-header {
  font-weight: bold;
  font-size: 14px;
  color: #333;
}
</style>
