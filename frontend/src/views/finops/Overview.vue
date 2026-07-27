<template>
  <div class="page-container finops-overview">
    <PageHeader title="成本经营驾驶舱" icon="DataAnalysis" accent="#37d39a">
      <template #subtitle>以业务系统、责任和成本效率为中心的云成本经营视图</template>
      <template #actions>
        <el-date-picker v-model="cycle" type="month" value-format="YYYY-MM" :clearable="false" class="cycle-picker" @change="load" />
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
      </template>
    </PageHeader>

    <section class="dashboard-filters" aria-label="经营驾驶舱筛选">
      <el-select v-model="filters.department" clearable placeholder="部门" @change="load"><el-option v-for="item in departments" :key="item" :label="item" :value="item"/></el-select>
      <el-select v-model="filters.business_system_id" clearable filterable placeholder="业务系统" @change="load"><el-option v-for="item in systems" :key="item.id" :label="item.name" :value="item.id"/></el-select>
      <el-select v-model="filters.application_id" clearable filterable placeholder="应用" @change="changeApplication"><el-option v-for="item in applications" :key="item.id" :label="item.name" :value="item.id"/></el-select>
      <el-select v-model="filters.environment_id" clearable placeholder="环境" @change="load"><el-option v-for="item in environments" :key="item.id" :label="item.name" :value="item.id"/></el-select>
      <el-select v-model="filters.cost_center_code" clearable filterable placeholder="成本中心" @change="load"><el-option v-for="item in costCenters" :key="item" :label="item" :value="item"/></el-select>
      <el-select v-model="filters.cloud_type" clearable placeholder="云厂商" @change="load"><el-option v-for="item in cloudOptions" :key="item.value" :label="item.label" :value="item.value"/></el-select>
    </section>

    <section class="metric-grid" v-loading="loading">
      <article v-for="item in metrics" :key="item.label" class="metric-card" :class="item.tone">
        <span class="metric-label">{{ item.label }}</span>
        <strong class="metric-value">{{ item.value }}</strong>
        <span class="metric-hint">{{ item.hint }}</span>
      </article>
    </section>

    <section class="signal-band" v-if="summary">
      <div class="signal-copy">
        <span class="eyebrow">成本归属</span>
        <strong>{{ formatPercent(summary.allocation_coverage) }} 已按业务规则分摊</strong>
        <p>未归属费用需要完成应用绑定或费用分摊规则，才会进入业务系统成本。</p>
      </div>
      <div class="signal-amount">
        <span>未归属费用</span>
        <strong>{{ money(summary.unallocated) }}</strong>
      </div>
      <el-button type="primary" plain @click="$router.push('/finops/governance')">处理归属治理</el-button>
    </section>

    <section class="dashboard-grid composition-grid">
      <article class="data-panel business-panel">
        <header class="panel-header">
          <div><span class="eyebrow">业务成本</span><h3>成本最高的业务系统</h3></div>
          <el-button link type="primary" @click="$router.push('/finops/business-costs')">查看全部</el-button>
        </header>
        <el-table :data="summary?.top_business_systems || []" size="small" :show-header="false" empty-text="暂无已分摊成本">
          <el-table-column min-width="180"><template #default="{ row }"><strong>{{ row.business_system }}</strong></template></el-table-column>
          <el-table-column width="128" align="right"><template #default="{ row }"><span class="amount">{{ money(row.amount) }}</span></template></el-table-column>
        </el-table>
      </article>

      <article class="data-panel cloud-panel">
        <header class="panel-header"><div><span class="eyebrow">云厂商</span><h3>当月费用构成</h3></div></header>
        <div class="cloud-list" v-if="summary?.by_cloud?.length">
          <div v-for="item in summary.by_cloud" :key="item.cloud_type" class="cloud-row">
            <span>{{ cloudLabel(item.cloud_type) }}</span>
            <div class="bar"><i :style="{ width: barWidth(item.amount) }"></i></div>
            <strong>{{ money(item.amount) }}</strong>
          </div>
        </div>
        <el-empty v-else description="暂无费用数据" :image-size="56" />
      </article>

      <article class="data-panel environment-panel">
        <header class="panel-header"><div><span class="eyebrow">环境构成</span><h3>已归属费用占比</h3></div></header>
        <div class="cloud-list" v-if="summary?.by_environment?.length">
          <div v-for="item in summary.by_environment" :key="item.environment" class="cloud-row environment-row">
            <span>{{ item.environment }}</span>
            <div class="bar"><i :style="{ width: `${Math.max(6, Number(item.share || 0))}%` }"></i></div>
            <strong>{{ Number(item.share || 0).toFixed(1) }}%</strong>
          </div>
        </div>
        <el-empty v-else description="暂无环境归属费用" :image-size="56" />
      </article>
    </section>

    <section class="dashboard-grid governance-grid">
      <article class="data-panel">
        <header class="panel-header"><div><span class="eyebrow">预算责任</span><h3>预算偏差与预警</h3></div><strong :class="summary?.budget_variance>0?'negative':'positive'">{{signedMoney(summary?.budget_variance)}}</strong></header>
        <el-table :data="summary?.budget_alerts || []" size="small" height="220"><el-table-column prop="scope_name" label="预算对象" min-width="140"/><el-table-column label="预算" width="110" align="right"><template #default="{row}">{{money(row.budget)}}</template></el-table-column><el-table-column label="实际" width="110" align="right"><template #default="{row}">{{money(row.actual)}}</template></el-table-column><el-table-column label="状态" width="90"><template #default="{row}"><el-tag :type="row.status==='normal'?'success':row.status==='warning'?'warning':'danger'">{{row.status}}</el-tag></template></el-table-column><template #empty><el-empty description="暂无预算预警" :image-size="54"/></template></el-table>
      </article>
      <article class="data-panel">
        <header class="panel-header"><div><span class="eyebrow">优化闭环</span><h3>建议处置与收益</h3></div><el-button link type="primary" @click="$router.push('/finops/optimization')">进入工作台</el-button></header>
        <div class="progress-block"><div><span>处置进度</span><strong>{{formatPercent(summary?.recommendation_progress)}}</strong></div><el-progress :percentage="Number(summary?.recommendation_progress||0)" :show-text="false"/></div>
        <dl class="signal-list"><div><dt>待审批</dt><dd>{{summary?.recommendations?.open||0}}</dd></div><div><dt>逾期责任项</dt><dd class="negative">{{summary?.overdue_recommendation_count||0}}</dd></div><div><dt>预估节省</dt><dd>{{money(summary?.estimated_saving)}}</dd></div><div><dt>已验证节省</dt><dd class="positive">{{money(summary?.verified_saving)}}</dd></div></dl>
      </article>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { getExecutiveSummary, listBusinessSystems } from '@/api/finops'
