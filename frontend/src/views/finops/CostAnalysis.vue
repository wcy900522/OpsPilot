<template>
  <main class="finops-cockpit cost-analysis ui-workbench">
    <FinOpsPageHeader
      title="费用分析"
      subtitle="按真实账单日期与金额口径分析费用走势、云厂商和产品构成，不使用月均值伪造日费用"
      :observed-at="observedAt"
    >
      <template #actions>
        <el-button :icon="Tickets" @click="$router.push(billingTarget)">{{ anchorDate.slice(0,7) }} 账单明细</el-button>
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
      </template>
      <template #filters>
        <FinOpsFilterBar>
          <el-segmented v-model="granularity" :options="granularityOptions" aria-label="费用聚合粒度" @change="saveQuery" />
          <el-date-picker v-model="anchorDate" type="date" value-format="YYYY-MM-DD" :clearable="false" aria-label="分析锚点日期" @change="saveQuery" />
          <el-select v-model="amountBasis" aria-label="金额口径" @change="saveQuery">
            <el-option label="标准账单金额" value="amount" />
            <el-option label="应付金额" value="payable" />
            <el-option label="实付金额" value="paid" />
            <el-option label="原价金额" value="original" />
          </el-select>
          <el-select v-model="currency" aria-label="币种" @change="saveQuery">
            <el-option label="CNY 人民币" value="CNY" />
            <el-option label="USD 美元" value="USD" />
          </el-select>
          <el-select v-model="cloudTypes" multiple collapse-tags collapse-tags-tooltip clearable placeholder="全部云厂商" aria-label="云厂商" @change="saveQuery">
            <el-option v-for="cloud in cloudOptions" :key="cloud.value" :label="cloud.label" :value="cloud.value" />
          </el-select>
        </FinOpsFilterBar>
      </template>
    </FinOpsPageHeader>
    <QueryFeedback :state="pageQueryState" />

    <section class="period-rail" aria-label="当前分析期间">
      <span>分析期间</span>
      <strong>{{ periodDescription }}</strong>
      <span>金额口径 <b>{{ basisLabel }}</b></span>
      <span>币种 <b>{{ currency }}</b></span>
      <span>最新账单日 <b>{{ analytics?.data_quality?.latest_billing_date || '不可用' }}</b></span>
    </section>

    <section v-if="isDailyUnavailable" class="quality-warning" role="status">
      <el-icon><WarningFilled /></el-icon>
      <div>
        <strong>当前账单没有可验证的日粒度</strong>
        <span>系统不会把月费用平均到每天；请切换月、季或年视图或检查供应商账单日期字段。</span>
      </div>
    </section>

    <section class="metric-stage" aria-label="费用与数据质量指标">
      <FinOpsMetricCard v-for="item in metrics" :key="item.label" v-bind="{...item,value:pageQueryState.display(item.value,'analytics')}" />
    </section>

    <section class="analysis-grid primary-grid">
      <FinOpsPanel
        :title="`${activeGranularityLabel}费用趋势`"
        kicker="COST TRAJECTORY"
        :description="trendDescription"
        :meta="`${analytics?.trend?.length || 0} 个真实周期`"
        :loading="loading"
      >
        <ListEmptyState v-if="pageQueryState.panel('analytics').error" :error="pageQueryState.panel('analytics').error" @retry="load" /><CostTrendChart v-else
          :points="analytics?.trend || []"
          :currency="currency"
          height="360px"
          :loading="loading"
        />
      </FinOpsPanel>
      <FinOpsPanel
        title="云厂商费用构成"
        kicker="CLOUD MIX"
        description="筛选期间内各云厂商标准账单费用排名"
        :meta="`${analytics?.by_cloud?.length || 0} 家云厂商`"
        :loading="loading"
      >
        <ListEmptyState v-if="pageQueryState.panel('analytics').error" :error="pageQueryState.panel('analytics').error" @retry="load" /><CostDistributionChart v-else
          :items="cloudDistribution"
          :currency="currency"
          height="360px"
          color="blue"
          empty-text="当前期间没有云费用"
          aria-label="云厂商费用构成"
        />
      </FinOpsPanel>
    </section>

    <FinOpsPanel
      title="产品费用 Top 20"
      kicker="PRODUCT CONCENTRATION"
      description="识别费用集中度最高的云产品，作为架构优化与采购治理入口"
      :meta="`${analytics?.by_product?.length || 0} 个产品`"
      :loading="loading"
    >
      <ListEmptyState v-if="pageQueryState.panel('analytics').error" :error="pageQueryState.panel('analytics').error" @retry="load" /><CostDistributionChart v-else
        :items="productDistribution"
        :currency="currency"
        height="400px"
        color="violet"
        empty-text="当前期间没有产品费用"
        aria-label="产品费用排名"
      />
    </FinOpsPanel>

    <FinOpsPanel
      title="各云日 / 月 / 季 / 年费用"
      kicker="PROVIDER MATRIX"
      description="保留一张供应商核对矩阵；日费用不可用时显示“—”，不使用月均值替代"
      :meta="`锚点 ${providerMatrix?.anchor_date || anchorDate}`"
      :loading="loading"
    >
      <el-table :data="providerItems" stripe class="provider-table">
        <el-table-column label="云厂商" min-width="160">
          <template #default="{ row }">
            <router-link :to="{path:'/finops/billing',query:{...selectedQuery,cloud_type:row.cloud_type}}" :aria-label="`查看${cloudName(row.cloud_type)} ${anchorDate.slice(0,7)} 账单`">{{ cloudName(row.cloud_type) }}</router-link>
            <small class="provider-code">{{ row.cloud_type }}</small>
          </template>
        </el-table-column>
        <el-table-column label="所选日" min-width="145" align="right">
          <template #default="{ row }"><span :class="{ unavailable: !row.day?.available }">{{ row.day?.available ? formatMoney(row.day?.amount, currency) : '—' }}</span></template>
        </el-table-column>
        <el-table-column label="本月" min-width="155" align="right">
          <template #default="{ row }"><span :class="{ unavailable: !row.month?.available }">{{ row.month?.available ? formatMoney(row.month?.amount, currency) : '—' }}</span></template>
        </el-table-column>
        <el-table-column label="本季度" min-width="145" align="right">
          <template #default="{ row }">{{ row.quarter?.available ? formatMoney(row.quarter.amount, currency) : '—' }}</template>
        </el-table-column>
        <el-table-column label="本年" min-width="165" align="right">
          <template #default="{ row }"><span :class="{ unavailable: !row.year?.available }">{{ row.year?.available ? formatMoney(row.year?.amount, currency) : '—' }}</span></template>
        </el-table-column>
        <el-table-column label="数据状态" min-width="130">
          <template #default="{ row }"><el-tag :type="providerStatusType(row.status)" effect="plain">{{ providerStatusLabel(row.status) }}</el-tag></template>
        </el-table-column>
        <el-table-column label="日期完整度" min-width="125">
          <template #default="{ row }">{{ row.completeness == null ? '不可计算' : `${Number(row.completeness).toFixed(1)}%` }}</template>
        </el-table-column>
        <el-table-column prop="latest_billing_date" label="最新账单日" min-width="145">
          <template #default="{ row }">{{ row.latest_billing_date || '仅月账单/未同步' }}</template>
        </el-table-column>
        <el-table-column prop="line_count" label="账单行" min-width="95" align="right" />
        <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="尚未同步任何云厂商账单" /></template></template>
      </el-table>
    </FinOpsPanel>
  </main>
