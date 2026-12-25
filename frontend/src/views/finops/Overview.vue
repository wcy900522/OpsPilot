<template>
  <main class="finops-cockpit cost-overview">
    <FinOpsPageHeader
      title="成本总览"
      subtitle="统一观察成本、预算、归属和优化进度，所有金额来自 FinOps 标准账单事实"
      :observed-at="observedAt"
    >
      <template #actions>
        <el-button :disabled="hasAllocationFilters" @click="$router.push({path:'/finops/cost-analysis',query:{billing_cycle:cycle,cloud_type:filters.cloud_type || undefined,currency:'CNY',amount_basis:'amount'}})">费用分析</el-button>
        <el-date-picker v-model="cycle" type="month" value-format="YYYY-MM" :clearable="false" aria-label="选择成本账期" @change="setCycle" />
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
      </template>
      <template #filters>
        <div class="filter-summary"><span>当前账期 {{ cycle }} · CNY 人民币</span><el-button :aria-expanded="showFilters" @click="showFilters = !showFilters">{{ showFilters ? '收起筛选' : '展开筛选' }}{{ activeFilterCount ? `（${activeFilterCount}）` : '' }}</el-button><el-button v-if="activeFilterCount" link type="primary" @click="resetFilters">清空筛选</el-button></div>
        <FinOpsFilterBar v-show="showFilters">
          <el-select v-model="filters.department" clearable placeholder="全部部门" @change="load"><el-option v-for="item in departments" :key="item" :label="item" :value="item" /></el-select>
          <el-select v-model="filters.business_system_id" clearable filterable placeholder="全部业务系统" @change="load"><el-option v-for="item in systems" :key="item.id" :label="item.name" :value="item.id" /></el-select>
          <el-select v-model="filters.application_id" clearable filterable placeholder="全部应用" @change="changeApplication"><el-option v-for="item in applications" :key="item.id" :label="item.name" :value="item.id" /></el-select>
          <el-select v-model="filters.environment_id" clearable placeholder="全部环境" @change="load"><el-option v-for="item in environments" :key="item.id" :label="item.name" :value="item.id" /></el-select>
          <el-select v-model="filters.cost_center_code" clearable filterable placeholder="全部成本中心" @change="load"><el-option v-for="item in costCenters" :key="item" :label="item" :value="item" /></el-select>
          <el-select v-model="filters.cloud_type" clearable placeholder="全部云厂商" @change="load"><el-option v-for="item in cloudOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select>
        </FinOpsFilterBar>
        <span v-if="hasAllocationFilters">费用分析仅支持按账期和云厂商下钻；请先清除归属筛选。</span>
      </template>
    </FinOpsPageHeader>

    <el-alert v-if="loadError" :title="loadError" type="warning" :closable="false" show-icon />
    <section v-if="route.query.focus === 'risk'" aria-label="治理风险明细" class="risk-evidence">
      <h2>{{ cycle }} 治理风险明细</h2>
      <p v-if="loading" role="status">正在读取本账期明细</p>
      <template v-else>
        <h3>预算预警</h3>
        <ul v-if="warningBudgets.length"><li v-for="item in warningBudgets" :key="item.budget_id">{{ item.scope_name }}：实际 {{ money(item.actual) }} / 预算 {{ money(item.budget) }}</li></ul>
        <p v-else>{{ summary?.budget_warning_count === 0 ? '当前账期没有预算预警' : '预算预警明细暂不可用' }}</p>
        <h3>费用异常</h3>
        <ul v-if="summary?.cost_anomalies?.length"><li v-for="(item,i) in summary.cost_anomalies" :key="i">{{ item.type === 'month_over_month' ? '成本环比' : item.type }}：{{ signedPercent(item.change_percent) }}，本期 {{ money(item.current) }} / 基期 {{ money(item.baseline) }}</li></ul>
        <p v-else>{{ Array.isArray(summary?.cost_anomalies) ? '当前账期没有费用异常' : '费用异常明细暂不可用' }}</p>
        <p>待处理优化建议：{{ openRecommendations ?? '未知' }}</p>
      </template>
    </section>

    <section class="metric-stage" aria-label="成本核心指标">
      <FinOpsMetricCard v-for="item in metrics" :key="item.label" v-bind="item" />
    </section>

    <section v-if="summary" class="governance-signal" :class="{ warning: Number(summary.unallocated || 0) > 0 }">
      <div class="signal-index"><span>ALLOCATION</span><strong>{{ percent(summary.allocation_coverage) }}</strong></div>
      <div class="signal-copy">
        <h2>成本归属覆盖</h2>
        <p>未归属费用不会进入业务系统成本。当前还有 {{ money(summary.unallocated) }} 需要通过资源绑定或分摊规则处理。</p>
      </div>
      <div class="signal-facts"><span>已归属 <b>{{ money(summary.allocated) }}</b></span><span>未绑定资源 <b>{{ summary.unbound_resource_count ?? '—' }}</b></span></div>
      <el-button v-if="filters.application_id && can('app:read')" type="primary" plain @click="router.push(applicationBindings(filters.application_id, cycle))">查看资源归属</el-button>
      <el-button v-else-if="can('app:read')" type="primary" plain @click="router.push(filters.business_system_id ? systemApplications(filters.business_system_id) : { name: 'Applications' })">管理应用归属</el-button>
      <el-button v-else-if="can('finops:governance_manage') && can('finops:cost_read')" type="primary" plain @click="router.push({ name: 'FinOpsGovernance' })">查看分摊规则</el-button>
    </section>

    <section class="overview-grid primary-grid">
      <FinOpsPanel title="十二个月成本走势" kicker="COST TRAJECTORY" :description="trendScopeNote" :meta="`${trend.length} 个真实账期`" :loading="loading">
        <CostTrendChart :points="trend" :budget="hasAllocationFilters ? 0 : Number(summary?.budget_total || 0)" :billing-cycle="cycle" :forecast="hasAllocationFilters ? 0 : Number(summary?.month_end_forecast || 0)" height="340px" :loading="loading" />
      </FinOpsPanel>
      <FinOpsPanel title="成本归属结构" kicker="ALLOCATION COVERAGE" description="已确认归属与待治理费用的真实比例" :loading="loading">
        <AllocationCoverage v-if="summary?.allocated != null && summary?.unallocated != null" :allocated="Number(summary.allocated)" :unallocated="Number(summary.unallocated)" height="340px" :loading="loading" />
        <div v-else class="composed-empty" role="status">{{ loading ? '正在读取成本归属' : '成本归属数据暂不可用' }}</div>
      </FinOpsPanel>
    </section>

    <section class="overview-grid governance-grid">
      <FinOpsPanel title="预算风险" kicker="BUDGET RISK" :meta="summary?.budget_warning_count == null ? '预警数未知' : `${summary.budget_warning_count} 项需关注`" :loading="loading">
        <div v-if="summary?.budget_alerts?.length" class="risk-list">
          <button v-for="item in summary.budget_alerts.slice(0, 6)" :key="item.budget_id" type="button" :disabled="!can('finops:governance_manage') || !can('finops:budget_manage')" @click="router.push({ name: 'FinOpsGovernance', query: { tab: 'budgets' } })">
            <span :class="`risk-dot ${item.status}`" /><strong>{{ item.scope_name }}</strong><span>{{ money(item.actual) }} / {{ money(item.budget) }}</span><em>{{ percent(item.ratio == null ? null : Number(item.ratio) * 100) }}</em>
          </button>
        </div>
        <div v-else class="composed-empty"><strong>{{ summary?.budget_warning_count === 0 ? '当前账期没有预算预警' : '预算预警明细暂不可用' }}</strong></div>
      </FinOpsPanel>
      <FinOpsPanel title="优化闭环" kicker="SAVINGS DELIVERY" :meta="`${percent(summary?.recommendation_progress)} 已闭环`" :loading="loading">
        <template #actions><el-button link type="primary" @click="$router.push('/finops/optimization')">进入工作台</el-button></template>
        <div class="optimization-stage">
          <div class="progress-copy"><span>建议处置进度</span><strong>{{ percent(summary?.recommendation_progress) }}</strong></div>
          <el-progress v-if="summary?.recommendation_progress != null" :percentage="Number(summary.recommendation_progress)" :show-text="false" />
          <dl><div><dt>待处理</dt><dd>{{ openRecommendations ?? '—' }}</dd></div><div><dt>责任逾期</dt><dd class="danger">{{ summary?.overdue_recommendation_count ?? '—' }}</dd></div><div><dt>预估节省</dt><dd>{{ money(summary?.estimated_saving) }}</dd></div><div><dt>已验证节省</dt><dd class="success">{{ money(summary?.verified_saving) }}</dd></div></dl>
        </div>
      </FinOpsPanel>
    </section>

    <section class="overview-grid composition-grid">
      <FinOpsPanel title="业务系统成本 Top 10" kicker="BUSINESS RANK" :meta="can('finops:cost_read') ? '点击查看系统明细' : ''" :loading="loading">
        <template #actions><el-button v-if="can('finops:cost_read')" link type="primary" @click="router.push({ name: 'FinOpsBusinessCosts', query: { billing_cycle: cycle } })">查看全部</el-button></template>
        <CostDistributionChart :items="businessRanking" @item-click="openBusinessCost" height="310px" color="green" :empty-text="summary?.top_business_systems ? '当前账期没有已归属业务成本' : '业务排名数据暂不可用'" aria-label="业务系统成本排名" />
      </FinOpsPanel>
      <FinOpsPanel title="云厂商费用构成" kicker="CLOUD MIX" :meta="`${summary?.by_cloud?.length ?? '—'} 家云厂商`" :loading="loading">
        <CostDistributionChart :items="cloudDistribution" height="310px" color="blue" :empty-text="summary?.by_cloud ? '当前账期没有云费用' : '云费用数据暂不可用'" aria-label="云厂商费用构成" />
      </FinOpsPanel>
      <FinOpsPanel title="环境费用构成" kicker="ENVIRONMENT MIX" :meta="`${summary?.by_environment?.length ?? '—'} 个环境`" :loading="loading">
        <CostDistributionChart :items="environmentDistribution" height="310px" color="violet" :empty-text="summary?.by_environment ? '当前账期没有环境归属费用' : '环境归属数据暂不可用'" aria-label="环境费用构成" />
      </FinOpsPanel>
    </section>

    <FinOpsPanel title="成本流向" kicker="COST FLOW" description="云厂商 → 产品 → 资源类型 → 业务系统；未归属费用单独进入治理节点" :loading="flowLoading">
      <template #meta><span class="flow-state">{{ flowState }}</span></template>
      <CostFlowChart :nodes="flowNodes" :links="flowLinks" height="390px" :loading="flowLoading" />
    </FinOpsPanel>


  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePermission } from '@/composables/usePermission'
