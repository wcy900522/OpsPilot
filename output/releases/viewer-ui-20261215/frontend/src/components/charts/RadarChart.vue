<template>
  <BaseChart
    :option="option"
    :height="height"
    theme="opspilot"
    :empty="dimensions.length === 0"
    empty-text="暂无风险信号"
    aria-label="风险信号强度雷达"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, token, tint, chartGradient } from '@/utils/chart-policy'

const props = withDefaults(defineProps<{
  dimensions: Array<{ name: string; value: number; raw: number }>
  height?: string
}>(), { height: '224px' })

const option = computed(() => ({
  tooltip: {
    trigger: 'item',
    backgroundColor: token('--bg-overlay'),
    borderColor: 'rgba(202,216,236,.18)',
    textStyle: { color: token('--text-primary'), fontSize: 14 },
    formatter: () => props.dimensions.map((item) => `${item.name}：${item.raw}`).join('<br/>'),
  },
  radar: {
    center: ['50%', '51%'],
    radius: '70%',
    splitNumber: 4,
    indicator: props.dimensions.map((item) => ({ name: item.name, max: 100 })),
    axisName: { color: token('--text-secondary'), fontSize: 13 },
    axisLine: { lineStyle: { color: tint(chartColor('blue'), .2) } },
    splitLine: { lineStyle: { color: token('--border-color') } },
    splitArea: { areaStyle: { color: ['transparent', tint(chartColor('blue'), .05)] } },
  },
  series: [{
    type: 'radar',
    symbol: 'circle',
    symbolSize: 7,
    data: [{
      value: props.dimensions.map((item) => item.value),
      name: '风险信号强度',
      areaStyle: { color: chartGradient(chartColor('amber'), .42, .1) },
      lineStyle: { color: chartColor('amber'), width: 2.2, shadowBlur: 9, shadowColor: tint(chartColor('amber'), .22) },
      itemStyle: { color: chartColor('amber'), shadowBlur: 8, shadowColor: tint(chartColor('amber'), .36) },
    }],
  }],
}))
</script>
