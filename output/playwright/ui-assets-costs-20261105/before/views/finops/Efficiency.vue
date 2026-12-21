<template>
  <div class="page-container efficiency-page">
    <PageHeader title="资源效率" icon="TrendCharts" accent="#f4b45d">
      <template #subtitle>基于资源状态、归属、标签和 P95 指标识别低利用与闲置证据</template>
      <template #actions><el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button><el-button type="primary" :icon="TrendCharts" :loading="syncing" @click="syncMetrics">同步利用率</el-button></template>
    </PageHeader>
    <section class="finding-summary">
      <button v-for="item in summaries" :key="item.type" type="button" :class="{active:filter===item.type}" @click="filter=item.type"><span>{{item.label}}</span><strong>{{item.count}}</strong></button>
    </section>
    <el-table v-loading="loading" :data="visibleRows" stripe height="570">
      <el-table-column prop="name" label="资源" min-width="210" />
      <el-table-column prop="resource_type" label="类型" width="110" /><el-table-column prop="cloud_type" label="云厂商" width="120" /><el-table-column prop="region" label="地域" width="130" />
      <el-table-column label="发现类型" width="180"><template #default="{row}">{{findingLabel(row.type)}}</template></el-table-column>
      <el-table-column label="风险" width="90"><template #default="{row}"><el-tag :type="row.risk_level==='low'?'success':'warning'">{{row.risk_level}}</el-tag></template></el-table-column>
      <el-table-column prop="evidence" label="证据" min-width="320" />
      <el-table-column label="P95 / P99" width="130" align="right"><template #default="{row}">{{row.metric?.p95==null?'—':`${row.metric.p95}% / ${row.metric.p99??'—'}${row.metric.p99==null?'':'%'}`}}</template></el-table-column>
      <el-table-column label="依赖保护" width="120"><template #default="{row}"><el-tag :type="row.dependency?.topology_complete && row.dependency?.standby_protected!==false?'success':'warning'">{{row.dependency?.topology_complete?'拓扑已登记':'拓扑待补充'}}</el-tag></template></el-table-column>
      <template #empty><el-empty description="当前没有符合规则的效率发现" /></template>
    </el-table>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Refresh, TrendCharts } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import { getEfficiencyFindings, syncResourceMetrics } from '@/api/finops'
const loading=ref(false),syncing=ref(false),rows=ref([]),filter=ref('all')
const labelMap={stopped_but_retained:'长期关机仍计费',unowned_resource:'无主资源',missing_ownership_mapping:'未归属(名称/标签)',low_cpu_utilization:'计算实例低利用',low_database_utilization:'数据库/缓存低利用',nonprod_night_running:'非生产夜间运行',cost_anomaly:'成本异常',orphan_disk:'未挂载磁盘',orphan_eip:'未绑定 EIP',orphan_lb:'空负载均衡'}
const findingLabel=type=>labelMap[type]||type
const summaries=computed(()=>[{type:'all',label:'全部发现',count:rows.value.length},...Object.entries(labelMap).map(([type,label])=>({type,label,count:rows.value.filter(row=>row.type===type).length})).filter(item=>item.count)])
const visibleRows=computed(()=>filter.value==='all'?rows.value:rows.value.filter(row=>row.type===filter.value))
async function load(){loading.value=true;try{rows.value=await getEfficiencyFindings()}finally{loading.value=false}}
async function syncMetrics(){syncing.value=true;try{const result=await syncResourceMetrics({hours:168});ElMessage.success(result.created?'利用率同步任务已入队':'利用率任务正在执行')}finally{syncing.value=false}}
onMounted(load)
</script>

<style scoped>
.efficiency-page{display:flex;flex-direction:column;gap:14px}.finding-summary{display:flex;overflow:auto;border-bottom:1px solid var(--border-color);background:var(--bg-card)}.finding-summary button{min-width:150px;min-height:70px;padding:12px 15px;border:0;border-right:1px solid var(--border-color);background:transparent;color:var(--text-secondary);text-align:left;cursor:pointer}.finding-summary button.active{box-shadow:inset 0 -2px #f4b45d;color:var(--text-primary)}.finding-summary span,.finding-summary strong{display:block}.finding-summary strong{margin-top:4px;font-size:20px;font-variant-numeric:tabular-nums}
</style>
