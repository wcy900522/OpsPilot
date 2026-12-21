<template><BaseChart :option="option" :height="height" theme="opspilot" :loading="loading" :empty="total<=0" empty-text="当前账期没有可分摊费用" aria-label="成本归属覆盖率" /></template>
<script setup lang="ts">
import { computed } from 'vue'
import { chartColor, token } from '@/utils/chart-policy'
import BaseChart from '@/components/BaseChart.vue'
import { compactAmount } from '@/utils/finops-format'
const props=withDefaults(defineProps<{allocated:number;unallocated:number;height?:string;loading?:boolean;currency?:string}>(),{height:'280px',loading:false,currency:'CNY'})
const total=computed(()=>Number(props.allocated||0)+Number(props.unallocated||0))
const option=computed(()=>({animationDuration:780,tooltip:{trigger:'item',textStyle:{fontSize:14},formatter:({name,value,percent}:{name:string;value:number;percent:number})=>`${name}<br/>${compactAmount(value,props.currency)} · ${percent.toFixed(1)}%`},legend:{bottom:10,left:'center',itemWidth:10,itemHeight:10,itemGap:18,textStyle:{fontSize:13}},series:[{type:'pie',radius:['57%','77%'],center:['50%','45%'],avoidLabelOverlap:true,padAngle:1,label:{show:false},emphasis:{scaleSize:7},itemStyle:{borderColor:token('--bg-container'),borderWidth:2},data:[{name:'已归属',value:Number(props.allocated||0),itemStyle:{color:chartColor('green')}},{name:'待归属',value:Number(props.unallocated||0),itemStyle:{color:chartColor('amber')}}]}],graphic:[{type:'text',left:'center',top:'37%',style:{text:total.value?`${(Number(props.allocated||0)/total.value*100).toFixed(1)}%`:'0.0%',fill:token('--text-primary'),font:'680 32px JetBrains Mono'}},{type:'text',left:'center',top:'52%',style:{text:'分摊覆盖率',fill:token('--text-secondary'),font:'14px Inter'}}]}))
</script>
