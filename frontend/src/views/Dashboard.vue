<template>
  <div class="page-container dashboard" v-loading="loading">

    <!-- ── 行1: 8个KPI卡 ── -->
    <el-row :gutter="14">
      <el-col v-for="(card, i) in kpiCards" :key="card.key" :xs="12" :sm="8" :md="6" :lg="3">
        <StatisticCard
          v-bind="card"
          :index="i"
          @click="card.route && $router.push(card.route)"
        />
      </el-col>
    </el-row>

    <!-- ── 行2: 资源类型统计(左) + 云厂商占比(右) ── -->
    <el-row :gutter="14" class="dash-row">
      <el-col :xs="24" :lg="14">
        <DashboardCard title="资源类型统计" :subtitle="`共 ${typeStats.length} 种 · ${typeTotal} 个`">
          <div v-if="typeList.length" class="type-grid">
            <div
              v-for="(t, i) in typeList"
              :key="t.resource_type"
              class="type-item"
              :class="{ empty: !t.value }"
            >
              <span class="type-dot" :style="{ background: CHART_COLORS[i % CHART_COLORS.length] }"></span>
              <div class="type-meta">
                <span class="type-name">{{ t.name }}</span>
                <span class="type-code">{{ t.resource_type }}</span>
              </div>
              <span class="type-count">{{ t.value }}</span>
            </div>
          </div>
          <el-empty v-else description="暂无类型数据" :image-size="70" />
        </DashboardCard>
      </el-col>
      <el-col :xs="24" :lg="10">
        <DashboardCard title="云厂商资源占比">
          <BaseChart v-if="cloudOption" :option="cloudOption" height="280px" />
          <el-empty v-else description="暂无数据" :image-size="70" />
        </DashboardCard>
      </el-col>
    </el-row>

    <!-- ── 行3: 地域分布(左) + 资源增长趋势(右) ── -->
    <el-row :gutter="14" class="dash-row">
      <el-col :xs="24" :lg="14">
        <DashboardCard title="资源地理分布" subtitle="滚轮缩放 · 拖拽平移">
          <ChinaMap v-if="regionStats.length" :regions="regionStats" height="340px" />
          <el-empty v-else description="暂无数据" :image-size="70" />
        </DashboardCard>
      </el-col>
      <el-col :xs="24" :lg="10">
        <DashboardCard title="资源增长趋势">
          <template #extra>
            <el-radio-group v-model="trendDays" size="small" @change="loadTrends">
              <el-radio-button :value="7">7天</el-radio-button>
              <el-radio-button :value="30">30天</el-radio-button>
              <el-radio-button :value="90">90天</el-radio-button>
            </el-radio-group>
          </template>
          <BaseChart v-if="trendOption" :option="trendOption" height="200px" />
          <el-empty v-else description="暂无数据" :image-size="70" />
          <!-- region Top10 below trend -->
          <div class="region-divider"></div>
          <div class="section-label text-muted">地域分布 Top 10</div>
          <BaseChart v-if="regionOption" :option="regionOption" height="200px" />
          <el-empty v-else description="暂无数据" :image-size="60" />
        </DashboardCard>
      </el-col>
    </el-row>

    <!-- ── 行4: 风险资产 + 产品种类 ── -->
    <el-row :gutter="14" class="dash-row">
      <el-col :xs="24" :lg="10">
        <DashboardCard title="风险资产" subtitle="需关注的资源">
          <RiskCard :items="riskItems" />
        </DashboardCard>
      </el-col>
      <el-col :xs="24" :lg="14">
        <DashboardCard
          title="产品种类"
          :subtitle="`近 ${products?.months || 6} 个月账单 · 共 ${products?.total || 0} 种`"
        >
          <div v-if="productCloudList.length" class="product-clouds">
            <div v-for="c in productCloudList" :key="c.cloud_type" class="product-cloud">
              <div class="product-cloud-head">
                <el-tag :type="CLOUD_TAG_TYPE[c.cloud_type] || 'info'" effect="light" size="small">
                  {{ c.name }}
                </el-tag>
                <span class="text-muted product-count">{{ c.products.length }} 种</span>
              </div>
              <div v-if="c.supported && c.products.length" class="product-tags">
                <el-tag v-for="p in c.products" :key="p" class="product-tag" effect="plain" size="small">
                  {{ p }}
                </el-tag>
              </div>
              <span v-else class="product-na" :title="c.message || ''">
                {{ c.supported ? '近 6 个月无账单产品' : (c.message || '暂不支持') }}
              </span>
            </div>
          </div>
          <el-empty v-else description="暂无产品数据（或需财务/账单权限）" :image-size="70" />
        </DashboardCard>
      </el-col>
    </el-row>

    <!-- ── 行5: 最近同步资源 ── -->
    <el-row :gutter="14" class="dash-row">
      <el-col :span="24">
        <DashboardCard title="最近同步资源" :subtitle="`近 ${recentResources.length} 条`" :loading="recentLoading">
          <el-table
            v-if="recentResources.length"
            :data="recentResources"
            size="small"
            :show-header="true"
            style="width: 100%"
          >
            <el-table-column label="云厂商" width="90">
              <template #default="{ row }">
                <el-tag :type="CLOUD_TAG_TYPE[row.cloud_type] || 'info'" effect="light" size="small">
                  {{ cloudLabel(row.cloud_type) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="类型" width="110">
              <template #default="{ row }">{{ resourceTypeLabel(row.resource_type) }}</template>
            </el-table-column>
            <el-table-column label="实例名称" min-width="180">
              <template #default="{ row }">
                <div class="rc-name">{{ row.instance_name || '—' }}</div>
                <div class="mono text-muted" style="font-size:11px">{{ row.instance_id }}</div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <StatusTag :status="row.status" />
              </template>
            </el-table-column>
            <el-table-column label="地域" width="130">
              <template #default="{ row }">{{ row.region || '—' }}</template>
            </el-table-column>
            <el-table-column label="同步时间" width="160">
              <template #default="{ row }">{{ formatTime(row.sync_time) }}</template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="暂无数据" :image-size="60" />
        </DashboardCard>
      </el-col>
    </el-row>

    <!-- ── 行6: 同步状态面板 + 云费用 ── -->
    <el-row :gutter="14" class="dash-row">
      <el-col :xs="24" :lg="14">
        <DashboardCard title="同步状态面板" :loading="syncPanelLoading">
          <div class="sync-panel">
            <!-- 顶部统计 -->
            <div class="sync-stats-row">
              <div class="sync-stat-item">
                <div class="sync-stat-value text-neon">{{ syncStats.successRate }}</div>
                <div class="sync-stat-label text-muted">近期成功率</div>
              </div>
              <div class="sync-stat-item">
                <div class="sync-stat-value" style="color: #faad14">{{ syncStats.totalTasks }}</div>
                <div class="sync-stat-label text-muted">近20次任务</div>
              </div>
              <div class="sync-stat-item">
                <div class="sync-stat-value" :class="syncStats.failedCount > 0 ? 'text-danger' : 'text-neon'">
                  {{ syncStats.failedCount }}
                </div>
                <div class="sync-stat-label text-muted">失败任务数</div>
              </div>
              <div class="sync-stat-item">
                <div class="sync-stat-value" style="color:#c2d0e8; font-size:14px">{{ syncStats.lastSyncTime }}</div>
                <div class="sync-stat-label text-muted">最近同步</div>
              </div>
            </div>

            <!-- 最近失败任务 -->
            <div v-if="syncStats.recentFailed.length" class="sync-failed-section">
              <div class="section-label text-muted" style="margin-bottom: 8px">最近失败任务</div>
              <div v-for="t in syncStats.recentFailed" :key="t.id" class="sync-failed-item">
                <StatusTag status="failed" />
                <span class="sync-failed-account">{{ t.account_name || `账号#${t.account_id}` }}</span>
                <el-tooltip v-if="t.error_message" :content="t.error_message" placement="top">
                  <span class="sync-failed-msg text-muted">{{ t.error_message }}</span>
                </el-tooltip>
                <span class="sync-failed-time text-muted">{{ formatTime(t.start_time) }}</span>
              </div>
            </div>
            <div v-else class="sync-no-fail">
              <el-icon style="color:#52c41a"><CircleCheck /></el-icon>
              近期无失败任务
            </div>
          </div>
        </DashboardCard>
      </el-col>
      <el-col :xs="24" :lg="10">
        <DashboardCard title="云费用" :subtitle="`${cost?.month || ''} · 当月`">
          <div class="cost-summary">
            <div class="cost-total">
              <span class="cost-amount">{{ costCurrency }}{{ formatMoney(cost?.total) }}</span>
              <span class="cost-total-label">当月总费用</span>
            </div>
            <div class="cost-by-cloud">
              <div v-for="c in cost?.by_cloud || []" :key="c.cloud_type" class="cost-cloud-row">
                <span class="cost-cloud-name">{{ c.name }}</span>
                <span v-if="c.supported" class="cost-cloud-amount">
                  {{ costCurrency }}{{ formatMoney(c.total) }}
                </span>
                <span v-else class="cost-cloud-na" :title="c.message || ''">暂不支持</span>
              </div>
              <el-empty v-if="!cost?.by_cloud?.length" description="暂无费用数据" :image-size="50" />
            </div>
          </div>
          <div class="region-divider"></div>
          <div class="section-label text-muted">产品费用 Top 10</div>
          <BaseChart v-if="costProductOption" :option="costProductOption" height="200px" />
          <el-empty v-else description="暂无产品费用（或需财务权限）" :image-size="50" />
        </DashboardCard>
      </el-col>
    </el-row>

  </div>
</template>

<script setup>
import { computed, onMounted, ref, shallowRef } from 'vue'
import * as echarts from 'echarts'
import { CircleCheck } from '@element-plus/icons-vue'
import BaseChart from '@/components/BaseChart.vue'
import ChinaMap from '@/components/ChinaMap.vue'
import DashboardCard from '@/components/common/DashboardCard.vue'
import StatisticCard from '@/components/common/StatisticCard.vue'
import RiskCard from '@/components/common/RiskCard.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { CHART_COLORS, CLOUD_TAG_TYPE, chartTheme, cloudLabel, resourceTypeLabel } from '@/constants'
import * as dashboardApi from '@/api/dashboard'
import * as resourcesApi from '@/api/resources'
import * as syncTasksApi from '@/api/syncTasks'
import { formatTime } from '@/utils/format'

const echartsLinear = (x, y, x2, y2, colorStops) =>
  new echarts.graphic.LinearGradient(x, y, x2, y2, colorStops)

// ── State ──────────────────────────────────────────────────────────────────
const loading = ref(false)
const summary = ref(null)
const cloudDist = shallowRef([])
const typeStats = shallowRef([])
const regionStats = shallowRef([])
const trends = shallowRef([])
const trendDays = ref(30)
const cost = ref(null)
const products = ref(null)
const recentResources = shallowRef([])
const recentLoading = ref(false)
const syncTasks = shallowRef([])
const syncPanelLoading = ref(false)

// ── Helpers ─────────────────────────────────────────────────────────────────
const CURRENCY_SYMBOL = { CNY: '¥', USD: '$' }
const costCurrency = computed(() => CURRENCY_SYMBOL[cost.value?.currency] || '¥')
const formatMoney = (v) =>
  (Number(v) || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

// ── 行1 KPI卡数据 ─────────────────────────────────────────────────────────
const kpiCards = computed(() => {
  const s = summary.value || {}
  const ts = typeStats.value
  const ecsCount = ts.find((t) => t.resource_type === 'ECS')?.value ?? 0
  const dbCount  = ts.find((t) => t.resource_type === 'RDS')?.value ?? 0
  const k8sCount = ts.find((t) => t.resource_type === 'K8S')?.value ?? 0
  const failedSync = syncTasks.value.filter((t) => t.status === 'failed').length
  return [
    { key: 'total',    label: '资源总数',  value: s.total_resources ?? 0,      icon: 'Coin',      accent: '#00d4ff', route: '/resources' },
    { key: 'ecs',      label: 'ECS 数量',  value: ecsCount,                    icon: 'Monitor',   accent: '#2f7bff' },
    { key: 'db',       label: '数据库',    value: dbCount,                     icon: 'DataLine',  accent: '#7c5cff' },
    { key: 'k8s',      label: 'K8S 集群',  value: k8sCount,                    icon: 'SetUp',     accent: '#21d4a8' },
    { key: 'accounts', label: '云账号',    value: s.account_count ?? 0,        icon: 'Key',       accent: '#ffb02e', route: '/accounts' },
    { key: 'regions',  label: '覆盖地域',  value: s.region_count ?? 0,         icon: 'Location',  accent: '#36e2e2' },
    { key: 'stopped',  label: '已停止资源', value: s.stopped_resources ?? 0,   icon: 'VideoPause', accent: '#7d8db0',
      badge: s.stopped_resources > 0 ? s.stopped_resources : '',
      badgeType: s.stopped_resources > 5 ? 'warning' : 'info' },
    { key: 'syncfail', label: '同步异常',  value: failedSync,                  icon: 'WarnTriangleFilled', accent: '#ff4d4f',
      badge: failedSync > 0 ? '!' : '',
      badgeType: 'danger', route: failedSync > 0 ? '/sync-tasks' : '' },
  ]
})

// ── 行2 左: 资源类型 ────────────────────────────────────────────────────────
const typeList = computed(() => [...typeStats.value].sort((a, b) => b.value - a.value))
const typeTotal = computed(() => typeStats.value.reduce((sum, t) => sum + (t.value || 0), 0))

// ── 行2 右: 云厂商占比 ───────────────────────────────────────────────────────
const cloudOption = computed(() => {
  if (!cloudDist.value.length) return null
  return {
    backgroundColor: chartTheme.backgroundColor,
    color: CHART_COLORS,
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)', ...chartTheme.tooltipStyle },
    legend: { bottom: 0, textStyle: { color: '#7d8db0' } },
    series: [{
      type: 'pie',
      radius: ['46%', '70%'],
      center: ['50%', '46%'],
      avoidLabelOverlap: true,
      itemStyle: { borderRadius: 8, borderColor: 'rgba(10,14,26,0.9)', borderWidth: 3 },
      label: { color: '#c2d0e8', formatter: '{b}\n{c}' },
      labelLine: { lineStyle: { color: 'rgba(120,160,255,0.3)' } },
      data: cloudDist.value.map((i) => ({ name: cloudLabel(i.cloud_type) || i.name, value: i.value })),
    }],
  }
})

// ── 行3 右上: 增长趋势 ────────────────────────────────────────────────────────
const trendOption = computed(() => {
  if (!trends.value.length) return null
  return {
    backgroundColor: chartTheme.backgroundColor,
    grid: { left: 8, right: 24, top: 16, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis', ...chartTheme.tooltipStyle },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: trends.value.map((i) => i.date),
      axisLine: chartTheme.axisLine,
      axisLabel: chartTheme.axisLabel,
    },
    yAxis: { type: 'value', minInterval: 1, axisLabel: chartTheme.axisLabel, splitLine: chartTheme.splitLine },
    series: [{
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: trends.value.map((i) => i.count),
      lineStyle: { width: 3, color: '#00d4ff', shadowColor: 'rgba(0,212,255,0.5)', shadowBlur: 12 },
      itemStyle: { color: '#00d4ff' },
      areaStyle: {
        color: echartsLinear(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(0,212,255,0.35)' },
          { offset: 1, color: 'rgba(0,212,255,0.02)' },
        ]),
      },
    }],
  }
})

// ── 行3 右下: 地域Top10 ─────────────────────────────────────────────────────
const regionOption = computed(() => {
  if (!regionStats.value.length) return null
  const top = [...regionStats.value].sort((a, b) => b.value - a.value).slice(0, 10).reverse()
  return {
    backgroundColor: chartTheme.backgroundColor,
    grid: { left: 8, right: 32, top: 8, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, ...chartTheme.tooltipStyle },
    xAxis: { type: 'value', minInterval: 1, axisLabel: chartTheme.axisLabel, splitLine: chartTheme.splitLine },
    yAxis: { type: 'category', data: top.map((i) => i.name), axisLine: chartTheme.axisLine, axisLabel: chartTheme.axisLabel },
    series: [{
      type: 'bar',
      data: top.map((i) => i.value),
      barMaxWidth: 18,
      itemStyle: {
        borderRadius: [0, 6, 6, 0],
        color: echartsLinear(0, 0, 1, 0, [
          { offset: 0, color: '#21d4a8' },
          { offset: 1, color: '#00d4ff' },
        ]),
      },
      label: { show: true, position: 'right', color: '#c2d0e8' },
    }],
  }
})

// ── 行4 左: 风险资产 ─────────────────────────────────────────────────────────
const riskItems = computed(() => {
  const s = summary.value || {}
  const stopped = s.stopped_resources ?? 0
  const failedSync = syncTasks.value.filter((t) => t.status === 'failed').length
  return [
    {
      key: 'stopped',
      label: '长期关机资产',
      desc: '状态为已停止的资源',
      icon: 'VideoPause',
      value: stopped,
      level: stopped > 0 ? 'warning' : 'info',
      route: stopped > 0 ? '/resources' : '',
    },
    {
      key: 'syncfail',
      label: '同步异常账号',
      desc: '近期同步失败的任务',
      icon: 'WarnTriangleFilled',
      value: failedSync,
      level: failedSync > 0 ? 'danger' : 'info',
      route: failedSync > 0 ? '/sync-tasks' : '',
    },
    {
      key: 'notag',
      label: '无标签资产',
      desc: '未打标签（待接入）',
      icon: 'PriceTag',
      value: '—',
      level: 'info',
    },
    {
      key: 'noowner',
      label: '无负责人资产',
      desc: '缺少责任人信息（待接入）',
      icon: 'User',
      value: '—',
      level: 'info',
    },
    {
      key: 'publicip',
      label: '公网暴露资产',
      desc: '绑定公网IP（待接入）',
      icon: 'Connection',
      value: '—',
      level: 'info',
    },
  ]
})

// ── 行4 右: 产品种类 ─────────────────────────────────────────────────────────
const productCloudList = computed(() => products.value?.by_cloud || [])

// ── 行6 左: 同步状态面板 ──────────────────────────────────────────────────────
const syncStats = computed(() => {
  const tasks = syncTasks.value
  if (!tasks.length) {
    return { successRate: '—', totalTasks: 0, failedCount: 0, lastSyncTime: '—', recentFailed: [] }
  }
  const total = tasks.length
  const succeeded = tasks.filter((t) => t.status === 'success' || t.status === 'partial').length
  const failedCount = tasks.filter((t) => t.status === 'failed').length
  const rate = total > 0 ? Math.round((succeeded / total) * 100) + '%' : '—'
  const sorted = [...tasks].sort((a, b) => new Date(b.start_time) - new Date(a.start_time))
  const lastSyncTime = sorted[0]?.start_time ? formatTime(sorted[0].start_time) : '—'
  const recentFailed = sorted.filter((t) => t.status === 'failed').slice(0, 3)
  return { successRate: rate, totalTasks: total, failedCount, lastSyncTime, recentFailed }
})

// ── 行6 右: 云费用 ────────────────────────────────────────────────────────────
const costProductOption = computed(() => {
  const items = cost.value?.by_product || []
  if (!items.length) return null
  const top = [...items].sort((a, b) => b.value - a.value).slice(0, 10).reverse()
  const unit = costCurrency.value
  return {
    backgroundColor: chartTheme.backgroundColor,
    grid: { left: 8, right: 52, top: 8, bottom: 8, containLabel: true },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      ...chartTheme.tooltipStyle,
      valueFormatter: (v) => `${unit}${formatMoney(v)}`,
    },
    xAxis: { type: 'value', axisLabel: chartTheme.axisLabel, splitLine: chartTheme.splitLine },
    yAxis: {
      type: 'category',
      data: top.map((i) => i.name),
      axisLine: chartTheme.axisLine,
      axisLabel: chartTheme.axisLabel,
    },
    series: [{
      type: 'bar',
      data: top.map((i) => i.value),
      barMaxWidth: 18,
      itemStyle: {
        borderRadius: [0, 6, 6, 0],
        color: echartsLinear(0, 0, 1, 0, [
          { offset: 0, color: '#ffb02e' },
          { offset: 1, color: '#ff5c8a' },
        ]),
      },
      label: { show: true, position: 'right', color: '#c2d0e8', formatter: (p) => `${unit}${formatMoney(p.value)}` },
    }],
  }
})

