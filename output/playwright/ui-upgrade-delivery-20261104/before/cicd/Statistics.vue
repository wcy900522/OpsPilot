<template>
  <div class="page-container cicd-statistics ui-workbench">
    <PageHeader title="发布统计" icon="DataAnalysis" accent="var(--color-primary)">
      <template #actions>
        <el-select v-model="days" class="range-select" @change="loadStatistics">
          <el-option label="最近 7 天" :value="7" />
          <el-option label="最近 14 天" :value="14" />
          <el-option label="最近 30 天" :value="30" />
          <el-option label="最近 90 天" :value="90" />
        </el-select>
        <el-button :icon="Refresh" :loading="loading" @click="loadStatistics">刷新</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="metric-grid" v-loading="loading">
      <div class="metric-panel accent-blue">
        <div class="metric-label">今日发布</div>
        <div class="metric-value">{{ pageQueryState.display(summary.today_count || 0) }}</div>
        <div class="metric-sub">周期总计 {{ pageQueryState.display(summary.total_releases || 0) }}</div>
      </div>
      <div class="metric-panel accent-green">
        <div class="metric-label">成功率</div>
        <div class="metric-value">{{ pageQueryState.display(formatPercent(summary.success_rate)) }}</div>
        <div class="metric-sub">成功 {{ pageQueryState.display(summary.success_count || 0) }}</div>
      </div>
      <div class="metric-panel accent-red">
        <div class="metric-label">失败发布</div>
        <div class="metric-value">{{ pageQueryState.display(summary.failed_count || 0) }}</div>
        <div class="metric-sub">执行中 {{ pageQueryState.display(summary.running_count || 0) }}</div>
      </div>
      <div class="metric-panel accent-amber">
        <div class="metric-label">回滚次数</div>
        <div class="metric-value">{{ pageQueryState.display(summary.rollback_count || 0) }}</div>
        <div class="metric-sub">平均耗时 {{ pageQueryState.display(formatDuration(summary.avg_duration_seconds)) }}</div>
      </div>
    </div>

    <div class="chart-grid">
      <section class="panel">
        <div class="panel-header">
          <h3>发布趋势</h3>
          <span>{{ days }} 天</span>
        </div>
        <BaseChart :option="trendOption" height="320px" />
      </section>

      <section class="panel">
        <div class="panel-header">
          <h3>状态分布</h3>
          <span>{{ statusTotal }} 条</span>
        </div>
        <BaseChart :option="statusOption" height="320px" />
      </section>
    </div>

    <div class="rank-grid">
      <section class="panel">
        <div class="panel-header">
          <h3>应用发布 Top 10</h3>
        </div>
        <el-table :data="topApplications" size="small" stripe>
          <el-table-column type="index" label="#" width="56" />
          <el-table-column prop="name" label="应用" min-width="160" />
          <el-table-column label="次数" width="160" align="right">
            <template #default="{ row }">
              <div class="rank-count">
                <el-progress :percentage="rankPercent(row.count)" :show-text="false" />
                <span>{{ row.count }}</span>
              </div>
            </template>
          </el-table-column>
        <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      </section>

      <section class="panel">
        <div class="panel-header">
          <h3>流水线发布 Top 10</h3>
        </div>
        <el-table :data="topPipelines" size="small" stripe>
          <el-table-column type="index" label="#" width="56" />
          <el-table-column prop="name" label="流水线" min-width="160" />
          <el-table-column label="次数" width="160" align="right">
            <template #default="{ row }">
              <div class="rank-count">
                <el-progress :percentage="rankPercent(row.count)" :show-text="false" />
                <span>{{ row.count }}</span>
              </div>
            </template>
          </el-table-column>
        <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      </section>
    </div>

    <section class="panel">
      <div class="panel-header">
        <h3>最近发布</h3>
      </div>
      <el-table :data="recentReleases" stripe v-loading="(loading) || pageQueryState.loading">
        <el-table-column label="发布" min-width="190">
          <template #default="{ row }">
            <div class="strong">{{ row.version || row.build_number || `#${row.id}` }}</div>
            <div class="muted">{{ row.branch || '-' }} / {{ row.build_number || '-' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="应用环境" width="200">
          <template #default="{ row }">
            <div>{{ row.application_name || row.application_id }}</div>
            <div class="muted">{{ row.environment_name || row.environment_id }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="pipeline_name" label="流水线" width="160" show-overflow-tooltip />
        <el-table-column label="状态" width="120">
          <template #default="{ row }"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="审批" width="110">
          <template #default="{ row }"><StatusTag :status="row.approval_status" /></template>
        </el-table-column>
        <el-table-column prop="creator_name" label="发布人" width="120" />
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </section>

    <el-drawer v-model="detailVisible" title="发布详情" size="720px">
      <template v-if="releaseDetail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="应用">{{ releaseDetail.application_name || releaseDetail.application_id }}</el-descriptions-item>
          <el-descriptions-item label="环境">{{ releaseDetail.environment_name || releaseDetail.environment_id }}</el-descriptions-item>
          <el-descriptions-item label="版本">{{ releaseDetail.version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="构建号">{{ releaseDetail.build_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="状态"><StatusTag :status="releaseDetail.status" /></el-descriptions-item>
          <el-descriptions-item label="审批"><StatusTag :status="releaseDetail.approval_status" /></el-descriptions-item>
          <el-descriptions-item label="流水线">{{ releaseDetail.pipeline_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="耗时">{{ formatDuration(releaseDetail.duration_seconds) }}</el-descriptions-item>
        </el-descriptions>
        <div class="history-title">操作历史</div>
        <el-timeline>
          <el-timeline-item v-for="item in releaseDetail.history" :key="item.id" :timestamp="item.created_at">
            <div class="strong">{{ item.action }} / {{ item.status || '-' }}</div>
            <div class="muted">{{ item.message || '-' }}</div>
          </el-timeline-item>
        </el-timeline>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Refresh, View } from '@element-plus/icons-vue'
import BaseChart from '@/components/BaseChart.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as cicdApi from '@/api/cicd'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const days = ref(14)
const statistics = ref({
  summary: {},
  trend: [],
  status_distribution: [],
  top_applications: [],
  top_pipelines: [],
  recent_releases: [],
})
const detailVisible = ref(false)
const releaseDetail = ref(null)

const summary = computed(() => statistics.value.summary || {})
const topApplications = computed(() => statistics.value.top_applications || [])
const topPipelines = computed(() => statistics.value.top_pipelines || [])
const recentReleases = computed(() => statistics.value.recent_releases || [])
const maxRankCount = computed(() => {
  const counts = [...topApplications.value, ...topPipelines.value].map((item) => Number(item.count || 0))
  return Math.max(1, ...counts)
})
const statusTotal = computed(() => (statistics.value.status_distribution || []).reduce((sum, item) => sum + Number(item.count || 0), 0))

const statusLabel = (status) => ({
  pending: '待发布',
  executing: '执行中',
  success: '成功',
  failed: '失败',
  cancelled: '已取消',
  rolled_back: '已回滚',
}[status] || status || '未知')

const formatPercent = (value) => `${Number(value || 0).toFixed(1)}%`

const formatDuration = (seconds) => {
  const value = Number(seconds || 0)
  if (!value) return '-'
  if (value < 60) return `${Math.round(value)}s`
  const minutes = Math.floor(value / 60)
  const rest = Math.round(value % 60)
  return rest ? `${minutes}m ${rest}s` : `${minutes}m`
}

const rankPercent = (count) => Math.round((Number(count || 0) / maxRankCount.value) * 100)

const trendOption = computed(() => {
  const trend = statistics.value.trend || []
  return {
    color: ['#2f7df6', '#20b486', '#e05252'],
    tooltip: { trigger: 'axis' },
    legend: { top: 0, textStyle: { color: '#7b8794' } },
    grid: { left: 36, right: 18, top: 48, bottom: 28 },
    xAxis: {
      type: 'category',
      data: trend.map((item) => item.date?.slice(5) || item.date),
      axisLine: { lineStyle: { color: '#d6dde8' } },
      axisLabel: { color: '#7b8794' },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: { lineStyle: { color: '#edf1f7' } },
      axisLabel: { color: '#7b8794' },
    },
    series: [
      { name: '总数', type: 'line', smooth: true, data: trend.map((item) => item.total || 0) },
      { name: '成功', type: 'line', smooth: true, data: trend.map((item) => item.success || 0) },
      { name: '失败', type: 'bar', barWidth: 14, data: trend.map((item) => item.failed || 0) },
    ],
  }
})

const statusOption = computed(() => {
  const data = (statistics.value.status_distribution || []).map((item) => ({
    name: statusLabel(item.status),
    value: item.count,
  }))
  return {
    color: ['#20b486', '#e05252', '#f3b64b', '#7b8794', '#2f7df6'],
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, textStyle: { color: '#7b8794' } },
    series: [
      {
        type: 'pie',
        radius: ['48%', '72%'],
        center: ['50%', '44%'],
        avoidLabelOverlap: true,
        label: { formatter: '{b}: {c}' },
        data,
      },
    ],
  }
})

const loadStatistics = async () => {
  return pageQueryState.run("loadStatistics", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const _queriedValue0 = await cicdApi.getReleaseStatistics({ days: days.value });
 if (!_isCurrentQuery()) return;
 statistics.value = _queriedValue0;
 if (!_isCurrentQuery()) return;

  } finally {
    loading.value = false
  }

  })
}

const openDetail = async (release) => {
  releaseDetail.value = await cicdApi.getRelease(release.id)
  detailVisible.value = true
}

const rowActions = (row) => [
  { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
]

onMounted(loadStatistics)
</script>

<style scoped>
.cicd-statistics {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.range-select {
  width: 130px;
}
.metric-grid,
.chart-grid,
.rank-grid {
  display: grid;
  gap: 16px;
}
.metric-grid {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.chart-grid,
.rank-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.metric-panel,
.panel {
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.metric-panel {
  position: relative;
  min-height: 124px;
  padding: 16px;
  overflow: hidden;
}
.metric-panel::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--metric-color);
}
.accent-blue { --metric-color: #2f7df6; }
.accent-green { --metric-color: #20b486; }
.accent-red { --metric-color: #e05252; }
.accent-amber { --metric-color: #f3b64b; }
.metric-label {
  color: var(--text-tertiary);
  font-size: 13px;
  font-weight: 600;
}
.metric-value {
  margin-top: 14px;
  color: var(--text-primary);
  font-size: 32px;
  font-weight: 750;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.metric-sub {
  margin-top: 12px;
  color: var(--text-secondary);
  font-size: 12px;
}
.panel {
  padding: 14px;
}
.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  gap: 12px;
}
.panel-header h3 {
  margin: 0;
  color: var(--text-primary);
  font-size: 15px;
  font-weight: 700;
}
.panel-header span {
  color: var(--text-tertiary);
  font-size: 12px;
}
.rank-count {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 34px;
  align-items: center;
  gap: 10px;
}
.strong {
  color: var(--text-primary);
  font-weight: 650;
}
.muted {
  margin-top: 3px;
  color: var(--text-tertiary);
  font-size: 12px;
}
.history-title {
  margin: 20px 0 12px;
  font-weight: 700;
  color: var(--text-primary);
}
@media (max-width: 1100px) {
  .metric-grid,
  .chart-grid,
  .rank-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 720px) {
  .metric-grid,
  .chart-grid,
  .rank-grid {
    grid-template-columns: 1fr;
  }
}
</style>
