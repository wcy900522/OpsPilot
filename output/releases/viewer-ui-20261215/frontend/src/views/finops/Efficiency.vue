<template>
  <div class="page-container efficiency-page ui-workbench">
    <PageHeader title="资源效率" icon="TrendCharts" accent="var(--color-primary)">
      <template #subtitle>基于资源状态、归属、标签和 P95 指标识别低利用与闲置证据</template>
      <template #actions><el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button><el-button type="primary" :icon="TrendCharts" :loading="syncing" @click="syncMetrics">同步利用率</el-button></template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="finding-summary">
      <button v-for="item in summaries" :key="item.type" type="button" :class="{active:filter===item.type}" @click="filter=item.type"><span>{{item.label}}</span><strong>{{ pageQueryState.display(item.count) }}</strong></button>
    </section>
    <DataTableCard>
      <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="visibleRows" stripe height="570">
      <el-table-column v-bind="listColumns.name" prop="name" label="资源" />
      <el-table-column prop="resource_type" label="类型" width="110" /><el-table-column prop="cloud_type" label="云厂商" width="120" /><el-table-column v-bind="listColumns.location" prop="region" label="地域" />
      <el-table-column label="发现类型" width="180"><template #default="{row}">{{findingLabel(row.type)}}</template></el-table-column>
      <el-table-column v-bind="listColumns.status" label="风险"><template #default="{row}"><el-tag :type="row.risk_level==='low'?'success':'warning'">{{row.risk_level}}</el-tag></template></el-table-column>
      <el-table-column prop="evidence" label="证据" min-width="320" />
      <el-table-column label="P95 / P99" width="130" align="right"><template #default="{row}">{{row.metric?.p95==null?'—':`${row.metric.p95}% / ${row.metric.p99??'—'}${row.metric.p99==null?'':'%'}`}}</template></el-table-column>
      <el-table-column label="依赖保护" width="120"><template #default="{row}"><el-tag :type="row.dependency?.topology_complete && row.dependency?.standby_protected!==false?'success':'warning'">{{row.dependency?.topology_complete?'拓扑已登记':'拓扑待补充'}}</el-tag></template></el-table-column>
      <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="当前没有符合规则的效率发现" /></template></template>
    </el-table>
    </DataTableCard>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { computed, onMounted, ref } from 'vue'
import { Refresh, TrendCharts } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import { getEfficiencyFindings, syncResourceMetrics } from '@/api/finops'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
const pageQueryState = usePageQuery()

const loading=ref(false),syncing=ref(false),rows=ref([]),filter=ref('all')
const labelMap={stopped_but_retained:'长期关机仍计费',unowned_resource:'无主资源',missing_ownership_mapping:'未归属(名称/标签)',low_cpu_utilization:'计算实例低利用',low_database_utilization:'数据库/缓存低利用',nonprod_night_running:'非生产夜间运行',cost_anomaly:'成本异常',orphan_disk:'未挂载磁盘',orphan_eip:'未绑定 EIP',orphan_lb:'空负载均衡'}
const findingLabel=type=>labelMap[type]||type
const summaries=computed(()=>[{type:'all',label:'全部发现',count:rows.value.length},...Object.entries(labelMap).map(([type,label])=>({type,label,count:rows.value.filter(row=>row.type===type).length})).filter(item=>item.count)])
const visibleRows=computed(()=>filter.value==='all'?rows.value:rows.value.filter(row=>row.type===filter.value))
async function load(){
  return pageQueryState.run("load", async (_isCurrentQuery) => {
rows.value=[]

loading.value=true;try{{const _queriedValue0 = await getEfficiencyFindings();
 if (!_isCurrentQuery()) return;
 rows.value = _queriedValue0;}
 if (!_isCurrentQuery()) return;
}finally{loading.value=false}
  })
}
async function syncMetrics(){syncing.value=true;try{const result=await syncResourceMetrics({hours:168});ElMessage.success(result.created?'利用率同步任务已入队':'利用率任务正在执行')}finally{syncing.value=false}}
onMounted(load)
</script>

<style scoped>
.efficiency-page{display:flex;flex-direction:column;gap:14px}.finding-summary{display:flex;overflow:auto;border-bottom:1px solid var(--border-color);background:var(--bg-card)}.finding-summary button{min-width:150px;min-height:70px;padding:12px 15px;border:0;border-right:1px solid var(--border-color);background:transparent;color:var(--text-secondary);text-align:left;cursor:pointer}.finding-summary button.active{box-shadow:inset 0 -2px #f4b45d;color:var(--text-primary)}.finding-summary span,.finding-summary strong{display:block}.finding-summary strong{margin-top:4px;font-size:20px;font-variant-numeric:tabular-nums}
</style>
