<template>
  <div class="page-container cicd-statistics ui-workbench">
    <PageHeader description="查看周期内交付结果，并结合历史分布与最近记录定位发布问题。" title="发布统计" icon="DataAnalysis" accent="var(--color-primary)">
      <template #actions>
        <el-select aria-label="统计周期" v-model="days" class="range-select" @change="loadStatistics">
          <el-option label="最近 7 天" :value="7" />
          <el-option label="最近 14 天" :value="14" />
          <el-option label="最近 30 天" :value="30" />
          <el-option label="最近 90 天" :value="90" />
        </el-select>
        <el-button :icon="Refresh" :loading="loading" @click="loadStatistics">刷新</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="resource" />

    <div class="metric-grid" v-loading="loading">
      <div class="metric-panel accent-blue">
        <div class="metric-label">今日发布</div>
        <div class="metric-value">{{ display(summary.today_count || 0) }}</div>
        <div class="metric-sub">周期总计 {{ display(summary.total_releases || 0) }}</div>
      </div>
      <div class="metric-panel accent-green">
        <div class="metric-label">成功率</div>
        <div class="metric-value">{{ display(formatPercent(summary.success_rate)) }}</div>
        <div class="metric-sub">成功 {{ display(summary.success_count || 0) }}</div>
      </div>
      <div class="metric-panel accent-red">
        <div class="metric-label">失败发布</div>
        <div class="metric-value">{{ display(summary.failed_count || 0) }}</div>
        <div class="metric-sub">执行中 {{ display(summary.running_count || 0) }}</div>
      </div>
      <div class="metric-panel accent-amber">
        <div class="metric-label">回滚次数</div>
        <div class="metric-value">{{ display(summary.rollback_count || 0) }}</div>
        <div class="metric-sub" title="平均值仅包含已记录耗时的发布；零值缺少样本信息时显示为未知。">平均耗时 {{ display(formatDuration(summary.avg_duration_seconds)) }}</div>
      </div>
    </div>

    <ReleaseStatisticsCharts :statistics="statistics" :days="days" :loading="loading" :error="resource.error" />
    <p class="scope-note">指标与趋势按创建时间统计最近 {{ days }} 天。成功率包含周期内待发布与执行中记录；零发布时不适用。回滚数包含回滚发布及标记过回滚状态的记录。状态分布、排行榜与最近发布覆盖全部历史。</p>

    <div class="rank-grid">
      <section class="panel">
        <div class="panel-header">
          <h3>应用发布 Top 10</h3><span>全部历史 · 当前权限范围</span>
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
        <template #empty><ListEmptyState :error="resource.error" :loading="resource.loading" title="暂无记录" @retry="resource.retry" /></template></el-table>
      </section>

      <section class="panel">
        <div class="panel-header">
          <h3>流水线发布 Top 10</h3><span>全部历史 · 当前权限范围</span>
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
        <template #empty><ListEmptyState :error="resource.error" :loading="resource.loading" title="暂无记录" @retry="resource.retry" /></template></el-table>
      </section>
    </div>

    <section class="panel">
      <div class="panel-header">
        <h3>最近发布</h3><span>全部历史 · 最近 10 条</span>
      </div>
      <el-table :data="recentReleases" stripe v-loading="(loading) || resource.loading">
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
        <el-table-column label="创建时间" width="180"><template #default="{ row }">{{ formatTime(row.created_at) }}</template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="resource.error" :loading="resource.loading" title="暂无记录" @retry="resource.retry" /></template></el-table>
    </section>

    <ReleaseDetailDrawer v-model="detailVisible" :release-id="detailId" />
  </div>
</template>

<script setup>
import { listColumns } from '@/components/common/listColumns'
import { computed, onMounted, ref } from 'vue'
import { Refresh, View } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import ReleaseDetailDrawer from '@/components/cicd/ReleaseDetailDrawer.vue'
import ReleaseStatisticsCharts from '@/components/cicd/ReleaseStatisticsCharts.vue'
import { getReleaseStatistics } from '@/api/cicd'
import { useAsyncResource } from '@/composables/useAsyncResource'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import { formatTime } from '@/utils/format'
const days = ref(14)
const resource = useAsyncResource(getReleaseStatistics, {})
const statistics = computed(() => resource.data)
const loading = computed(() => resource.loading)
const ready = computed(() => resource.hasData && !resource.loading && !resource.error)
const display = value => ready.value ? value : '—'
const summary = computed(() => statistics.value.summary || {})
const topApplications = computed(() => statistics.value.top_applications || [])
const topPipelines = computed(() => statistics.value.top_pipelines || [])
const recentReleases = computed(() => statistics.value.recent_releases || [])
const detailVisible = ref(false)
const detailId = ref(null)
const maxRankCount = computed(() => Math.max(1, ...[...topApplications.value, ...topPipelines.value].map(item => Number(item.count || 0))))
const rankPercent = count => Math.round(Number(count || 0) / maxRankCount.value * 100)
const formatPercent = value => summary.value.total_releases > 0 && value != null ? `${Number(value).toFixed(1)}%` : '—'
const formatDuration = seconds => seconds == null || Number(seconds) === 0 ? '—' : `${Number(seconds).toFixed(1)} s`
const loadStatistics = () => resource.load({ days: days.value })
const openDetail = row => { detailId.value = row.id; detailVisible.value = true }
const rowActions = row => [{ label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) }]
onMounted(loadStatistics)
</script>

<style scoped>
.scope-note { color: var(--text-tertiary); font-size: 12px; line-height: 1.8; margin: 0; }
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
.accent-blue { --metric-color: var(--chart-blue); }
.accent-green { --metric-color: var(--chart-green); }
.accent-red { --metric-color: var(--chart-rose); }
.accent-amber { --metric-color: var(--chart-amber); }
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
