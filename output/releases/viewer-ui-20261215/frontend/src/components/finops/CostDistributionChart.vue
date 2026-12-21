<template><BaseChart :option="option" :height="height" theme="opspilot" :loading="loading" :empty="!items.length" :empty-text="emptyText" :aria-label="ariaLabel" @chart-click="handleChartClick" /></template>
<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, chartGradient, token } from '@/utils/chart-policy'
import { compactAmount } from '@/utils/finops-format'
type DistributionItem={name:string;amount:number;[key:string]:unknown}
const props=withDefaults(defineProps<{items:DistributionItem[];height?:string;loading?:boolean;currency?:string;emptyText?:string;ariaLabel?:string;color?:string}>(),{height:'300px',loading:false,currency:'CNY',emptyText:'当前期间没有费用构成',ariaLabel:'费用构成排名',color:'blue'})
const emit=defineEmits<{itemClick:[item:DistributionItem]}>()
const sorted=computed(()=>[...props.items].sort((a,b)=>Number(a.amount)-Number(b.amount)).slice(-12))
const option = computed(() => {
  const color = chartColor(props.color) || props.color
  const format = (value: number) => compactAmount(value, props.currency)
  return {
    grid: { left: 8, right: 78, top: 12, bottom: 10, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: format },
    xAxis: { type: 'value', axisLabel: { margin: 12, formatter: format } },
    yAxis: { type: 'category', data: sorted.value.map(i => i.name), axisLabel: { margin: 10, width: 88, overflow: 'truncate' } },
    series: [{
      type: 'bar', data: sorted.value.map(i => i.amount), barMaxWidth: 15,
      itemStyle: { color: chartGradient(color, .45, 1, true), borderRadius: [0, 4, 4, 0] },
      emphasis: { itemStyle: { color } },
      label: { show: true, position: 'right', distance: 7, color: token('--text-secondary'), fontSize: 12,
        fontFamily: token('--font-mono'), formatter: ({ value }: { value: number }) => format(value) },
    }],
  }
})
function handleChartClick(params:{dataIndex?:number}){const item=sorted.value[Number(params.dataIndex)];if(item)emit('itemClick',item)}
</script>
