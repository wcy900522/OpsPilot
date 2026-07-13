<template>
  <div class="page-container dashboard" v-loading="loading">
    <section class="dashboard-overview">
      <div class="overview-copy">
        <span class="overview-kicker">Operations Overview</span>
        <h1>多云资源总览</h1>
        <p>统一查看云账号、资产分布、同步健康和成本信号。</p>
      </div>
      <div class="overview-metrics">
        <div class="overview-metric">
          <span>同步健康</span>
          <strong>{{ syncStats.successRate }}</strong>
        </div>
        <div class="overview-metric">
          <span>覆盖地域</span>
          <strong>{{ summary?.region_count ?? 0 }}</strong>
        </div>
        <div class="overview-metric">
          <span>当月费用</span>
          <strong>{{ costCurrency }}{{ formatMoney(cost?.total) }}</strong>
        </div>
      </div>
    </section>

    <!-- ── 行1: 8个KPI卡 ── -->
    <el-row :gutter="14">
      <el-col v-for="(card, i) in kpiCards" :key="card.key" :xs="12" :sm="8" :md="6" :lg="3">
        <StatisticCard
          :value="card.value"
          :label="card.label"
          :icon="card.icon"
          :color="card.color"
          :badge="card.badge"
          :badge-type="card.badgeType"
          :trend="card.trend || 0"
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

    <!-- ── 行4: 风险资产 + 资产治理 ── -->
    <el-row :gutter="14" class="dash-row">
      <el-col :xs="24" :lg="10">
        <DashboardCard title="风险资产" subtitle="需关注的资源">
          <RiskCard :items="riskItems" />
        </DashboardCard>
      </el-col>
      <el-col :xs="24" :lg="14">
        <DashboardCard
          title="资产治理概览"
          :subtitle="`基于 ${governance?.total || 0} 个资产 · 滞后阈值 ${governance?.stale_hours || 24} 小时`"
          :loading="governanceLoading"
        >
          <div v-if="governanceItems.length" class="governance-grid">
            <div
              v-for="item in governanceItems"
              :key="item.key"
              class="governance-item"
              :class="`level-${item.level || 'info'}`"
            >
              <div class="governance-head">
                <div class="governance-icon">
                  <el-icon><component :is="item.icon" /></el-icon>
                </div>
                <span class="governance-value">{{ item.value }}</span>
              </div>
              <div class="governance-copy">
                <span class="governance-label">{{ item.label }}</span>
                <span class="governance-desc">{{ item.description }}</span>
              </div>
            </div>
          </div>
          <el-empty v-else description="暂无治理数据" :image-size="70" />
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
            <el-table-column label="状态" width="120">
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
                <div class="sync-stat-value" style="color: var(--color-warning)">{{ syncStats.totalTasks }}</div>
                <div class="sync-stat-label text-muted">近20次任务</div>
              </div>
              <div class="sync-stat-item">
                <div class="sync-stat-value" :class="syncStats.failedCount > 0 ? 'text-danger' : 'text-neon'">
                  {{ syncStats.failedCount }}
                </div>
                <div class="sync-stat-label text-muted">失败任务数</div>
              </div>
              <div class="sync-stat-item">
                <div class="sync-stat-value" style="color: var(--text-secondary); font-size:14px">{{ syncStats.lastSyncTime }}</div>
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
              <el-icon style="color: var(--color-success)"><CircleCheck /></el-icon>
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
const governance = ref(null)
const governanceLoading = ref(false)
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
const RESOURCE_TYPE_ICONS = {
  ECS: 'Monitor',
  RDS: 'DataLine',
  REDIS: 'Coin',
  LB: 'Connection',
  EIP: 'Link',
  OSS: 'FolderOpened',
  VPC: 'Share',
  SECURITY_GROUP: 'Lock',
  K8S: 'SetUp',
}