</template>

<script setup lang="ts">
import { computed, watch, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { localDate, readCostContext } from '@/utils/finops-context'
import { Refresh, Tickets, WarningFilled } from '@element-plus/icons-vue'
import FinOpsPageHeader from '@/components/finops/FinOpsPageHeader.vue'
import FinOpsFilterBar from '@/components/finops/FinOpsFilterBar.vue'
import FinOpsMetricCard from '@/components/finops/FinOpsMetricCard.vue'
import FinOpsPanel from '@/components/finops/FinOpsPanel.vue'
import CostTrendChart from '@/components/finops/CostTrendChart.vue'
import CostDistributionChart from '@/components/finops/CostDistributionChart.vue'
import { getCostAnalytics, getProviderCostMatrix } from '@/api/finops'
import type { CostAnalyticsSummary, FinOpsMetricView, ProviderCostItem, ProviderCostMatrix } from '@/types/finops-dashboard'
import { cloudLabel as cloudName, money as formatMoney, percent } from '@/utils/finops-format'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
const pageQueryState = usePageQuery()


type Granularity = 'day' | 'month' | 'quarter' | 'year'
type AmountBasis = 'amount' | 'payable' | 'paid' | 'original'

const route = useRoute(), router = useRouter()
const anchorDate = ref(localDate())
const granularity = ref<Granularity>('day')
const amountBasis = ref<AmountBasis>('amount')
const currency = ref('CNY')
const cloudTypes = ref<string[]>([])
const selectedQuery = computed(() => ({billing_cycle:anchorDate.value.slice(0,7), anchor_date:anchorDate.value, granularity:granularity.value, amount_basis:amountBasis.value, currency:currency.value, cloud_type:[...cloudTypes.value]}))
const billingTarget = computed(() => ({path:'/finops/billing', query:selectedQuery.value}))
function saveQuery(){return router.replace({path:route.path,query:{...route.query,...selectedQuery.value}})}
const analytics = ref<CostAnalyticsSummary | null>(null)
const providerMatrix = ref<ProviderCostMatrix | null>(null)
const loading = ref(false)

const granularityOptions = [{ label: '日费用', value: 'day' }, { label: '月费用', value: 'month' }, { label: '季费用', value: 'quarter' }, { label: '年费用', value: 'year' }]
const cloudOptions = [['aliyun','阿里云'],['tencent','腾讯云'],['huawei','华为云'],['baidu','百度智能云'],['volcengine','火山引擎'],['jdcloud','京东云'],['ucloud','UCloud'],['ctyun','天翼云']].map(([value,label]) => ({ value, label }))
const activeGranularityLabel = computed(() => ({ day: '每日', month: '每月', quarter: '季度', year: '年度' })[granularity.value])
const basisLabel = computed(() => ({ amount: '标准金额', payable: '应付金额', paid: '实付金额', original: '原价金额' })[amountBasis.value])
const observedAt = computed(() => analytics.value?.observed_at || providerMatrix.value?.observed_at || null)
const isDailyUnavailable = computed(() => analytics.value?.period?.granularity === 'day' && !analytics.value?.data_quality?.daily_available)
const dataQuality = computed(() => analytics.value?.data_quality)
const inclusionRate = computed(() => {
  const source = Number(dataQuality.value?.source_line_count || 0)
  return source ? Number(dataQuality.value?.included_line_count || 0) / source * 100 : 0
})
const metrics = computed<FinOpsMetricView[]>(() => [
  { label: '所选期间合计', value: formatMoney(analytics.value?.total, currency.value), hint: `${periodDescription.value} · ${basisLabel.value}`, tone: 'primary', featured: true },
  { label: '纳入账单', value: Number(dataQuality.value?.included_line_count || 0).toLocaleString('zh-CN'), hint: `来源共 ${Number(dataQuality.value?.source_line_count || 0).toLocaleString('zh-CN')} 条`, tone: 'neutral' },
  { label: '账单纳入率', value: percent(inclusionRate.value), hint: '当前筛选条件下参与计算的账单比例', tone: inclusionRate.value >= 95 ? 'success' : 'warning' },
  { label: '缺少日期', value: Number(dataQuality.value?.undated_line_count || 0).toLocaleString('zh-CN'), hint: '仅影响真实日粒度分析', tone: Number(dataQuality.value?.undated_line_count || 0) ? 'warning' : 'success' },
  { label: '口径回退', value: Number(dataQuality.value?.fallback_basis_line_count || 0).toLocaleString('zh-CN'), hint: `${basisLabel.value}缺失时回退标准金额`, tone: Number(dataQuality.value?.fallback_basis_line_count || 0) ? 'warning' : 'neutral' },
])
const cloudDistribution = computed(() => (analytics.value?.by_cloud || []).map(item => ({ name: cloudName(item.cloud_type), amount: Number(item.amount || 0) })))
const productDistribution = computed(() => (analytics.value?.by_product || []).slice(0, 20).map(item => ({ name: item.product_name || '未分类产品', amount: Number(item.amount || 0) })))
const providerItems = computed<ProviderCostItem[]>(() => {
  const items = providerMatrix.value?.items || []
  return cloudTypes.value.length ? items.filter(item => cloudTypes.value.includes(item.cloud_type)) : items
})
const trendDescription = computed(() => granularity.value === 'day' ? '仅展示具有可验证账单日期的日费用' : '按真实账单事实聚合，不对缺失周期进行费用摊平')

function parseAnchor() { const [year, month, day] = anchorDate.value.split('-').map(Number); return new Date(year, month - 1, day) }
function dateString(value: Date) { return `${value.getFullYear()}-${String(value.getMonth()+1).padStart(2,'0')}-${String(value.getDate()).padStart(2,'0')}` }
function period() {
  const anchor = parseAnchor()
  if (granularity.value === 'day') return { start_date: dateString(new Date(anchor.getFullYear(), anchor.getMonth(), 1)), end_date: dateString(new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0)) }
  if (['month','quarter'].includes(granularity.value)) return { start_date: `${anchor.getFullYear()}-01-01`, end_date: `${anchor.getFullYear()}-12-31` }
  return { start_date: `${anchor.getFullYear() - 4}-01-01`, end_date: `${anchor.getFullYear()}-12-31` }
}
const periodDescription = computed(() => { const value = period(); return `${value.start_date} — ${value.end_date}` })