// ── 数据加载 ──────────────────────────────────────────────────────────────────
async function loadTrends() {
  try {
    trends.value = (await dashboardApi.getTrends(trendDays.value)) || []
  } catch (e) {
    console.error('[dashboard] trends load failed:', e)
    trends.value = []
  }
}

async function loadRecentResources() {
  recentLoading.value = true
  try {
    const data = await resourcesApi.listResources({ page: 1, page_size: 10, sort_by: 'sync_time', order: 'desc' })
    recentResources.value = data.items || []
  } catch {
    recentResources.value = []
  } finally {
    recentLoading.value = false
  }
}

async function loadSyncPanel() {
  syncPanelLoading.value = true
  try {
    const data = await syncTasksApi.listSyncTasks({ page: 1, page_size: 20 })
    syncTasks.value = data.items || []
  } catch {
    syncTasks.value = []
  } finally {
    syncPanelLoading.value = false
  }
}

async function loadAll() {
  loading.value = true
  const tasks = [
    dashboardApi.getSummary().then((d)      => { summary.value = d }),
    dashboardApi.getCloudDistribution().then((d) => { cloudDist.value = d || [] }),
    dashboardApi.getTypeStats().then((d)    => { typeStats.value = d || [] }),
    dashboardApi.getRegionStats().then((d)  => { regionStats.value = d || [] }),
    loadTrends(),
  ].map((p) => p.catch((e) => { console.error('[dashboard] widget load failed:', e) }))
  try {
    await Promise.all(tasks)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadAll()
  loadRecentResources()
  loadSyncPanel()
  // Billing calls are slow/optional — always load last
  dashboardApi.getCost().then((d) => { cost.value = d }).catch(() => {})
  dashboardApi.getProducts().then((d) => { products.value = d }).catch(() => {})
})
</script>

