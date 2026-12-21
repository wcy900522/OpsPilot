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

const props = withDefaults(defineProps<{
  dimensions: Array<{ name: string; value: number; raw: number }>
  height?: string
}>(), { height: '224px' })

const option = computed(() => ({
  tooltip: {
    trigger: 'item',
    backgroundColor: '#101620',
    borderColor: 'rgba(202,216,236,.18)',
    textStyle: { color: '#f3f6fa', fontSize: 14 },
    formatter: () => props.dimensions.map((item) => `${item.name}：${item.raw}`).join('<br/>'),
  },
  radar: {
    center: ['50%', '51%'],
    radius: '70%',
    splitNumber: 4,
    indicator: props.dimensions.map((item) => ({ name: item.name, max: 100 })),
    axisName: { color: '#aab4c3', fontSize: 13 },
    axisLine: { lineStyle: { color: 'rgba(77,203,255,.18)' } },
    splitLine: { lineStyle: { color: 'rgba(202,216,236,.11)' } },
    splitArea: { areaStyle: { color: ['rgba(77,203,255,.012)', 'rgba(77,203,255,.045)'] } },
  },
  series: [{
    type: 'radar',
    symbol: 'circle',
    symbolSize: 7,
    data: [{
      value: props.dimensions.map((item) => item.value),
      name: '风险信号强度',
      areaStyle: { color: 'rgba(240,180,90,.22)' },
      lineStyle: { color: '#f0b45a', width: 2.2, shadowBlur: 9, shadowColor: 'rgba(240,180,90,.28)' },
      itemStyle: { color: '#f0b45a', shadowBlur: 8, shadowColor: 'rgba(240,180,90,.58)' },
    }],
  }],
}))
</script>
