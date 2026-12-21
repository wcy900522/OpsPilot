<template>
  <div class="cloud-page cloud-overview" v-loading="loading">
    <header class="page-head">
      <div class="page-copy">
        <span class="page-kicker">Cloud Resource Center</span>
        <h2>云资源概览</h2>
        <p>以统一资产库为准，聚合资源态势、覆盖范围和治理信号。</p>
      </div>
      <el-button type="primary" :icon="Refresh" @click="loadAll">刷新数据</el-button>
    </header>

    <MetricRail :items="headlineMetrics" class="headline-rail">
      <template #actions>
        <span class="rail-note">统一资产库 · 不包含费用口径</span>
      </template>
    </MetricRail>

    <section class="signal-grid" aria-label="资源治理信号">
      <button
        v-for="item in operationalMetrics"
        :key="item.key"
        class="signal-tile"
        :class="`is-${item.tone}`"
        type="button"
        @click="navigate(item)"
      >
        <span class="signal-accent" :style="{ background: item.color }"></span>
        <span class="signal-icon" :style="{ color: item.color, background: `${item.color}18` }">
          <el-icon><component :is="item.icon" /></el-icon>
        </span>
        <span class="signal-copy">
          <span class="signal-label">{{ item.label }}</span>
          <strong>{{ item.value }}</strong>
        </span>
        <span class="signal-hint">{{ item.hint }}</span>
      </button>
    </section>

    <el-row :gutter="16" class="overview-row chart-row">
      <el-col :xs="24" :lg="14">
        <section class="panel panel--chart">
          <div class="panel-head">
            <div>
              <span class="panel-kicker">Inventory Mix</span>
              <h3>资源类型分布</h3>
              <p>按当前纳管资源数量排序</p>
            </div>
            <span class="panel-total">{{ typeChartData.length }} 类</span>
          </div>
          <div ref="typeChartRef" class="chart chart--type"></div>
        </section>
      </el-col>
      <el-col :xs="24" :lg="10">
        <section class="panel panel--chart">
          <div class="panel-head">
            <div>
              <span class="panel-kicker">Provider Coverage</span>
              <h3>云厂商覆盖</h3>
              <p>各云平台的资产占比</p>
            </div>
            <span class="panel-total">{{ cloudChartData.length }} 家</span>
          </div>
          <div ref="cloudChartRef" class="chart chart--cloud"></div>
        </section>
      </el-col>
    </el-row>

    <el-row :gutter="16" class="overview-row distribution-row">
      <el-col :xs="24" :lg="14">
        <section class="panel footprint-panel">
          <div class="panel-head">
            <div>
              <span class="panel-kicker">Regional Footprint</span>
              <h3>地域资源密度</h3>
              <p>展示纳管资源最多的地域</p>
            </div>
            <span class="panel-total">{{ topRegions.length }} 个地域</span>
          </div>
          <div v-if="topRegions.length" class="footprint-list">
            <button
              v-for="(region, index) in topRegions"
              :key="region.name"
              class="footprint-row"
              type="button"
              @click="navigate({ query: { region: region.rawName } })"
            >
              <span class="footprint-rank">{{ String(index + 1).padStart(2, '0') }}</span>
              <span class="footprint-name">{{ region.name }}</span>
              <span class="footprint-bar"><i :style="{ width: `${region.percent}%` }"></i></span>
              <strong>{{ region.value }}</strong>
            </button>
          </div>
          <el-empty v-else description="暂无地域数据" :image-size="58" />
        </section>
      </el-col>
      <el-col :xs="24" :lg="10">
        <section class="panel status-panel">
          <div class="panel-head">
            <div>
              <span class="panel-kicker">Lifecycle State</span>
              <h3>资源状态分布</h3>
              <p>异常状态优先显示</p>
            </div>
            <span class="panel-total">{{ statusRows.length }} 项</span>
          </div>
          <div v-if="statusRows.length" class="status-list">
            <button
              v-for="state in statusRows"
              :key="state.rawName"
              class="status-row"
              type="button"
              @click="navigate({ query: { status: state.rawName } })"
            >
              <span class="status-indicator" :class="`is-${state.tone}`"></span>
              <span class="status-name">{{ state.name }}</span>
              <span class="status-share">{{ state.percent }}%</span>
              <strong>{{ state.value }}</strong>
            </button>
          </div>
          <el-empty v-else description="暂无状态数据" :image-size="58" />
        </section>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import '@/utils/chart-policy'