const kpiCards = computed(() => {
  const s = summary.value || {}
  const failedSync = syncTasks.value.filter((t) => t.status === 'failed').length
  const typeCards = [...typeStats.value]
    .sort((a, b) => (b.value || 0) - (a.value || 0))
    .slice(0, 3)
    .map((t, index) => {
      const code = String(t.resource_type || '').toUpperCase()
      const name = t.name || resourceTypeLabel(code)
      return {
        key: `type-${code}`,
        label: name === code ? code : `${name}(${code})`,
        value: t.value ?? 0,
        icon: RESOURCE_TYPE_ICONS[code] || 'Box',
        color: CHART_COLORS[index % CHART_COLORS.length],
        route: { path: '/cmdb/assets', query: { resource_type: code } },
      }
    })
  return [
    { key: 'total',    label: '资源总数',  value: s.total_resources ?? 0,      icon: 'Coin',       color: '#4f8cff', route: '/cmdb/assets' },
    ...typeCards,
    { key: 'accounts', label: '云账号',    value: s.account_count ?? 0,        icon: 'Key',        color: '#a78bfa', route: '/cmdb/accounts' },
    { key: 'regions',  label: '覆盖地域',  value: s.region_count ?? 0,         icon: 'Location',   color: '#38bdf8' },
    { key: 'stopped',  label: '已停止资源', value: s.stopped_resources ?? 0,   icon: 'VideoPause', color: '#f3b64b',
      badge: s.stopped_resources > 0 ? s.stopped_resources : '',
      badgeType: s.stopped_resources > 5 ? 'warning' : 'info' },
    { key: 'syncfail', label: '同步异常',  value: failedSync,                  icon: 'WarnTriangleFilled', color: '#ff6b6b',
      badge: failedSync > 0 ? '!' : '',
      badgeType: 'danger', route: failedSync > 0 ? '/cmdb/sync-tasks' : '' },
  ]
})

// ── 行2 左: 资源类型 ────────────────────────────────────────────────────────
const typeList = computed(() => [...typeStats.value].sort((a, b) => b.value - a.value))
const typeTotal = computed(() => typeStats.value.reduce((sum, t) => sum + (t.value || 0), 0))

// ── 行2 右: 云厂商占比 ───────────────────────────────────────────────────────
const cloudOption = computed(() => {
  if (!cloudDist.value.length) return null
  return {
    color: CHART_COLORS,
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    legend: { bottom: 0, textStyle: { color: '#c6d1de' } },
    series: [{
      type: 'pie',
      radius: ['46%', '70%'],
      center: ['50%', '46%'],
      avoidLabelOverlap: true,
      itemStyle: { borderRadius: 8, borderColor: '#151c26', borderWidth: 2 },
      label: { color: '#f4f7fb', formatter: '{b}\n{c}' },
      labelLine: { lineStyle: { color: 'rgba(141,154,170,0.32)' } },
      data: cloudDist.value.map((i) => ({ name: cloudLabel(i.cloud_type) || i.name, value: i.value })),
    }],
  }
})

