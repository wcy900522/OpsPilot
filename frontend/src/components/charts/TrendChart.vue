<template>
  <BaseChart
    :option="option"
    :height="height"
    theme="opspilot"
    :loading="loading"
    :empty="!samples.length"
    empty-text="趋势数据尚未接入"
    aria-label="最近二十四小时运营信号趋势"
    :summary="series.map((item,i) => `${item.label}，${samples.filter(row => row.values[i] != null).length} 个有效采样`).join('；')"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, chartGradient, tint, token } from '@/utils/chart-policy'
import type { DashboardTrendSeries } from '@/types/dashboard'
import type { alignSamples } from '@/utils/trend-samples'

const props = withDefaults(defineProps<{
  series: DashboardTrendSeries[]
  samples: ReturnType<typeof alignSamples>
  height?: string
  loading?: boolean
}>(), { height: '250px', loading: false })

const toneColor: Record<string, string> = {
  danger: chartColor('rose'), warning: chartColor('amber'), success: chartColor('green'),
  info: chartColor('blue'), neutral: chartColor('violet'),
}

const buckets = computed(() => props.samples.map(row => row.bucket))
const option = computed(() => ({
  animationDuration: 700,
  grid: { left: 18, right: 24, top: 48, bottom: 16, containLabel: true },
  tooltip: { trigger: 'axis' },
  legend: { top: 10, right: 18, icon: 'circle', itemWidth: 8, itemHeight: 8, itemGap: 16, textStyle: { fontSize: 13 } },
  xAxis: { type: 'category', boundaryGap: false, data: buckets.value, axisLabel: { fontSize: 13, margin: 13, formatter: (value: string) => new Date(value).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false}), hideOverlap: true } },
  yAxis: { type: 'value', minInterval: 1, axisLabel: { fontSize: 13, margin: 12 }, splitLine: { lineStyle: { type: 'dashed' } } },
  series: props.series.map((item, i) => ({
    name: item.label,
    type: 'line',
    smooth: .25,
    smoothMonotone: 'x',
    connectNulls: false,
    showSymbol: false,
    symbolSize: 7,
    data: props.samples.map(row => row.values[i]),
    symbol: 'circle',
    lineStyle: { width: 2.5, color: toneColor[item.tone], shadowBlur: 6, shadowColor: tint(toneColor[item.tone], .24) },
    itemStyle: { color: toneColor[item.tone], borderWidth: 2, borderColor: token('--bg-container') },
    areaStyle: { color: chartGradient(toneColor[item.tone], .32, 0) },
    emphasis: { focus: 'series', lineStyle: { width: 3.5 } },
  })),
}))
</script>
