<template>
  <BaseChart
    :option="option"
    :height="height"
    theme="opspilot"
    :loading="loading"
    :empty="series.length === 0"
    empty-text="趋势数据尚未接入"
    aria-label="最近二十四小时运营信号趋势"
    :summary="series.map(item => `${item.label}，合计 ${item.points.reduce((sum,p) => sum+p.value,0)} 项`).join('；')"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import type { DashboardTrendSeries } from '@/types/dashboard'

const props = withDefaults(defineProps<{
  series: DashboardTrendSeries[]
  height?: string
  loading?: boolean
}>(), { height: '250px', loading: false })

const toneColor: Record<string, string> = {
  danger: '#ff829f', warning: '#f4c278', success: '#45dfb1', info: '#60d0ff', neutral: '#b49aff',
}
const toneArea: Record<string, string> = {
  danger: 'rgba(255,102,122,.16)', warning: 'rgba(240,180,90,.14)', success: 'rgba(57,201,145,.14)', info: 'rgba(77,203,255,.15)', neutral: 'rgba(138,152,170,.1)',
}

const buckets = computed(() => props.series[0]?.points.map((point) => point.bucket) || [])
const option = computed(() => ({
  animationDuration: 700,
  grid: { left: 44, right: 24, top: 48, bottom: 34, containLabel: true },
  tooltip: { trigger: 'axis', backgroundColor: '#132a3b', borderColor: 'rgba(202,216,236,.18)', textStyle: { color: '#f3f6fa', fontSize: 14 } },
  legend: { top: 10, right: 18, icon: 'circle', itemWidth: 8, itemHeight: 8, itemGap: 16, textStyle: { fontSize: 13 } },
  xAxis: { type: 'category', boundaryGap: false, data: buckets.value, axisLabel: { fontSize: 13, margin: 13, formatter: (value: string) => new Date(value).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false}), hideOverlap: true } },
  yAxis: { type: 'value', minInterval: 1, axisLabel: { fontSize: 13, margin: 12 }, splitLine: { lineStyle: { type: 'dashed' } } },
  series: props.series.map((item) => ({
    name: item.label,
    type: 'line',
    smooth: .25,
    smoothMonotone: 'x',
    connectNulls: false,
    showSymbol: false,
    symbolSize: 7,
    data: item.points.map((point) => point.value),
    lineStyle: { width: 2.3, color: toneColor[item.tone], shadowBlur: 8, shadowColor: `${toneColor[item.tone]}44` },
    itemStyle: { color: toneColor[item.tone], shadowBlur: 8, shadowColor: `${toneColor[item.tone]}66` },
    areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: toneArea[item.tone] }, { offset: 1, color: 'rgba(8,10,15,0)' }] } },
    emphasis: { focus: 'series' },
  })),
}))
</script>