import {
  Camera,
  DataAnalysis,
  Monitor,
  PriceTag,
  Refresh,
  VideoPause,
  WarningFilled,
} from '@element-plus/icons-vue'
import MetricRail from '@/components/common/MetricRail.vue'
import { CHART_COLORS, chartTheme, cloudLabel, resourceStatusLabel, resourceTypeLabel } from '@/constants'
import * as api from '@/api/cloudResourceCenter'

const router = useRouter()
const loading = ref(false)
const overview = ref({})
const typeChartRef = ref(null)
const cloudChartRef = ref(null)
let typeChart
let cloudChart

const headlineMetrics = computed(() => [
  { key: 'total', label: '纳管资源', value: overview.value.total_resources ?? 0, tone: 'accent' },
  { key: 'new', label: '24h 新发现', value: overview.value.new_resources_24h ?? 0, tone: 'success' },
  { key: 'accounts', label: '活跃账号', value: overview.value.active_accounts ?? 0, tone: 'success' },
])

const operationalMetrics = computed(() => [
  { key: 'running', label: '运行中资源', value: overview.value.running_resources ?? 0, hint: '稳定运行', icon: Monitor, color: '#45d6a1', tone: 'success', query: { status: 'Running' } },
  { key: 'stopped', label: '停机资源', value: overview.value.stopped_resources ?? 0, hint: '等待处置', icon: VideoPause, color: '#f0b45a', tone: 'warning', query: { status: 'Stopped' } },
  { key: 'abnormal', label: '异常资源', value: overview.value.abnormal_resources ?? 0, hint: '需要检查', icon: WarningFilled, color: '#ff667a', tone: 'danger' },
  { key: 'missing', label: '失联资源', value: overview.value.missing_resources ?? 0, hint: '上游已不可见', icon: WarningFilled, color: '#e98194', tone: 'danger', query: { inventory_state: 'missing' } },
  { key: 'drift', label: '配置漂移', value: overview.value.drifted_resources ?? 0, hint: overview.value.drift_observed_at ? '最新对账事实' : '尚未执行检查', icon: DataAnalysis, color: '#ff8f70', tone: 'danger', query: { drift_status: 'drifted' } },
  { key: 'untagged', label: '未绑定标签', value: overview.value.untagged_resources ?? 0, hint: '治理待补充', icon: PriceTag, color: '#9b8afb', tone: 'violet', route: '/cloud-resource-center/tags' },
  { key: 'snapshots', label: '快照数量', value: overview.value.snapshots ?? 0, hint: '恢复点库存', icon: Camera, color: '#77a9ff', tone: 'info', route: '/cloud-resource-center/snapshots' },
])

const typeChartData = computed(() =>
  (overview.value.by_type || [])
    .map((item) => ({ ...item, rawName: item.name, name: resourceTypeLabel(item.name) }))
    .slice(0, 8),
)

const cloudChartData = computed(() =>
  (overview.value.by_cloud || []).map((item) => ({ ...item, rawName: item.name, name: cloudLabel(item.name) })),
)

const topRegions = computed(() => {
  const items = (overview.value.by_region || []).slice(0, 8)
  const max = Math.max(...items.map((item) => item.value || 0), 1)
  return items.map((item) => ({
    ...item,
    rawName: item.name,
    percent: Math.max(6, Math.round(((item.value || 0) / max) * 100)),
  }))
})

function statusTone(status) {
  const key = String(status || '').toLowerCase()
  if (key === 'running' || key === 'available') return 'success'
  if (key === 'stopped') return 'info'
  if (key === 'unknown' || key === 'missing') return 'danger'
  return 'warning'
}

const statusRows = computed(() => {
  const level = { danger: 0, warning: 1, info: 2, success: 3 }
  const total = Math.max(overview.value.total_resources || 0, 1)
  return (overview.value.by_status || [])
    .map((item) => ({
      ...item,
      rawName: item.name,
      name: resourceStatusLabel(item.name),
      tone: statusTone(item.name),
      percent: Math.round(((item.value || 0) / total) * 100),
    }))
    .sort((a, b) => level[a.tone] - level[b.tone] || b.value - a.value)
})

function navigate(item) {
  if (item.route) {
    router.push(item.route)
    return
  }
  router.push({ path: '/cloud-resource-center/resources', query: item.query || {} })
}

function chartTooltip() {
  return {
    backgroundColor: '#101620',
    borderColor: 'rgba(202, 216, 236, 0.16)',
    borderWidth: 1,
    textStyle: { color: '#f3f6fa' },
  }
}

