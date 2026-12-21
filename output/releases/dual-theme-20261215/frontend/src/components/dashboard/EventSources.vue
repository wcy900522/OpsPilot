<template>
  <DashboardPanel title="事件来源" :description="`最近 ${events.length} 条事件样本，非全量任务占比`">
    <p v-if="failed || stale" class="source-notice" role="status">{{ failed ? '事件读取失败' : '事件数据已过期' }}{{ events.length ? '，以下为上次样本。' : '，来源分布未知。' }}</p>
    <BaseChart :option="option" height="205px" :empty="!events.length" :loading="loading" :empty-text="failed || stale ? '请刷新后查看来源分布' : '当前没有运营事件'" aria-label="最近事件来源分布" :summary="items.map(item => `${item.name} ${item.value} 条`).join('，')" @chart-click="selectSource" />
    <div class="source-legend" aria-label="事件来源数量"><button v-for="item in items" :key="item.name" type="button" :aria-pressed="selected === item.name" @click="selected = selected === item.name ? '' : item.name"><i :style="{background:item.color}" /><span>{{ item.name }}</span><strong>{{ item.value }} <small>{{ (item.value/events.length*100).toFixed(1) }}%</small></strong></button></div>
  </DashboardPanel>
</template>
<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import DashboardPanel from './DashboardPanel.vue'
import type { DashboardEvent } from '@/types/dashboard'
const props = defineProps<{events:DashboardEvent[];failed?:boolean;stale?:boolean;loading?:boolean}>()
const selected = ref('')
import { chartPalette, token } from '@/utils/chart-policy'
const labels: Record<string,string> = {alert:'告警',cloud_sync:'同步',cloud_operation:'云操作',automation:'自动化',delivery:'交付',kubernetes:'容器',finops:'成本治理'}
const items = computed(() => {
  const colors = chartPalette()
  const categories = [...Object.entries(labels), ['other', '其他']]
  return categories.map(([key,name],index) => ({name,color:colors[index % colors.length],value:props.events.filter(item => key === 'other' ? !labels[item.source_type] : item.source_type === key).length})).filter(item => item.value)
})
watch(items, next => { if (!next.some(item => item.name === selected.value)) selected.value = '' })
const option = computed(() => ({color:chartPalette(),title:{text:selected.value || String(props.events.length),subtext:selected.value ? '选中来源' : '事件样本',left:'center',top:'36%',textStyle:{fontSize:24,fontWeight:600},subtextStyle:{color:token('--text-secondary'),fontSize:12}},tooltip:{trigger:'item',valueFormatter:(value:number) => `${value} 条`},series:[{type:'pie',radius:['60%','78%'],center:['50%','50%'],padAngle:3,label:{show:false},itemStyle:{borderRadius:4},data:items.value.map(item => ({...item,itemStyle:{color:item.color,opacity:selected.value && selected.value !== item.name ? .25 : 1}}))}]}))
function selectSource(params:any){selected.value = selected.value === params.name ? '' : params.name}
</script>
<style scoped>
.source-legend{padding:0 16px 16px;display:grid;gap:5px}.source-legend button{display:flex;align-items:center;gap:8px;padding:6px;border:0;border-radius:3px;background:transparent;color:var(--text-secondary);cursor:pointer;font-size:12px;text-align:left}.source-legend button:hover,.source-legend button[aria-pressed=true]{background:var(--surface-hover)}i{width:7px;height:7px;border-radius:50%}strong{margin-left:auto;color:var(--text-primary);font-variant-numeric:tabular-nums}small{margin-left:8px;color:var(--text-secondary);font-weight:400}
.source-notice{padding:12px 16px;color:var(--color-warning);font-size:13px;line-height:1.6}
</style>
