<template>
  <div class="release-chart-grid">
    <section class="chart-panel">
      <header><h3>发布趋势</h3><span>最近 {{ days }} 天 · 按创建日期</span></header>
      <BaseChart :option="trendOption" :loading="loading" :empty="!!error || !statistics.trend?.length" :empty-text="error ? '读取失败，趋势未知' : '暂无发布趋势'" aria-label="周期发布总数、成功与失败趋势" />
    </section>
    <section class="chart-panel">
      <header><h3>状态分布</h3><span>{{ error || loading ? '—' : statusTotal }} 条 · 全部历史</span></header>
      <BaseChart :option="statusOption" :loading="loading" :empty="!!error || statusTotal === 0" :empty-text="error ? '读取失败，分布未知' : '暂无发布记录'" aria-label="当前权限范围内全部历史发布状态分布" />
    </section>
  </div>
</template>
<script setup>
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
const props = defineProps({ statistics: { type: Object, default: () => ({}) }, days: Number, loading: Boolean, error: String })
const token = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim()
const statusTotal = computed(() => (props.statistics.status_distribution || []).reduce((sum, item) => sum + Number(item.count || 0), 0))
const statusConfig = {
  success: ['成功', '--chart-green'], failed: ['失败', '--chart-rose'], pending: ['待发布', '--chart-amber'],
  executing: ['执行中', '--chart-blue'], cancelled: ['已取消', '--text-tertiary'], rolled_back: ['已回滚', '--chart-violet'],
}
const trendOption = computed(() => {
  const trend = props.statistics.trend || []
  return {
    color: ['--chart-blue', '--chart-green', '--chart-rose'].map(token),
    tooltip: { trigger: 'axis', confine: true }, legend: { top: 0 },
    grid: { left: 16, right: 18, top: 48, bottom: 36, containLabel: true },
    xAxis: { type: 'category', data: trend.map(item => item.date), axisLabel: { formatter: value => value.slice(5) } },
    yAxis: { type: 'value', minInterval: 1 },
    series: [
      { name: '总数', type: 'line', smooth: false, showSymbol: false, data: trend.map(item => item.total ?? null) },
      { name: '成功', type: 'line', smooth: false, showSymbol: false, data: trend.map(item => item.success ?? null) },
      { name: '失败', type: 'bar', barMaxWidth: 14, data: trend.map(item => item.failed ?? null) },
    ],
  }
})
const statusOption = computed(() => ({
  tooltip: { trigger: 'item', confine: true }, legend: { bottom: 0, type: 'scroll' },
  series: [{ type: 'pie', radius: ['46%', '69%'], center: ['50%', '43%'],
    label: { show: false }, emphasis: { label: { show: true, formatter: '{b}: {c}' } },
    data: (props.statistics.status_distribution || []).map(item => ({
      name: statusConfig[item.status]?.[0] || item.status || '未知', value: item.count,
      itemStyle: { color: token(statusConfig[item.status]?.[1] || '--text-tertiary') },
    })),
  }],
}))
</script>
<style scoped>
.release-chart-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.chart-panel{min-width:0;padding:16px;border:1px solid var(--border-color);border-radius:var(--radius-card);background:var(--bg-container)}
header{display:flex;justify-content:space-between;flex-wrap:wrap;align-items:center;gap:10px;margin-bottom:16px}
h3{margin:0;font-size:15px;color:var(--text-primary)}
header span{font-size:12px;color:var(--text-tertiary);font-variant-numeric:tabular-nums}
@media(max-width:760px){.release-chart-grid{grid-template-columns:minmax(0,1fr)}}
</style>