function drawTypeChart() {
  if (!typeChartRef.value) return
  typeChart = typeChart || echarts.init(typeChartRef.value)
  typeChart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, ...chartTooltip() },
    grid: { top: 12, right: 24, bottom: 12, left: 10, containLabel: true },
    xAxis: { type: 'value', axisLabel: chartTheme.axisLabel, splitLine: chartTheme.splitLine },
    yAxis: {
      type: 'category',
      data: typeChartData.value.map((item) => item.name).reverse(),
      axisLine: chartTheme.axisLine,
      axisTick: { show: false },
      axisLabel: { color: '#aab4c3', fontSize: 12 },
    },
    series: [{
      type: 'bar',
      barMaxWidth: 18,
      data: typeChartData.value.map((item, index) => ({
        value: item.value,
        itemStyle: { color: CHART_COLORS[index % CHART_COLORS.length], borderRadius: [0, 5, 5, 0] },
      })).reverse(),
      label: { show: true, position: 'right', color: '#aab4c3', fontSize: 11 },
    }],
  }, true)
}

function drawCloudChart() {
  if (!cloudChartRef.value) return
  cloudChart = cloudChart || echarts.init(cloudChartRef.value)
  cloudChart.setOption({
    backgroundColor: 'transparent',
    color: CHART_COLORS,
    tooltip: { trigger: 'item', ...chartTooltip(), formatter: '{b}<br/>{c} 个资源 ({d}%)' },
    title: {
      text: String(overview.value.total_resources ?? 0),
      subtext: '纳管资源',
      left: 'center',
      top: '39%',
      textStyle: { color: '#f3f6fa', fontSize: 28, fontWeight: 700 },
      subtextStyle: { color: '#707b8c', fontSize: 12 },
    },
    legend: {
      type: 'scroll',
      bottom: 0,
      icon: 'circle',
      itemWidth: 7,
      itemHeight: 7,
      textStyle: { color: '#aab4c3', fontSize: 12 },
    },
    series: [{
      type: 'pie',
      radius: ['52%', '72%'],
      center: ['50%', '47%'],
      data: cloudChartData.value,
      label: { show: false },
      itemStyle: { borderColor: '#0e131b', borderWidth: 3 },
    }],
  }, true)
}

async function loadAll() {
  loading.value = true
  try {
    overview.value = await api.getOverview()
    await nextTick()
    drawTypeChart()
    drawCloudChart()
  } finally {
    loading.value = false
  }
}

function resizeCharts() {
  typeChart?.resize()
  cloudChart?.resize()
}

onMounted(() => {
  loadAll()
  window.addEventListener('resize', resizeCharts)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeCharts)
  typeChart?.dispose()
  cloudChart?.dispose()
})
</script>

<style scoped>
.cloud-page { display: flex; flex-direction: column; gap: 16px; }

.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  padding: 0 0 16px;
  border-bottom: 1px solid var(--border-color);
}

.page-copy { min-width: 0; }
.page-kicker,
.panel-kicker {
  display: block;
  color: var(--color-accent);
  font-size: 11px;
  font-weight: 800;
  line-height: 1;
  letter-spacing: 0;
}

.page-head h2 {
  margin: 7px 0 6px;
  color: var(--text-primary);
  font-size: 23px;
  font-weight: 750;
  line-height: 1.15;
}

.page-head p { margin: 0; color: var(--text-secondary); font-size: 13px; }
.headline-rail { min-height: 64px; }
.rail-note { color: var(--text-tertiary); font-size: 12px; white-space: nowrap; }

.signal-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 10px;
}

.signal-tile {
  position: relative;
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr);
  grid-template-rows: auto auto;
  gap: 9px 11px;
  min-height: 112px;
  padding: 14px;
  overflow: hidden;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--bg-container);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  box-shadow: var(--shadow-panel);
  transition: transform var(--motion-fast) var(--ease-out), border-color var(--motion-fast) var(--ease-out), background var(--motion-fast) var(--ease-out);
}

