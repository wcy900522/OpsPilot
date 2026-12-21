<template><BaseChart :option="option" :height="height" theme="opspilot" :loading="loading" :empty="!items.length" :empty-text="emptyText" :aria-label="ariaLabel" @chart-click="handleChartClick" /></template>
<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import { compactAmount } from '@/utils/finops-format'
type DistributionItem={name:string;amount:number;[key:string]:unknown}
const props=withDefaults(defineProps<{items:DistributionItem[];height?:string;loading?:boolean;currency?:string;emptyText?:string;ariaLabel?:string;color?:string}>(),{height:'300px',loading:false,currency:'CNY',emptyText:'当前期间没有费用构成',ariaLabel:'费用构成排名',color:'#4dcbff'})
const emit=defineEmits<{itemClick:[item:DistributionItem]}>()
const sorted=computed(()=>[...props.items].sort((a,b)=>Number(a.amount)-Number(b.amount)).slice(-12))
const option=computed(()=>({animationDuration:760,grid:{left:22,right:32,top:22,bottom:24,containLabel:true},tooltip:{trigger:'axis',axisPointer:{type:'shadow',shadowStyle:{color:'rgba(77,203,255,.045)'}},textStyle:{fontSize:14},valueFormatter:(v:number)=>compactAmount(v,props.currency)},xAxis:{type:'value',axisLabel:{fontSize:13,margin:12,formatter:(v:number)=>compactAmount(v,props.currency)},splitLine:{lineStyle:{type:'dashed'}}},yAxis:{type:'category',data:sorted.value.map(i=>i.name),axisLabel:{fontSize:13,margin:13,width:112,overflow:'truncate'}},series:[{type:'bar',data:sorted.value.map(i=>i.amount),barMaxWidth:15,itemStyle:{color:props.color,borderRadius:[0,3,3,0],shadowBlur:7,shadowColor:`${props.color}30`},emphasis:{itemStyle:{shadowBlur:14,shadowColor:`${props.color}50`}},label:{show:true,position:'right',distance:8,color:'#b7c1cf',fontSize:13,fontFamily:'JetBrains Mono',formatter:({value}:{value:number})=>compactAmount(value,props.currency)}}]}))
function handleChartClick(params:{dataIndex?:number}){const item=sorted.value[Number(params.dataIndex)];if(item)emit('itemClick',item)}
</script>