<style scoped>
.dash-row {
  margin-top: 14px;
}

/* type grid */
.type-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
  gap: 10px;
}
.type-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  background: rgba(120, 160, 255, 0.05);
  border: 1px solid rgba(120, 160, 255, 0.1);
  transition: background 0.2s, border-color 0.2s;
}
.type-item:hover {
  background: rgba(120, 160, 255, 0.1);
  border-color: rgba(0, 212, 255, 0.25);
}
.type-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex-shrink: 0;
  box-shadow: 0 0 8px currentColor;
}
.type-meta { display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1; }
.type-name { font-size: 13px; color: var(--txt); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.type-code { font-size: 11px; color: var(--txt-muted); }
.type-count { font-size: 18px; font-weight: 700; color: #00d4ff; }
.type-item.empty { opacity: 0.45; }
.type-item.empty .type-count { color: var(--txt-muted); }

/* region divider */
.region-divider {
  border-top: 1px solid var(--panel-border);
  margin: 14px -20px;
}
.section-label {
  font-size: 12px;
  margin-bottom: 4px;
  letter-spacing: 0.3px;
}

/* product clouds */
.product-clouds { display: flex; flex-direction: column; gap: 16px; }
.product-cloud-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.product-count { font-size: 12px; }
.product-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.product-tag { margin: 0; }
.product-na { font-size: 13px; color: var(--txt-muted); }

/* recent resources table */
.rc-name { font-weight: 500; color: var(--txt); }

/* sync panel */
.sync-panel { display: flex; flex-direction: column; gap: 16px; }
.sync-stats-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 1px;
  background: var(--panel-border);
  border: 1px solid var(--panel-border);
  border-radius: 10px;
  overflow: hidden;
}
.sync-stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 14px 8px;
  background: rgba(20, 28, 48, 0.6);
}
.sync-stat-value {
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.sync-stat-label { font-size: 11px; }
.text-danger { color: #ff4d4f; }

.sync-failed-section { display: flex; flex-direction: column; gap: 8px; }
.sync-failed-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(255, 77, 79, 0.06);
  border: 1px solid rgba(255, 77, 79, 0.15);
  font-size: 13px;
}
.sync-failed-account { color: var(--txt); font-weight: 500; flex-shrink: 0; }
.sync-failed-msg {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  cursor: help;
}
.sync-failed-time { font-size: 11px; flex-shrink: 0; }
.sync-no-fail {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--txt-muted);
  font-size: 13px;
  padding: 12px;
}

/* cost */
.cost-summary { display: flex; flex-direction: column; gap: 14px; }
.cost-total { display: flex; flex-direction: column; gap: 4px; }
.cost-amount { font-size: 28px; font-weight: 700; color: #ffb02e; line-height: 1.1; }
.cost-total-label { font-size: 12px; color: var(--txt-muted); }
.cost-by-cloud { display: flex; flex-direction: column; gap: 8px; }
.cost-cloud-row { display: flex; align-items: center; justify-content: space-between; font-size: 13px; }
.cost-cloud-name { color: var(--txt); }
.cost-cloud-amount { color: #21d4a8; font-weight: 600; }
.cost-cloud-na { color: var(--txt-muted); font-size: 12px; }

@media (max-width: 768px) {
  .dash-row { margin-top: 10px; }
  .sync-stats-row { grid-template-columns: repeat(2, 1fr); }
}
</style>