import * as appApi from '@/api/applications'

const cycle = ref(new Date().toISOString().slice(0, 7))
const summary = ref(null)
const loading = ref(false)
const filters=reactive({department:'',business_system_id:null,application_id:null,environment_id:null,cost_center_code:'',cloud_type:''})
const systems=ref([]),applications=ref([]),environments=ref([])
const departments=computed(()=>[...new Set(systems.value.map(item=>item.department).filter(Boolean))])
const costCenters=computed(()=>[...new Set(systems.value.map(item=>item.cost_center_code).filter(Boolean))])
const cloudOptions=[['aliyun','阿里云'],['tencent','腾讯云'],['huawei','华为云'],['baidu','百度智能云'],['volcengine','火山引擎'],['jdcloud','京东云'],['ucloud','UCloud']].map(([value,label])=>({value,label}))
const money = (value) => `¥${Number(value || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
const formatPercent = (value) => `${Number(value || 0).toFixed(1)}%`
const cloudLabel = (type) => ({ aliyun: '阿里云', tencent: '腾讯云', huawei: '华为云', baidu: '百度智能云', volcengine: '火山引擎', jdcloud: '京东云', ucloud: 'UCloud' }[type] || type)
const metrics = computed(() => [
  { label: '本月云成本', value: money(summary.value?.total), hint: `${summary.value?.billing_cycle || cycle.value} 已同步费用`, tone: 'primary' },
  { label: '月末预测', value: money(summary.value?.month_end_forecast), hint: `${summary.value?.forecast_basis_days || 0} 天实际费用线性预测`, tone: 'violet' },
  { label: '预算偏差', value: signedMoney(summary.value?.budget_variance), hint: `预算 ${money(summary.value?.budget_total)}`, tone: Number(summary.value?.budget_variance||0)>0?'warning':'success' },
  { label: '成本环比', value: `${Number(summary.value?.month_over_month||0)>0?'+':''}${formatPercent(summary.value?.month_over_month)}`, hint: `对比 ${summary.value?.previous_cycle||'上月'}`, tone: Math.abs(Number(summary.value?.month_over_month||0))>=20?'warning':'primary' },
  { label: '未归属费用', value: money(summary.value?.unallocated), hint: '需要完成映射或分摊规则', tone: 'warning' },
  { label: '可节省金额', value: money(summary.value?.estimated_saving), hint: `${summary.value?.overdue_recommendation_count||0} 项责任逾期`, tone: 'success' },
])
const signedMoney = (value) => `${Number(value||0)>0?'+':''}${money(value)}`
const barWidth = (amount) => {
  const max = Math.max(...(summary.value?.by_cloud || []).map((item) => Number(item.amount || 0)), 1)
  return `${Math.max(6, Number(amount || 0) / max * 100)}%`
}
async function load() {
  loading.value = true
  try { summary.value = await getExecutiveSummary({ billing_cycle: cycle.value, ...Object.fromEntries(Object.entries(filters).filter(([,value])=>value!==''&&value!=null)) }) } finally { loading.value = false }
}
async function changeApplication(){filters.environment_id=null;environments.value=[];if(filters.application_id){const data=await appApi.listApplicationEnvironments(filters.application_id,{page:1,page_size:200});environments.value=data.items||[]}await load()}
async function loadOptions(){const [systemData,appData]=await Promise.all([listBusinessSystems(),appApi.listAllApplications()]);systems.value=systemData;applications.value=appData.items||[]}
onMounted(async()=>{await loadOptions();await load()})
</script>

<style scoped>
.metric-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; }
.dashboard-filters{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px;padding:10px 12px;margin-bottom:14px;border-bottom:1px solid var(--border-color);background:var(--bg-card)}
.metric-card,.data-panel,.signal-band { border:1px solid var(--border-color, rgba(148,163,184,.16)); background:var(--bg-card); }
.metric-card { min-height:132px; padding:18px; display:flex; flex-direction:column; gap:8px; border-radius:8px; box-shadow:var(--shadow-card); }
.metric-label,.metric-hint,.eyebrow { color:var(--text-tertiary); font-size:12px; }
.metric-value { font-size:26px; line-height:1.1; color:var(--text-primary); }
.metric-hint { margin-top:auto; }.metric-card.primary { border-top:2px solid #4da3ff; }.metric-card.success { border-top:2px solid #37d39a; }.metric-card.warning { border-top:2px solid #f4b45d; }.metric-card.violet { border-top:2px solid #9b8afb; }
.signal-band { margin-top:14px; min-height:104px; padding:18px 20px; display:flex; align-items:center; gap:28px; border-radius:8px; background:linear-gradient(90deg, rgba(55,211,154,.10), transparent 55%); }.signal-copy { flex:1; display:grid; gap:5px; }.signal-copy strong { color:var(--text-primary); }.signal-copy p { margin:0; color:var(--text-secondary); font-size:13px; }.signal-amount { display:grid; gap:4px; min-width:150px; color:var(--text-secondary); font-size:12px; }.signal-amount strong,.amount { color:#f4b45d; font-size:18px; }
.dashboard-grid { display:grid; grid-template-columns:1.1fr .9fr; gap:14px; margin-top:14px; }.data-panel { padding:18px; border-radius:8px; min-height:290px; }.panel-header { display:flex; align-items:flex-start; justify-content:space-between; margin-bottom:12px; }.panel-header h3 { margin:3px 0 0; font-size:16px; color:var(--text-primary); }.cloud-list { display:grid; gap:17px; padding-top:12px; }.cloud-row { display:grid; grid-template-columns:92px 1fr 108px; gap:10px; align-items:center; color:var(--text-secondary); font-size:13px; }.cloud-row strong { text-align:right; color:var(--text-primary); font-size:13px; }.bar { height:8px; overflow:hidden; background:rgba(148,163,184,.12); border-radius:99px; }.bar i { display:block; height:100%; background:#4da3ff; border-radius:99px; }
.composition-grid{grid-template-columns:1.15fr .9fr .9fr}.environment-row .bar i{background:#37d39a}.environment-row strong{color:#37d39a}
.governance-grid .data-panel{min-height:280px}.progress-block{display:grid;gap:8px;padding:14px 0}.progress-block>div{display:flex;justify-content:space-between;color:var(--text-secondary)}.signal-list{display:grid;grid-template-columns:repeat(2,1fr);margin:12px 0 0;border-top:1px solid var(--border-color)}.signal-list div{padding:14px 4px;border-bottom:1px solid var(--border-color)}.signal-list dt{color:var(--text-tertiary);font-size:12px}.signal-list dd{margin:5px 0 0;font-size:18px;font-weight:600;font-variant-numeric:tabular-nums}.positive{color:var(--color-success)}.negative{color:var(--color-danger)}
@media (max-width: 1280px) { .composition-grid{grid-template-columns:1fr 1fr}.composition-grid .business-panel{grid-column:1/-1} } @media (max-width: 1080px) { .dashboard-filters{grid-template-columns:repeat(3,1fr)}.metric-grid{grid-template-columns:repeat(2,1fr)} .dashboard-grid{grid-template-columns:1fr}.composition-grid .business-panel{grid-column:auto}.signal-band{align-items:flex-start;flex-wrap:wrap} } @media (max-width: 640px) { .dashboard-filters,.metric-grid{grid-template-columns:1fr}.signal-amount{min-width:0}.cloud-row{grid-template-columns:80px 1fr 90px} }
</style>