// ── 行3 右上: 增长趋势 ────────────────────────────────────────────────────────
const trendOption = computed(() => {
  if (!trends.value.length) return null
  return {
    grid: { left: 8, right: 24, top: 16, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: trends.value.map((i) => i.date),
      axisLine: { lineStyle: { color: 'rgba(121, 142, 166, 0.28)' } },
      axisLabel: { color: '#c6d1de', fontSize: 12 },
    },
    yAxis: { type: 'value', minInterval: 1, axisLabel: { color: '#c6d1de', fontSize: 12 }, splitLine: { lineStyle: { color: 'rgba(121, 142, 166, 0.16)' } } },
    series: [{
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: trends.value.map((i) => i.count),
      lineStyle: { width: 2, color: '#59a4ff' },
      itemStyle: { color: '#59a4ff' },
      areaStyle: {
        color: echartsLinear(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(47, 125, 246, 0.24)' },
          { offset: 1, color: 'rgba(47, 125, 246, 0.02)' },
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
    grid: { left: 8, right: 32, top: 8, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: { type: 'value', minInterval: 1, axisLabel: { color: '#c6d1de', fontSize: 12 }, splitLine: { lineStyle: { color: 'rgba(121, 142, 166, 0.16)' } } },
    yAxis: { type: 'category', data: top.map((i) => i.name), axisLine: { lineStyle: { color: 'rgba(121, 142, 166, 0.28)' } }, axisLabel: { color: '#c6d1de', fontSize: 12 } },
    series: [{
      type: 'bar',
      data: top.map((i) => i.value),
      barMaxWidth: 16,
      itemStyle: {
        borderRadius: [0, 4, 4, 0],
        color: echartsLinear(0, 0, 1, 0, [
          { offset: 0, color: '#18c7be' },
          { offset: 1, color: '#2f7df6' },
        ]),
      },
      label: { show: true, position: 'right', color: '#f4f7fb', fontSize: 12 },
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
      route: stopped > 0 ? '/cmdb/assets' : '',
    },
    {
      key: 'syncfail',
      label: '同步异常账号',
      desc: '近期同步失败的任务',
      icon: 'WarnTriangleFilled',
      value: failedSync,
      level: failedSync > 0 ? 'danger' : 'info',
      route: failedSync > 0 ? '/cmdb/sync-tasks' : '',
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

// ── 行4 右: 资产治理概览 ─────────────────────────────────────────────────────
const GOVERNANCE_ICONS = {
  public_ip: 'Connection',
  untagged: 'PriceTag',
  stale: 'Clock',
  no_region: 'Location',
  unknown_status: 'Warning',
  unbound_application: 'Box',
}

const governanceItems = computed(() =>
  (governance.value?.items || []).map((item) => ({
    ...item,
    icon: GOVERNANCE_ICONS[item.key] || 'Warning',
  })),
)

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
    grid: { left: 8, right: 52, top: 8, bottom: 8, containLabel: true },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      valueFormatter: (v) => `${unit}${formatMoney(v)}`,
    },
    xAxis: { type: 'value', axisLabel: { color: '#c6d1de', fontSize: 12 }, splitLine: { lineStyle: { color: 'rgba(121, 142, 166, 0.16)' } } },
    yAxis: {
      type: 'category',
      data: top.map((i) => i.name),
      axisLine: { lineStyle: { color: 'rgba(121, 142, 166, 0.28)' } },
      axisLabel: { color: '#c6d1de', fontSize: 12 },
    },
    series: [{
      type: 'bar',
      data: top.map((i) => i.value),
      barMaxWidth: 16,
      itemStyle: {
        borderRadius: [0, 4, 4, 0],
        color: echartsLinear(0, 0, 1, 0, [
          { offset: 0, color: '#f5b041' },
          { offset: 1, color: '#f05d5e' },
        ]),
      },
      label: { show: true, position: 'right', color: '#f4f7fb', fontSize: 12, formatter: (p) => `${unit}${formatMoney(p.value)}` },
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

async function loadGovernance() {
  governanceLoading.value = true
  try {
    governance.value = await dashboardApi.getGovernance(24)
  } catch {
    governance.value = null
  } finally {
    governanceLoading.value = false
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
  loadGovernance()
  // Billing calls are slow/optional — always load last
  dashboardApi.getCost().then((d) => { cost.value = d }).catch(() => {})
})
</script>

<style scoped>
.dashboard-overview {
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 18px;
  padding: 20px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background:
    linear-gradient(135deg, rgba(79, 140, 255, 0.14), rgba(45, 212, 191, 0.045)),
    var(--bg-container);
  box-shadow: var(--shadow-sm);
}

.overview-copy {
  min-width: 0;
}

.overview-kicker {
  display: block;
  margin-bottom: 8px;
  color: var(--color-accent);
  font-size: 12px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0;
}

.overview-copy h1 {
  margin: 0;
  color: var(--text-primary);
  font-size: 28px;
  font-weight: 800;
  line-height: 1.15;
  letter-spacing: 0;
}

.overview-copy p {
  margin: 8px 0 0;
  color: var(--text-secondary);
  font-size: 14px;
}

.overview-metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(116px, 1fr));
  gap: 10px;
  min-width: min(460px, 46%);
}

.overview-metric {
  padding: 14px 16px;
  border: 1px solid rgba(161, 176, 197, 0.22);
  border-radius: 8px;
  background: rgba(8, 12, 18, 0.22);
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 7px;
}

.overview-metric span {
  color: var(--text-tertiary);
  font-size: 12px;
  font-weight: 700;
}

.overview-metric strong {
  color: var(--text-primary);
  font-size: 22px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.dash-row {
  margin-top: 16px;
}

/* type grid */
.type-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
  gap: 12px;
}

.type-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  border-radius: 8px;
  background: var(--surface-muted);
  border: 1px solid var(--border-color);
  transition: background 0.2s, border-color 0.2s;
}

.type-item:hover {
  background: rgba(79, 140, 255, 0.08);
  border-color: rgba(138, 180, 255, 0.42);
}

.type-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.type-meta { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.type-name { font-size: 13px; color: var(--text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.type-code { font-size: 11px; color: var(--text-tertiary); }
.type-count { font-size: 18px; font-weight: 700; color: var(--color-primary-light); }
.type-item.empty { opacity: 0.6; }
.type-item.empty .type-count { color: var(--text-tertiary); }

/* region divider */
.region-divider {
  border-top: 1px solid var(--divider);
  margin: 16px -20px;
}

.section-label {
  font-size: 12px;
  margin-bottom: 8px;
  letter-spacing: 0.3px;
  color: var(--text-tertiary);
  font-weight: 600;
  text-transform: uppercase;
}

/* governance */
.governance-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.governance-item {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 124px;
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--surface-muted);
}

.governance-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.governance-icon {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-primary-light);
  background: rgba(79, 140, 255, 0.14);
}

.governance-value {
  color: var(--text-primary);
  font-size: 26px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}

.governance-copy {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.governance-label {
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 700;
}

.governance-desc {
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 1.35;
}

.governance-item.level-warning {
  border-color: rgba(243, 182, 75, 0.34);
  background: rgba(243, 182, 75, 0.06);
}

.governance-item.level-warning .governance-icon,
.governance-item.level-warning .governance-value {
  color: var(--color-warning);
}

.governance-item.level-danger {
  border-color: rgba(255, 107, 107, 0.34);
  background: rgba(255, 107, 107, 0.07);
}

.governance-item.level-danger .governance-icon,
.governance-item.level-danger .governance-value {
  color: var(--color-danger);
}

/* recent resources table */
.rc-name { font-weight: 500; color: var(--text-primary); }

/* sync panel */
.sync-panel { display: flex; flex-direction: column; gap: 16px; }

.sync-stats-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 1px;
  background: var(--divider);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  overflow: hidden;
}

.sync-stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 16px 12px;
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.032), transparent),
    var(--bg-container-strong);
}

.sync-stat-value {
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--text-primary);
}

.sync-stat-label { font-size: 12px; color: var(--text-tertiary); }
.text-danger { color: var(--color-danger); }

.sync-failed-section { display: flex; flex-direction: column; gap: 8px; }

.sync-failed-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: rgba(255, 107, 107, 0.09);
  border: 1px solid rgba(255, 107, 107, 0.24);
  font-size: 13px;
}

.sync-failed-account { color: var(--text-primary); font-weight: 500; flex-shrink: 0; }

.sync-failed-msg {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  cursor: help;
  color: var(--text-secondary);
}

.sync-failed-time { font-size: 12px; flex-shrink: 0; color: var(--text-tertiary); }

.sync-no-fail {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-secondary);
  font-size: 13px;
  padding: 12px;
}

/* cost */
.cost-summary { display: flex; flex-direction: column; gap: 16px; }
.cost-total { display: flex; flex-direction: column; gap: 4px; }
.cost-amount { font-size: 28px; font-weight: 700; color: var(--color-warning); line-height: 1.1; }
.cost-total-label { font-size: 12px; color: var(--text-tertiary); }
.cost-by-cloud { display: flex; flex-direction: column; gap: 8px; }
.cost-cloud-row { display: flex; align-items: center; justify-content: space-between; font-size: 13px; }
.cost-cloud-name { color: var(--text-primary); }
.cost-cloud-amount { color: var(--color-success); font-weight: 600; }
.cost-cloud-na { color: var(--text-tertiary); font-size: 12px; }

@media (max-width: 768px) {
  .dashboard-overview {
    flex-direction: column;
    padding: 16px;
  }

  .overview-metrics {
    min-width: 0;
    grid-template-columns: 1fr;
  }

  .overview-copy h1 {
    font-size: 24px;
  }

  .dash-row { margin-top: 12px; }
  .sync-stats-row { grid-template-columns: repeat(2, 1fr); }
}
</style>
