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

const props = withDefaults(defineProps<{
  value: number | null
  label?: string
  detail?: string
  height?: string
  loading?: boolean
}>(), { label: '健康覆盖率', detail: '', height: '156px', loading: false })

const color = computed(() => {
  if (props.value == null) return '#707b8c'
  if (props.value >= 80) return '#39c991'
  if (props.value >= 50) return '#f0b45a'
  return '#ff667a'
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
    progress: { show: true, width: 10, roundCap: true, itemStyle: { color: color.value, shadowBlur: 12, shadowColor: `${color.value}55` } },
    axisLine: { lineStyle: { width: 10, color: [[1, 'rgba(202,216,236,.09)']] } },
    axisTick: { show: true, splitNumber: 5, distance: 5, length: 3, lineStyle: { color: 'rgba(202,216,236,.18)', width: 1 } },
    splitLine: { show: false },
    axisLabel: { show: false },
    pointer: { show: false },
    anchor: { show: false },
    title: { offsetCenter: [0, '28%'], color: '#8f9baa', fontSize: 13 },
    detail: {
      valueAnimation: true,
      offsetCenter: [0, '-4%'],
      color: '#f3f6fa',
      fontSize: 32,
      fontWeight: 650,
      fontFamily: 'JetBrains Mono, monospace',
      formatter: '{value}%',
    },
    data: [{ value: props.value ?? 0, name: props.detail || props.label }],
  }],
}))
</script>
