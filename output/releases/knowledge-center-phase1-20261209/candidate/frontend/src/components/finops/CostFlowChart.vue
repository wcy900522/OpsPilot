<template><BaseChart :option="option" :height="height" theme="opspilot" :loading="loading" :empty="!nodes.length||!links.length" empty-text="成本流向数据尚未形成" aria-label="成本流向桑基图" /></template>
<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import type { CostFlowLink, CostFlowNode } from '@/types/finops-dashboard'
import { cloudLabel, compactAmount } from '@/utils/finops-format'
const props=withDefaults(defineProps<{nodes:CostFlowNode[];links:CostFlowLink[];height?:string;loading?:boolean;currency?:string}>(),{height:'380px',loading:false,currency:'CNY'})
const levelColor:Record<string,string>={cloud:'#4dcbff',product:'#9b8afb',resource:'#8a98aa',business_system:'#39c991',unallocated:'#f0b45a'}
const option=computed(()=>({animationDuration:900,tooltip:{trigger:'item',textStyle:{fontSize:14},formatter:(item:{dataType:string;data:{name?:string;labelName?:string;value?:number;amount?:number}})=>`${item.data.labelName||item.data.name||'成本流向'}<br/>${compactAmount(item.data.value??item.data.amount,props.currency)}`},series:[{type:'sankey',left:28,right:38,top:24,bottom:24,nodeWidth:14,nodeGap:15,draggable:false,emphasis:{focus:'adjacency'},data:props.nodes.map(node=>({name:node.id,labelName:node.level==='cloud'?cloudLabel(node.name):node.name,value:node.amount,itemStyle:{color:levelColor[node.level]||'#8a98aa',borderColor:'rgba(255,255,255,.18)',borderWidth:1,shadowBlur:8,shadowColor:'rgba(0,0,0,.24)'}})),links:props.links.map(link=>({source:link.source,target:link.target,value:link.amount})),label:{color:'#b7c1cf',fontSize:13,distance:7,formatter:({data}:{data:{labelName:string}})=>data.labelName},lineStyle:{color:'gradient',opacity:.34,curveness:.48}}]}))
</script>
