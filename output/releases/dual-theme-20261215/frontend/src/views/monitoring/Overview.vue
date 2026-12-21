<template>
  <div class="monitoring-page ui-workbench">
    <PageHeader :title="&quot;监控总览&quot;" :description="&quot;统一展示 Prometheus、AlertManager、资产、应用和 Kubernetes 的真实监控状态&quot;" icon="Monitor" accent="var(--color-primary)"><template #actions><el-button :icon="Refresh" type="primary" @click="loadAll">刷新</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <el-row :gutter="16" class="metric-grid">
      <el-col v-for="item in metrics" :key="item.key" :xs="12" :sm="8" :lg="6">
        <div class="metric-tile" :class="{ 'is-warning': item.key === 'firing' && Number(item.value) > 0, 'is-critical': item.key === 'critical' && Number(item.value) > 0 }">
          <span>{{ item.label }}</span>
          <strong>{{ item.value }}</strong>
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="16">
      <el-col :xs="24" :lg="14">
        <section class="panel">
          <div class="panel-title">资源与告警分布</div>
          <BaseChart :option="chartOption" height="310px" :loading="pageQueryState.loading" :empty="!!pageQueryState.error || !pageQueryState.hasData" :empty-text="pageQueryState.error ? '监控分布读取失败' : '等待监控数据'" aria-label="监控资源与告警分布" />
        </section>
      </el-col>
      <el-col :xs="24" :lg="10">
        <section class="panel">
          <div class="panel-title">数据源状态</div>
          <el-table v-loading="(loading) || pageQueryState.loading" :data="datasources" height="310">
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
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </section>
      </el-col>
    </el-row>

    <section class="panel">
      <div class="panel-title">最新告警</div>
      <el-table v-loading="(loading) || pageQueryState.loading" :data="alerts" height="300" empty-text="暂无告警记录">
        <el-table-column prop="name" label="告警名称" min-width="180" />
        <el-table-column prop="severity" label="等级" width="110">
          <template #default="{ row }">
            <el-tag :type="severityType(row.severity)">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column prop="source" label="来源" width="120" />
        <el-table-column prop="summary" label="摘要" min-width="160" show-overflow-tooltip />
        <el-table-column prop="starts_at" label="开始时间" width="170" />
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无告警记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>
  </div>
</template>

<script setup>
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, chartGradient, token } from '@/utils/chart-policy'

import { computed, onMounted, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()

const overview = ref({})
const datasources = ref([])
const alerts = ref([])

const metrics = computed(() => [
  { key: 'datasource', label: '数据源', value: pageQueryState.display(overview.value.datasource_count ?? 0) },
  { key: 'target', label: '监控目标', value: pageQueryState.display(overview.value.target_count ?? 0) },
  { key: 'firing', label: '触发告警', value: pageQueryState.display(overview.value.firing_alert_count ?? 0) },
  { key: 'critical', label: '严重告警', value: pageQueryState.display(overview.value.critical_alert_count ?? 0) },
  { key: 'resource', label: '云资源', value: pageQueryState.display(overview.value.resource_count ?? 0) },
  { key: 'k8s', label: 'K8S集群', value: pageQueryState.display(overview.value.k8s_cluster_count ?? 0) },
  { key: 'app', label: '应用', value: pageQueryState.display(overview.value.application_count ?? 0) },
  { key: 'activeDs', label: '活跃数据源', value: pageQueryState.display(overview.value.active_datasource_count ?? 0) },
])

function severityType(severity) {
  return ['critical', 'fatal'].includes(severity) ? 'danger' : severity === 'warning' ? 'warning' : 'info'
}

const chartOption=computed(()=>({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { top: 32, left: 8, right: 8, bottom: 12, containLabel: true },
    xAxis: { type: 'category', data: ['资源', '应用', '集群', '目标', '告警'], axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1 },
    series: [{
      type: 'bar',
      data: [
        overview.value.resource_count || 0,
        overview.value.application_count || 0,
        overview.value.k8s_cluster_count || 0,
        overview.value.target_count || 0,
        overview.value.firing_alert_count || 0,
      ].map((value, index) => ({
        value, itemStyle: { color: chartGradient(chartColor(['blue', 'violet', 'green', 'cyan', 'amber'][index])) },
      })),
      itemStyle: { borderRadius: [4, 4, 0, 0] },
      label: { show: true, position: 'top', color: token('--text-primary'), fontWeight: 600 },
      barWidth: '45%', barMaxWidth: 36,
    }],
  }))

async function loadAll() {
  return pageQueryState.run('loadAll', async isCurrent => {
    overview.value = {}
    datasources.value = []
    alerts.value = []
    const [overviewData, datasourcePage, alertPage] = await Promise.all([
      api.getOverview(), api.listDatasources({ page_size: 20 }), api.listAlerts({ page_size: 10 }),
    ])
    if (!isCurrent()) return
    overview.value = overviewData || {}
    datasources.value = datasourcePage?.items || []
    alerts.value = alertPage?.items || []
  })
}

onMounted(() => {
  loadAll()

})

</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; font-weight: 700; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.monitoring-page > .el-row { row-gap: 16px; }
.monitoring-page > .metric-grid { row-gap: 12px; }
.metric-tile { min-height: 92px; padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); display: flex; flex-direction: column; justify-content: space-between; }
.metric-tile span { color: var(--text-tertiary); font-size: 13px; }
.metric-tile strong { color: var(--text-primary); font-size: 28px; line-height: 1; font-variant-numeric: tabular-nums; }
.metric-tile.is-warning { --signal: var(--color-warning); }
.metric-tile.is-critical { --signal: var(--color-danger); }
.metric-tile:is(.is-warning,.is-critical) {
  border-color: color-mix(in srgb, var(--signal) 25%, var(--border-color));
  background: linear-gradient(115deg, color-mix(in srgb, var(--signal) 8%, var(--bg-container)), var(--bg-container));
}
.metric-tile:is(.is-warning,.is-critical) strong { color: var(--signal); }
.panel { padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.panel-title { margin-bottom: 12px; color: var(--text-primary); font-weight: 700; }
.chart { height: 310px; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