import { applicationBindings, systemApplications, systemCosts } from '@/utils/business-links'
import { Refresh } from '@element-plus/icons-vue'
import FinOpsPageHeader from '@/components/finops/FinOpsPageHeader.vue'
import FinOpsFilterBar from '@/components/finops/FinOpsFilterBar.vue'
import FinOpsMetricCard from '@/components/finops/FinOpsMetricCard.vue'
import FinOpsPanel from '@/components/finops/FinOpsPanel.vue'
import CostTrendChart from '@/components/finops/CostTrendChart.vue'
import CostDistributionChart from '@/components/finops/CostDistributionChart.vue'
import AllocationCoverage from '@/components/finops/AllocationCoverage.vue'
import CostFlowChart from '@/components/finops/CostFlowChart.vue'
import { getCostAnalytics, getCostFlow, getExecutiveSummary, listBusinessSystems } from '@/api/finops'
import * as appApi from '@/api/applications'
import type { CostFlowLink, CostFlowNode, CostTrendPoint, FinOpsExecutiveSummary, FinOpsMetricView } from '@/types/finops-dashboard'
import { cloudLabel, money, percent } from '@/utils/finops-format'

interface SelectOption { id:number; name:string; department?:string|null; cost_center_code?:string|null }

const route=useRoute(), router=useRouter()
function routeCycle(){const v=route.query.billing_cycle;return typeof v==='string' && /^\d{4}-(0[1-9]|1[0-2])$/.test(v) ? v : new Date().toISOString().slice(0,7)}
const cycle = ref(routeCycle())
function setCycle(){return router.replace({query:{...route.query,billing_cycle:cycle.value}})}
watch(()=>route.query.billing_cycle,()=>{cycle.value=routeCycle();void load()})
const summary = ref<FinOpsExecutiveSummary | null>(null)
const warningBudgets = computed(() => (summary.value?.budget_alerts ?? []).filter(item=>item.status==='warning' || item.status==='exceeded'))
const trend = ref<CostTrendPoint[]>([])
const loading = ref(false)
const loadError = ref('')
const showFilters = ref(false)
let loadVersion = 0
const observedAt = ref<string | null>(null)
const flowLoading = ref(false)
const flowFailed = ref(false)
const flowNodes = ref<CostFlowNode[]>([])
const flowLinks = ref<CostFlowLink[]>([])
const filters = reactive({ department:'', business_system_id:null as number|null, application_id:null as number|null, environment_id:null as number|null, cost_center_code:'', cloud_type:'' })
const systems = ref<SelectOption[]>([])
const applications = ref<SelectOption[]>([])
const environments = ref<SelectOption[]>([])
const departments = computed(() => [...new Set(systems.value.map(item => item.department).filter(Boolean))] as string[])
const costCenters = computed(() => [...new Set(systems.value.map(item => item.cost_center_code).filter(Boolean))] as string[])
const cloudOptions = [['aliyun','阿里云'],['tencent','腾讯云'],['huawei','华为云'],['baidu','百度智能云'],['volcengine','火山引擎'],['jdcloud','京东云'],['ucloud','UCloud'],['ctyun','天翼云']].map(([value,label]) => ({ value,label }))