.signal-tile:hover {
  transform: translateY(-1px);
  border-color: color-mix(in srgb, var(--tile-color, var(--color-accent)) 46%, var(--border-color));
  background: var(--bg-container-strong);
}
.signal-tile:active { transform: translateY(0); }
.signal-tile:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.signal-accent { position: absolute; top: 0; bottom: 0; left: 0; width: 2px; }
.signal-icon { display: inline-flex; width: 34px; height: 34px; align-items: center; justify-content: center; border: 1px solid color-mix(in srgb, currentColor 26%, transparent); border-radius: 6px; }
.signal-copy { display: flex; min-width: 0; flex-direction: column; gap: 6px; }
.signal-label { overflow: hidden; color: var(--text-tertiary); font-size: 12px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.signal-copy strong { color: var(--text-primary); font-size: 26px; font-weight: 750; font-variant-numeric: tabular-nums; line-height: 1; }
.signal-hint { grid-column: 1 / -1; color: var(--text-secondary); font-size: 12px; }

.overview-row { margin: 0; }
.panel {
  height: 100%;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--bg-container);
  box-shadow: var(--shadow-panel);
}

.panel--chart { min-height: 392px; padding: 16px; }
.footprint-panel,
.status-panel { min-height: 372px; padding: 16px; }

.panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; min-height: 47px; }
.panel-head h3 { margin: 6px 0 4px; color: var(--text-primary); font-size: 15px; font-weight: 700; line-height: 1.1; }
.panel-head p { margin: 0; color: var(--text-tertiary); font-size: 12px; }
.panel-total { padding: 5px 8px; border: 1px solid var(--divider); border-radius: 4px; color: var(--text-secondary); font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.chart { height: 310px; min-width: 0; }

.footprint-list,
.status-list { display: flex; flex-direction: column; margin-top: 12px; border-top: 1px solid var(--divider); }

.footprint-row {
  display: grid;
  grid-template-columns: 28px minmax(106px, 0.9fr) minmax(120px, 1.4fr) 42px;
  align-items: center;
  gap: 10px;
  min-height: 35px;
  padding: 0 4px;
  border: 0;
  border-bottom: 1px solid var(--divider);
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background var(--motion-fast) var(--ease-out);
}
.footprint-row:hover,
.status-row:hover { background: rgba(77, 203, 255, 0.055); }
.footprint-row:focus-visible,
.status-row:focus-visible { outline: none; box-shadow: inset 0 0 0 1px var(--color-accent); }
.footprint-rank { color: var(--text-tertiary); font-size: 11px; font-variant-numeric: tabular-nums; }
.footprint-name { overflow: hidden; color: var(--text-primary); font-size: 13px; text-overflow: ellipsis; white-space: nowrap; }
.footprint-bar { display: block; height: 5px; overflow: hidden; border-radius: 5px; background: var(--surface-hover); }
.footprint-bar i { display: block; height: 100%; border-radius: inherit; background: var(--color-accent); box-shadow: 0 0 10px rgba(77, 203, 255, 0.33); }
.footprint-row strong { color: var(--text-secondary); font-size: 12px; font-variant-numeric: tabular-nums; text-align: right; }

.status-row {
  display: grid;
  grid-template-columns: 8px minmax(0, 1fr) 42px 42px;
  align-items: center;
  gap: 10px;
  min-height: 45px;
  padding: 0 4px;
  border: 0;
  border-bottom: 1px solid var(--divider);
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background var(--motion-fast) var(--ease-out);
}
.status-indicator { width: 7px; height: 7px; border-radius: 50%; background: var(--text-tertiary); }
.status-indicator.is-success { background: var(--color-success); box-shadow: 0 0 8px rgba(69, 214, 161, 0.5); }
.status-indicator.is-info { background: var(--text-tertiary); }
.status-indicator.is-warning { background: var(--color-warning); }
.status-indicator.is-danger { background: var(--color-danger); box-shadow: 0 0 8px rgba(255, 102, 122, 0.42); }
.status-name { overflow: hidden; color: var(--text-primary); font-size: 13px; text-overflow: ellipsis; white-space: nowrap; }
.status-share { color: var(--text-tertiary); font-size: 12px; font-variant-numeric: tabular-nums; text-align: right; }
.status-row strong { color: var(--text-secondary); font-size: 13px; font-variant-numeric: tabular-nums; text-align: right; }

@media (max-width: 1440px) {
  .signal-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}

@media (max-width: 900px) {
  .page-head { align-items: flex-start; flex-direction: column; }
  .signal-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .chart-row :deep(.el-col + .el-col),
  .distribution-row :deep(.el-col + .el-col) { margin-top: 16px; }
}

@media (max-width: 620px) {
  .signal-grid { grid-template-columns: 1fr; }
  .headline-rail :deep(.metric-rail__item) { flex-basis: 100%; }
  .headline-rail :deep(.metric-rail__actions) { display: none; }
  .footprint-row { grid-template-columns: 24px minmax(80px, 1fr) minmax(74px, 1fr) 34px; gap: 7px; }
}
</style>
