<template><BaseChart :option="option" :height="height" theme="opspilot" :loading="loading" :empty="!points.length" empty-text="当前期间没有真实费用趋势" aria-label="费用趋势" /></template>
<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, chartGradient, tint } from '@/utils/chart-policy'
import type { CostTrendPoint } from '@/types/finops-dashboard'
import { compactAmount } from '@/utils/finops-format'
const props=withDefaults(defineProps<{points:CostTrendPoint[];height?:string;loading?:boolean;currency?:string;budget?:number;forecast?:number;billingCycle?:string}>(),{height:'320px',loading:false,currency:'CNY',budget:0,forecast:0,billingCycle:''})
const option = computed(() => {
  const actual = chartColor('green'), budget = chartColor('amber'), forecast = chartColor('blue')
  const monthly = (amount: number) => props.points.map(item => item.bucket.slice(0, 7) === props.billingCycle ? amount : null)
  const format = (value: number) => compactAmount(value, props.currency)
  return {
    grid: { left: 12, right: 16, top: 48, bottom: 16, containLabel: true },
    tooltip: { trigger: 'axis', valueFormatter: format },
    legend: { type: 'scroll', top: 8, right: 12, itemWidth: 16, itemHeight: 8, itemGap: 16 },
    xAxis: { type: 'category', boundaryGap: true, data: props.points.map(i => i.bucket), axisLabel: { margin: 14 } },
    yAxis: { type: 'value', axisLabel: { margin: 12, formatter: format } },
    series: [{
      name: '实际费用', type: 'line', smooth: .28, showSymbol: false, symbol: 'circle', symbolSize: 8,
      data: props.points.map(i => Number(i.amount || 0)),
      lineStyle: { width: 2.5, color: actual, shadowBlur: 6, shadowColor: tint(actual, .22) },
      itemStyle: { color: actual }, areaStyle: { color: chartGradient(actual, .35, 0) }, emphasis: { focus: 'series' },
    }, ...(props.budget > 0 ? [{
      name: '预算', type: 'line', symbol: 'diamond', symbolSize: 10, data: monthly(props.budget),
      lineStyle: { width: 1.5, type: 'dashed', color: budget }, itemStyle: { color: budget },
    }] : []), ...(props.forecast > 0 ? [{
      name: '月末预测', type: 'scatter', symbolSize: 10, data: monthly(props.forecast),
      itemStyle: { color: forecast, shadowBlur: 8, shadowColor: tint(forecast, .42) },
    }] : [])],
  }
})
</script>
