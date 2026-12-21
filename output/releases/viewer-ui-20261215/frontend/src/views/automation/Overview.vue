<template>
  <section class="page-container ui-workbench automation-overview">
    <PageHeader title="自动化概览" description="从执行结果定位失败任务，查看脚本与作业的使用情况。" icon="Operation"><template #actions><el-button :loading="pageQueryState.loading" @click="loadData">刷新</el-button><el-button type="primary" @click="$router.push('/automation/executions')">进入执行中心</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <div class="automation-metrics"><div v-for="item in cards" :key="item.key"><span>{{ item.label }}</span><strong>{{ item.value }}</strong></div></div>
    <div class="automation-analysis">
      <section class="panel"><header><h3>近期执行状态</h3><span>最近 {{ recent.length }} 条记录样本</span></header><BaseChart :option="statusOption" :empty="!recent.length" :loading="pageQueryState.panel('recent').loading" height="290px" :empty-text="pageQueryState.panel('recent').error ? '执行数据暂不可用' : '暂无执行样本'" aria-label="近期执行状态分布" :summary="statusItems.map(i=>`${i.name} ${i.value} 条`).join('，')" /><p class="scope-note">样本分布不代表全量执行成功率；取消与审批中记录保留各自状态。</p></section>
      <section class="panel"><header><h3>最近执行</h3><el-button link type="primary" @click="$router.push('/automation/executions')">查看全部 →</el-button></header><el-table :data="recent.slice(0,8)" :max-height="330"><el-table-column prop="execution_id" label="执行" min-width="180" show-overflow-tooltip /><el-table-column label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column><el-table-column label="时间" width="180"><template #default="{row}">{{ formatTime(row.created_at) }}</template></el-table-column><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" title="暂无执行记录" @retry="loadData" /></template></el-table></section>
    </div>
  </section>
</template>
<script setup>
import { computed,onMounted,ref } from 'vue'
import PageHeader from '@/components/common/PageHeader.vue'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, token } from '@/utils/chart-policy'
import { usePageQuery } from '@/composables/usePageQuery'
import { formatTime } from '@/utils/format'
import * as api from '@/api/automation'
const pageQueryState=usePageQuery(),overview=ref({}),recent=ref([])
const cards=computed(()=>[['scripts','脚本','script_count'],['jobs','作业','job_count'],['executions','执行记录','execution_count'],['success','成功执行','success_count'],['failed','失败执行','failed_count']].map(([key,label,field])=>({key,label,value:pageQueryState.display(overview.value[field],'summary')})))
const labels={success:'成功',failed:'失败',running:'执行中',pending_approval:'待审批',queued:'排队中',cancelled:'已取消',rejected:'已拒绝'}
const statusItems=computed(()=>{const counts={};for(const item of recent.value)counts[item.status||'unknown']=(counts[item.status||'unknown']||0)+1;return Object.entries(counts).map(([key,value])=>({name:labels[key]||key,value,itemStyle:{color:{success:chartColor('green'),failed:chartColor('rose'),running:chartColor('blue'),pending_approval:chartColor('amber'),queued:chartColor('violet'),cancelled:token('--text-tertiary'),rejected:chartColor('pink')}[key]||token('--text-tertiary')}}))})
const statusOption=computed(()=>({tooltip:{trigger:'item'},legend:{type:'scroll',bottom:0,icon:'circle',itemWidth:8,itemHeight:8},series:[{type:'pie',radius:['48%','73%'],center:['50%','43%'],label:{show:false},data:statusItems.value}]}))
async function loadData(){await Promise.allSettled([pageQueryState.run('summary',async current=>{overview.value={};const data=await api.getOverview();if(current())overview.value=data||{}}),pageQueryState.run('recent',async current=>{recent.value=[];const data=await api.listExecutions({page:1,page_size:50});if(current())recent.value=data?.items||[]})])}
onMounted(loadData)
</script>
<style scoped>
.automation-metrics{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px}.automation-metrics>div{display:grid;gap:12px;padding:18px;border:1px solid var(--border-color);border-radius:var(--radius-card);background:var(--bg-container)}.automation-metrics span{font-size:13px;color:var(--text-secondary)}.automation-metrics strong{font:600 28px var(--font-mono);color:var(--text-primary)}.automation-analysis{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.4fr);gap:16px}.panel{min-width:0;border:1px solid var(--border-color);border-radius:var(--radius-card);background:var(--bg-container);overflow:hidden}.panel>header{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:16px;border-bottom:1px solid var(--divider)}h3{margin:0;font-size:16px}.panel>header>span,.scope-note{font-size:12px;color:var(--text-tertiary)}.scope-note{padding:12px 16px;line-height:1.7}@media(max-width:1100px){.automation-analysis{grid-template-columns:minmax(0,1fr)}}@media(max-width:760px){.automation-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
