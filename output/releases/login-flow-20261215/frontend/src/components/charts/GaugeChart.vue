<template>
  <BaseChart
    :option="option"
    :height="height"
    theme="opspilot"
    :loading="loading"
    :empty="value == null"
    empty-text="健康覆盖率暂不可用"
    :aria-label="`${label} ${value == null ? '不可用' : `${value}%`}`"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, token, tint } from '@/utils/chart-policy'

const props = withDefaults(defineProps<{
  value: number | null
  label?: string
  detail?: string
  height?: string
  loading?: boolean
}>(), { label: '健康覆盖率', detail: '', height: '156px', loading: false })

const color = computed(() => {
  if (props.value == null) return token('--text-tertiary')
  if (props.value >= 80) return chartColor('green')
  if (props.value >= 50) return chartColor('amber')
  return chartColor('rose')
})

const option = computed(() => ({
  animationDuration: 700,
  series: [{
    type: 'gauge',
    startAngle: 210,
    endAngle: -30,
    min: 0,
    max: 100,
    radius: '94%',
    center: ['50%', '57%'],
    progress: { show: true, width: 10, roundCap: true, itemStyle: { color: color.value, shadowBlur: 8, shadowColor: tint(color.value, .28) } },
    axisLine: { lineStyle: { width: 10, color: [[1, token('--border-color')]] } },
    axisTick: { show: true, splitNumber: 5, distance: 5, length: 3, lineStyle: { color: token('--border-light'), width: 1 } },
    splitLine: { show: false },
    axisLabel: { show: false },
    pointer: { show: false },
    anchor: { show: false },
    title: { offsetCenter: [0, '28%'], color: token('--text-secondary'), fontSize: 13 },
    detail: {
      valueAnimation: true,
      offsetCenter: [0, '-4%'],
      color: token('--text-primary'),
      fontSize: 32,
      fontWeight: 650,
      fontFamily: 'JetBrains Mono, monospace',
      formatter: '{value}%',
    },
    data: [{ value: props.value ?? 0, name: props.detail || props.label }],
  }],
}))
</script>