function providerStatusType(status: string) { return ({ complete: 'success', partial: 'warning', empty: 'info', not_synced: 'info' } as Record<string, 'success' | 'warning' | 'info'>)[status] || 'info' }
function providerStatusLabel(status: string) { return ({ complete: '日粒度可用', partial: '仅部分粒度', empty: '已同步零账单', not_synced: '未同步' } as Record<string, string>)[status] || status }

async function load(){
 const filters:Record<string,string|string[]>={...period(),granularity:granularity.value,amount_basis:amountBasis.value,currency:currency.value}
 if(cloudTypes.value.length)filters.cloud_type=[...cloudTypes.value]
 const matrixFilters={anchor_date:anchorDate.value,amount_basis:amountBasis.value,currency:currency.value}
 loading.value=true
 try{await Promise.allSettled([
  pageQueryState.run('analytics',async current=>{analytics.value=null;const data=await getCostAnalytics(filters);if(current())analytics.value=data as CostAnalyticsSummary}),
  pageQueryState.run('matrix',async current=>{providerMatrix.value=null;const data=await getProviderCostMatrix(matrixFilters);if(current())providerMatrix.value=data as ProviderCostMatrix}),
 ])}finally{loading.value=false}
}

watch(() => route.fullPath, () => {
  if (route.path !== '/finops/cost-analysis') return
  const context = readCostContext(route.query)
  anchorDate.value=context.anchor; granularity.value=context.granularity; amountBasis.value=context.basis; currency.value=context.currency || 'CNY'; cloudTypes.value=context.clouds
  void load()
}, {immediate:true})
</script>