const activeFilterCount = computed(() => Object.values(filters).filter(value => value !== '' && value != null).length)
const hasAllocationFilters = computed(() => Object.entries(filters).some(([key,value]) => key !== 'cloud_type' && value !== '' && value != null))
const trendScopeNote = computed(() => hasAllocationFilters.value ? '趋势仅按当前权限与云厂商汇总，不受部门、业务系统、应用、环境和成本中心筛选影响；预算预测已隐藏' : '实际成本按月聚合；预算与预测仅对应当前选中账期')
function resetFilters(){Object.assign(filters,{department:'',business_system_id:null,application_id:null,environment_id:null,cost_center_code:'',cloud_type:''});environments.value=[];void load()}
const metrics = computed<FinOpsMetricView[]>(() => [
  { label:'本月云成本', value:money(summary.value?.total), hint:`${summary.value?.billing_cycle || cycle.value} 标准账单费用`, tone:'primary', featured:true },
  { label:'月末预测', value:money(summary.value?.month_end_forecast), hint:`基于 ${summary.value?.forecast_basis_days ?? '—'} 天真实费用`, tone:'neutral' },
  { label:'预算偏差', value:signedMoney(summary.value?.budget_variance), hint:`当前预算 ${money(summary.value?.budget_total)}`, tone:summary.value?.budget_variance == null ? 'neutral' : Number(summary.value.budget_variance) > 0 ? 'danger' : 'success' },
  { label:'成本环比', value:signedPercent(summary.value?.month_over_month), hint:`对比 ${summary.value?.previous_cycle || '上一账期'}`, tone:Math.abs(Number(summary.value?.month_over_month || 0)) >= 20 ? 'warning' : 'neutral' },
  { label:'优化空间', value:money(summary.value?.estimated_saving), hint:`${summary.value?.overdue_recommendation_count ?? '—'} 项责任逾期`, tone:summary.value?.estimated_saving == null ? 'neutral' : 'success' },
])
const { can } = usePermission()
function openBusinessCost(item: Record<string, unknown>) {
  if (can('finops:cost_read') && item.business_system_id) {
    router.push(systemCosts(Number(item.business_system_id), cycle.value))
  }
}
const businessRanking = computed(() => (summary.value?.top_business_systems || []).map(item => ({ name:item.business_system, business_system_id:item.business_system_id, amount:Number(item.amount || 0) })))
const cloudDistribution = computed(() => (summary.value?.by_cloud || []).map(item => ({ name:cloudLabel(item.cloud_type), amount:Number(item.amount || 0) })))
const environmentDistribution = computed(() => (summary.value?.by_environment || []).map(item => ({ name:item.environment, amount:Number(item.amount || 0) })))
// GROUP BY omits statuses with no rows; a missing result object is not an empty group.
const openRecommendations = computed(() => {
  const counts = summary.value?.recommendations
  return counts == null ? null : Number(counts.open ?? 0) + Number(counts.approved ?? 0)
})
const flowState = computed(() => flowFailed.value ? '成本流加载失败' : flowNodes.value.length ? `${flowNodes.value.length} 个真实成本节点` : '当前筛选无成本流')

