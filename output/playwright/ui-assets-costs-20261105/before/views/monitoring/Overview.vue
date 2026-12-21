<template>
  <div class="monitoring-page">
    <div class="page-head">
      <div>
        <h2>监控总览</h2>
        <p>统一展示 Prometheus、AlertManager、CMDB、应用和 Kubernetes 的真实监控状态</p>
      </div>
      <el-button :icon="Refresh" type="primary" @click="loadAll">刷新</el-button>
    </div>

    <el-row :gutter="16" class="metric-grid">
      <el-col v-for="item in metrics" :key="item.key" :xs="12" :sm="8" :lg="6">
        <div class="metric-tile">
          <span>{{ item.label }}</span>
          <strong>{{ item.value }}</strong>
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="16">
      <el-col :xs="24" :lg="14">
        <section class="panel">
          <div class="panel-title">资源与告警分布</div>
          <div ref="chartRef" class="chart"></div>
        </section>
      </el-col>
      <el-col :xs="24" :lg="10">
        <section class="panel">
          <div class="panel-title">数据源状态</div>
          <el-table v-loading="loading" :data="datasources" height="310">
            <el-table-column prop="name" label="名称" min-width="180" />
            <el-table-column prop="datasource_type" label="类型" width="110" />
            <el-table-column prop="status" label="状态" width="120">
              <template #default="{ row }">
                <el-tag :type="row.status === 'active' ? 'success' : row.status === 'error' ? 'danger' : 'info'">
                  {{ row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="last_sync_at" label="同步时间" width="170" />
          </el-table>
        </section>
      </el-col>
    </el-row>

    <section class="panel">
      <div class="panel-title">最新告警</div>
      <el-table v-loading="loading" :data="alerts" height="300" empty-text="暂无告警记录">
        <el-table-column prop="name" label="告警名称" min-width="180" />
        <el-table-column prop="severity" label="等级" width="110">
          <template #default="{ row }">
            <el-tag :type="severityType(row.severity)">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120" />
        <el-table-column prop="source" label="来源" width="120" />
        <el-table-column prop="summary" label="摘要" min-width="160" show-overflow-tooltip />
        <el-table-column prop="starts_at" label="开始时间" width="170" />
      </el-table>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import '@/utils/chart-policy'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'

const loading = ref(false)
const overview = ref({})
const datasources = ref([])
const alerts = ref([])
const chartRef = ref(null)
let chart

const metrics = computed(() => [
  { key: 'datasource', label: '数据源', value: overview.value.datasource_count ?? 0 },
  { key: 'target', label: '监控目标', value: overview.value.target_count ?? 0 },
  { key: 'firing', label: '触发告警', value: overview.value.firing_alert_count ?? 0 },
  { key: 'critical', label: '严重告警', value: overview.value.critical_alert_count ?? 0 },
  { key: 'resource', label: 'CMDB资源', value: overview.value.resource_count ?? 0 },
  { key: 'k8s', label: 'K8S集群', value: overview.value.k8s_cluster_count ?? 0 },
  { key: 'app', label: '应用', value: overview.value.application_count ?? 0 },
  { key: 'activeDs', label: '活跃数据源', value: overview.value.active_datasource_count ?? 0 },
])

function severityType(severity) {
  return ['critical', 'fatal'].includes(severity) ? 'danger' : severity === 'warning' ? 'warning' : 'info'
}

function drawChart() {
  if (!chartRef.value) return
  chart = chart || echarts.init(chartRef.value, 'dark')
  chart.setOption({
    backgroundColor: 'transparent',
    tooltip: {},
    grid: { top: 36, left: 42, right: 24, bottom: 36 },
    xAxis: { type: 'category', data: ['资源', '应用', '集群', 'Targets', '告警'] },
    yAxis: { type: 'value' },
    series: [{
      type: 'bar',
      data: [
        overview.value.resource_count || 0,
        overview.value.application_count || 0,
        overview.value.k8s_cluster_count || 0,
        overview.value.target_count || 0,
        overview.value.firing_alert_count || 0,
      ],
      itemStyle: { color: '#4dcbff' },
      barWidth: 32,
    }],
  })
}

async function loadAll() {
  loading.value = true
  try {
    const [overviewData, datasourcePage, alertPage] = await Promise.all([
      api.getOverview(),
      api.listDatasources({ page_size: 20 }),
      api.listAlerts({ page_size: 10 }),
    ])
    overview.value = overviewData || {}
    datasources.value = datasourcePage?.items || []
    alerts.value = alertPage?.items || []
    await nextTick()
    drawChart()
  } finally {
    loading.value = false
  }
}

function resizeChart() {
  chart?.resize()
}

onMounted(() => {
  loadAll()
  window.addEventListener('resize', resizeChart)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
  chart?.dispose()
})
</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; font-weight: 700; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.metric-grid { margin-bottom: 16px; }
.metric-tile { min-height: 92px; padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); display: flex; flex-direction: column; justify-content: space-between; }
.metric-tile span { color: var(--text-tertiary); font-size: 13px; }
.metric-tile strong { color: var(--text-primary); font-size: 28px; line-height: 1; }
.panel { margin-bottom: 16px; padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.panel-title { margin-bottom: 12px; color: var(--text-primary); font-weight: 700; }
.chart { height: 310px; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