<style scoped>
.finops-cockpit { display:flex; flex-direction:column; gap:14px; min-width:0; color:var(--text-secondary); }
.period-rail { min-height:52px; display:flex; align-items:center; flex-wrap:wrap; gap:9px 25px; padding:12px 18px; border:1px solid var(--border-color); background:linear-gradient(90deg,rgba(57,201,145,.055),transparent 42%),var(--bg-container); box-shadow:inset 3px 0 0 rgba(57,201,145,.46);color:var(--text-secondary); font-size:var(--font-size-caption); }
.period-rail > span:first-child { color:var(--color-success); font:700 var(--font-size-caption) var(--font-mono); letter-spacing:.12em; text-shadow:0 0 12px rgba(57,201,145,.24);}
.period-rail strong,.period-rail b { color:var(--text-primary); font-family:var(--font-mono); font-weight:600; }
.quality-warning { display:flex; align-items:center; gap:14px; padding:16px 18px; border:1px solid color-mix(in srgb,var(--color-warning) 38%,transparent); background:linear-gradient(90deg,color-mix(in srgb,var(--color-warning) 10%,var(--bg-container)),var(--bg-container)); box-shadow:inset 3px 0 0 color-mix(in srgb,var(--color-warning) 64%,transparent);color:var(--color-warning); }
.quality-warning > div { display:grid; gap:3px; }.quality-warning strong{font-size:var(--font-size-body-emphasis)}.quality-warning span { color:var(--text-secondary); font-size:var(--font-size-body); }
.metric-stage { display:grid; grid-template-columns:1.35fr repeat(4,minmax(0,1fr)); gap:10px; }
.analysis-grid { display:grid; gap:14px; }.primary-grid { grid-template-columns:minmax(0,1.55fr) minmax(360px,.75fr); }
.provider-table { width:100%; }.provider-table :deep(.el-table__header-wrapper) { --el-table-header-bg-color:var(--bg-container-strong); }.provider-table :deep(.cell) { font-size:var(--font-size-body);line-height:1.55 }.provider-table :deep(.el-table__row){height:54px}
.provider-code { display:block; margin-top:3px; color:var(--text-tertiary); font:var(--font-size-caption) var(--font-mono); }.unavailable { color:var(--text-disabled); }
@media(max-width:1500px){.metric-stage{grid-template-columns:repeat(3,1fr)}.metric-stage :deep(.finops-metric:first-child){grid-column:span 2}}
@media(max-width:1120px){.primary-grid{grid-template-columns:1fr}}
@media(max-width:760px){.metric-stage{grid-template-columns:1fr}.metric-stage :deep(.finops-metric:first-child){grid-column:auto}.period-rail{align-items:flex-start;flex-direction:column;gap:5px}}
</style>