function signedMoney(value:unknown){if(value == null || value === '')return '—';const amount=Number(value);return `${amount>0?'+':''}${money(amount)}`}
function signedPercent(value:unknown){if(value == null || value === '')return '—';const amount=Number(value);return `${amount>0?'+':''}${percent(amount)}`}
function dateString(value:Date){return `${value.getFullYear()}-${String(value.getMonth()+1).padStart(2,'0')}-${String(value.getDate()).padStart(2,'0')}`}
function trendRange(){const [year,month]=cycle.value.split('-').map(Number);return {start_date:dateString(new Date(year,month-12,1)),end_date:dateString(new Date(year,month,0)),granularity:'month',amount_basis:'amount',currency:'CNY'}}
function activeFilters(){return Object.fromEntries(Object.entries(filters).filter(([,value]) => value !== '' && value != null))}

async function load(){
  const version=++loadVersion
  loading.value=true
  loadError.value=''
  flowLoading.value=true
  flowFailed.value=false
  try{
    const [summaryResult,trendResult,flowResult]=await Promise.allSettled([
      getExecutiveSummary({billing_cycle:cycle.value,currency:'CNY',...activeFilters()}),
      getCostAnalytics({...trendRange(),...(filters.cloud_type?{cloud_type:[filters.cloud_type]}:{})}),
      getCostFlow({billing_cycle:cycle.value,amount_basis:'amount',currency:'CNY',...activeFilters(),...(filters.cloud_type?{cloud_type:[filters.cloud_type]}:{})}),
    ])
    if(version !== loadVersion)return
    const failed=[summaryResult.status==='rejected'?'成本摘要':'',trendResult.status==='rejected'?'成本趋势':'',flowResult.status==='rejected'?'成本流向':''].filter(Boolean)
    loadError.value=failed.length ? `${failed.join('、')}读取失败，请刷新重试。` : ''
    summary.value=summaryResult.status==='fulfilled' ? summaryResult.value as FinOpsExecutiveSummary : null
    trend.value=trendResult.status==='fulfilled' ? (trendResult.value?.trend || []) as CostTrendPoint[] : []
    if(flowResult.status==='fulfilled'){
      const flow=flowResult.value as {nodes?:CostFlowNode[];links?:CostFlowLink[];observed_at?:string}
      flowNodes.value=flow.nodes||[]
      flowLinks.value=flow.links||[]
    }else{
      flowNodes.value=[]
      flowLinks.value=[]
      flowFailed.value=true
    }
    observedAt.value=summary.value?.observed_at || null
  }finally{if(version===loadVersion){loading.value=false;flowLoading.value=false}}
}
async function changeApplication(){filters.environment_id=null;environments.value=[];if(filters.application_id){const result=await appApi.listApplicationEnvironments(filters.application_id,{page:1,page_size:200});environments.value=result.items||[]}await load()}
async function loadOptions(){const [systemResult,appResult]=await Promise.allSettled([listBusinessSystems(),appApi.listAllApplications()]);if(systemResult.status==='fulfilled')systems.value=systemResult.value||[];if(appResult.status==='fulfilled')applications.value=appResult.value?.items||[]}
onMounted(async()=>{await loadOptions();await load()})
</script>

<style scoped>
.risk-evidence{border-block:1px solid var(--divider);padding:14px 0;overflow-wrap:anywhere}.risk-evidence ul{max-height:18rem;overflow:auto;padding-inline-start:1.5rem}.risk-evidence h3{margin-block:12px 4px}
.finops-cockpit { display:flex; flex-direction:column; gap:14px; min-width:0; color:var(--text-secondary); }.metric-stage { display:grid; grid-template-columns:1.35fr repeat(4,minmax(0,1fr)); gap:10px; }.metric-stage :deep(.finops-metric:first-child){grid-row:span 1}
.governance-signal { position:relative;display:grid; grid-template-columns:auto minmax(280px,1fr) auto auto; align-items:center; gap:22px; padding:19px 21px; overflow:hidden;border:1px solid rgba(57,201,145,.28); background:radial-gradient(circle at 5% 50%,rgba(57,201,145,.13),transparent 21%),linear-gradient(90deg,rgba(57,201,145,.075),transparent 64%),var(--bg-container);box-shadow:inset 3px 0 0 rgba(57,201,145,.55),0 12px 28px rgba(2,8,18,.12) }.governance-signal::after{position:absolute;right:0;top:0;width:88px;height:1px;background:linear-gradient(90deg,transparent,var(--color-success));box-shadow:0 0 10px rgba(57,201,145,.34);content:''}.governance-signal.warning{border-color:rgba(240,180,90,.31);background:radial-gradient(circle at 5% 50%,rgba(240,180,90,.12),transparent 21%),linear-gradient(90deg,rgba(240,180,90,.07),transparent 64%),var(--bg-container);box-shadow:inset 3px 0 0 rgba(240,180,90,.58),0 12px 28px rgba(2,8,18,.12)}.signal-index{display:grid;gap:4px;padding-right:20px;border-right:1px solid var(--divider)}.signal-index span{color:var(--text-secondary);font:700 var(--font-size-caption) var(--font-mono);letter-spacing:.14em}.signal-index strong{color:var(--color-success);font:680 30px var(--font-mono);text-shadow:0 0 16px rgba(57,201,145,.25)}.signal-copy h2{font-size:var(--font-size-panel-title);color:var(--text-primary)}.signal-copy p{max-width:72ch;margin:5px 0 0;color:var(--text-secondary);font-size:var(--font-size-body);line-height:var(--line-height-body)}.signal-facts{display:grid;gap:7px;color:var(--text-secondary);font-size:var(--font-size-caption)}.signal-facts b{margin-left:6px;color:var(--text-primary);font-family:var(--font-mono)}
.overview-grid{display:grid;gap:14px}.primary-grid{grid-template-columns:minmax(0,1.65fr) minmax(320px,.7fr)}.composition-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.governance-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.flow-state{color:var(--text-tertiary)!important;letter-spacing:0!important;font-family:var(--font-sans)!important}
.risk-list{display:grid}.risk-list button{display:grid;grid-template-columns:auto minmax(150px,1fr) auto 68px;align-items:center;gap:10px;min-height:45px;padding:8px 16px;border:0;border-bottom:1px solid var(--divider);background:transparent;color:var(--text-secondary);font:var(--font-size-body) var(--font-sans);text-align:left;cursor:pointer;transition:background var(--motion-fast)}.risk-list button:hover{background:var(--surface-hover)}.risk-list strong{color:var(--text-primary);font-weight:600}.risk-list em{text-align:right;color:var(--text-secondary);font:normal var(--font-size-caption) var(--font-mono)}.risk-dot{width:7px;height:7px;border-radius:50%;background:var(--color-success)}.risk-dot.warning{background:var(--color-warning);box-shadow:0 0 7px rgba(240,180,90,.55)}.risk-dot.exceeded{background:var(--color-danger);box-shadow:0 0 7px rgba(255,102,122,.55)}
.optimization-stage{display:grid;gap:15px;padding:21px}.progress-copy{display:flex;justify-content:space-between;color:var(--text-secondary);font-size:var(--font-size-body)}.progress-copy strong{color:var(--text-primary);font-family:var(--font-mono)}.optimization-stage dl{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;margin:5px 0 0;background:var(--divider)}.optimization-stage dl div{padding:16px;background:linear-gradient(145deg,rgba(255,255,255,.014),transparent),var(--bg-container)}.optimization-stage dt{color:var(--text-tertiary);font-size:var(--font-size-caption)}.optimization-stage dd{margin:7px 0 0;color:var(--text-primary);font:680 21px var(--font-mono)}.optimization-stage dd.success{color:var(--color-success);text-shadow:0 0 12px rgba(57,201,145,.18)}.optimization-stage dd.danger{color:var(--color-danger)}.composed-empty{min-height:250px;display:grid;place-content:center;justify-items:center;gap:7px;color:var(--text-tertiary);font-size:var(--font-size-body)}.composed-empty strong{color:var(--text-primary);font-size:var(--font-size-body-emphasis)}
@media(max-width:1500px){.metric-stage{grid-template-columns:repeat(3,1fr)}.metric-stage :deep(.finops-metric:first-child){grid-column:span 2}.composition-grid{grid-template-columns:repeat(2,1fr)}.composition-grid>:first-child{grid-column:1/-1}}
@media(max-width:1120px){.primary-grid,.governance-grid{grid-template-columns:1fr}.governance-signal{grid-template-columns:auto 1fr}.signal-facts{grid-column:2}.governance-signal>.el-button{grid-column:2;justify-self:start}}
@media(max-width:760px){.metric-stage,.composition-grid{grid-template-columns:1fr}.metric-stage :deep(.finops-metric:first-child),.composition-grid>:first-child{grid-column:auto}.governance-signal{grid-template-columns:1fr}.signal-index{border-right:0;border-bottom:1px solid var(--divider);padding:0 0 10px}.signal-facts,.governance-signal>.el-button{grid-column:auto}.optimization-stage dl{grid-template-columns:repeat(2,1fr)}}

.filter-summary{display:flex;align-items:center;gap:12px;flex-wrap:wrap;color:var(--text-secondary);font-size:13px}.filter-summary+.finops-filter-bar{margin-top:12px}
@media(min-width:1121px){.metric-stage{grid-template-columns:1.35fr repeat(4,minmax(0,1fr))}.metric-stage :deep(.finops-metric:first-child){grid-column:auto}}
@media(max-width:640px){.finops-cockpit{padding:16px 12px}.primary-grid,.composition-grid,.governance-grid{grid-template-columns:minmax(0,1fr)}.risk-list button{grid-template-columns:auto minmax(0,1fr) auto}.risk-list button>span:nth-of-type(2){grid-column:2/-1}.signal-index{min-width:0}}
</style>
