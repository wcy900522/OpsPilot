<template>
  <section class="cost-analysis">
    <PageHeader
      title="费用分析"
      description="统一查看日、月、年费用趋势与各云费用，金额只来自 FinOps 标准账单明细"
      icon="TrendCharts"
      accent="#37d39a"
    >
      <template #actions>
        <el-button :icon="Tickets" @click="$router.push('/finops/billing')">账单明细</el-button>
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
      </template>
    </PageHeader>

    <section class="analysis-toolbar" aria-label="费用分析筛选">
      <el-segmented v-model="granularity" :options="granularityOptions" @change="load" />
      <el-date-picker v-model="anchorDate" type="date" value-format="YYYY-MM-DD" :clearable="false" @change="load" />
      <el-select v-model="amountBasis" class="basis-select" @change="load">
        <el-option label="标准账单金额" value="amount" />
        <el-option label="应付金额" value="payable" />
        <el-option label="实付金额" value="paid" />
        <el-option label="原价金额" value="original" />
      </el-select>
      <el-select v-model="currency" class="currency-select" @change="load">
        <el-option label="CNY 人民币" value="CNY" />
        <el-option label="USD 美元" value="USD" />
      </el-select>
      <el-select v-model="cloudTypes" class="cloud-select" multiple collapse-tags clearable placeholder="全部云厂商" @change="load">
        <el-option v-for="cloud in cloudOptions" :key="cloud.value" :label="cloud.label" :value="cloud.value" />
      </el-select>
      <span class="period-copy">{{ periodDescription }}</span>
    </section>

    <div v-if="analytics?.period?.granularity === 'day' && analytics && !analytics.data_quality?.daily_available" class="quality-warning">
      <el-icon><WarningFilled /></el-icon>
      <div><strong>当前账单没有可验证的日粒度</strong><span>系统不会把月费用平均到每天；请切换月/年视图或检查供应商账单字段。</span></div>
    </div>

    <section v-loading="loading && !analytics" class="summary-stage">
      <article class="total-block">
        <span class="eyebrow">{{ activeGranularityLabel }} TOTAL</span>
        <strong>{{ money(analytics?.total) }}</strong>
        <p>{{ analytics?.period?.start || '—' }} 至 {{ analytics?.period?.end || '—' }}</p>
        <div class="total-meta">
          <span>金额口径 <b>{{ basisLabel }}</b></span>
          <span>币种 <b>{{ currency }}</b></span>
          <span>最新账单日 <b>{{ analytics?.data_quality?.latest_billing_date || '不可用' }}</b></span>
        </div>
      </article>
      <div class="quality-rail">
        <div><span>纳入账单</span><strong>{{ analytics?.data_quality?.included_line_count || 0 }}</strong><small>共 {{ analytics?.data_quality?.source_line_count || 0 }} 条</small></div>
        <div><span>缺少日期</span><strong>{{ analytics?.data_quality?.undated_line_count || 0 }}</strong><small>只影响日粒度</small></div>
        <div><span>缺少金额口径</span><strong>{{ analytics?.data_quality?.missing_basis_line_count || 0 }}</strong><small>{{ basisLabel }}</small></div>
        <div><span>口径回退</span><strong>{{ analytics?.data_quality?.fallback_basis_line_count || 0 }}</strong><small>应付缺失时回退标准金额</small></div>
      </div>
    </section>

    <section class="analysis-grid">
      <article class="trend-panel">
        <header class="panel-head"><div><span class="eyebrow">TREND</span><h3>{{ activeGranularityLabel }}费用趋势</h3></div><span>{{ analytics?.trend?.length || 0 }} 个周期</span></header>
        <BaseChart v-if="analytics?.trend?.length" :option="trendOption" height="360px" />
        <el-empty v-else :description="granularity === 'day' ? '没有真实日账单数据' : '当前期间没有费用数据'" :image-size="68" />
      </article>
      <article class="composition-panel">
        <header class="panel-head"><div><span class="eyebrow">CLOUD MIX</span><h3>云厂商费用构成</h3></div><span>{{ analytics?.by_cloud?.length || 0 }} 家</span></header>
        <div v-if="analytics?.by_cloud?.length" class="cloud-composition">
          <div v-for="item in analytics.by_cloud" :key="item.cloud_type">
            <span>{{ cloudLabel(item.cloud_type) }}</span>
            <div><i :style="{ width: `${Math.max(item.share || 0, 2)}%` }" /></div>
            <strong>{{ money(item.amount) }}</strong><small>{{ Number(item.share || 0).toFixed(1) }}%</small>
          </div>
        </div>
        <el-empty v-else description="当前期间没有云费用" :image-size="62" />
      </article>
    </section>

    <section class="provider-panel">
      <header class="panel-head">
        <div><span class="eyebrow">PROVIDER MATRIX</span><h3>各云日 / 月 / 年费用</h3><p>日费用不可用时显示“—”，不使用月均值代替。</p></div>
        <span>锚点 {{ providerMatrix?.anchor_date || anchorDate }}</span>
      </header>
      <el-table :data="providerMatrix?.items || []" stripe>
        <el-table-column label="云厂商" min-width="150"><template #default="{ row }"><strong>{{ cloudLabel(row.cloud_type) }}</strong><small class="provider-code">{{ row.cloud_type }}</small></template></el-table-column>
        <el-table-column label="所选日" width="160" align="right"><template #default="{ row }"><span :class="{ unavailable: !row.day?.available }">{{ row.day?.available ? money(row.day?.amount) : '—' }}</span></template></el-table-column>
        <el-table-column label="本月" width="170" align="right"><template #default="{ row }"><span :class="{ unavailable: !row.month?.available }">{{ row.month?.available ? money(row.month?.amount) : '—' }}</span></template></el-table-column>
        <el-table-column label="本年" width="180" align="right"><template #default="{ row }"><span :class="{ unavailable: !row.year?.available }">{{ row.year?.available ? money(row.year?.amount) : '—' }}</span></template></el-table-column>
        <el-table-column label="数据状态" width="125"><template #default="{ row }"><el-tag :type="providerStatusType(row.status)" effect="plain">{{ providerStatusLabel(row.status) }}</el-tag></template></el-table-column>
        <el-table-column label="日期完整度" width="130"><template #default="{ row }">{{ row.completeness == null ? '不可计算' : `${Number(row.completeness).toFixed(1)}%` }}</template></el-table-column>
        <el-table-column prop="latest_billing_date" label="最新账单日" width="135"><template #default="{ row }">{{ row.latest_billing_date || '仅月账单/未同步' }}</template></el-table-column>
        <el-table-column prop="line_count" label="账单行" width="95" align="right" />
        <template #empty><el-empty description="尚未同步任何云厂商账单" /></template>
      </el-table>
    </section>

    <section class="product-panel">
      <header class="panel-head"><div><span class="eyebrow">PRODUCTS</span><h3>产品费用 Top 20</h3></div></header>
      <el-table :data="analytics?.by_product || []" size="small" max-height="430">
        <el-table-column prop="product_name" label="产品" min-width="220" />
        <el-table-column label="费用" width="180" align="right"><template #default="{ row }"><strong>{{ money(row.amount) }}</strong></template></el-table-column>
        <template #empty><el-empty description="当前期间没有产品费用" :image-size="58" /></template>
      </el-table>
    </section>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Refresh, Tickets, WarningFilled } from '@element-plus/icons-vue'
import BaseChart from '@/components/BaseChart.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { chartTheme, cloudLabel } from '@/constants'
import { getCostAnalytics, getProviderCostMatrix } from '@/api/finops'

const today = new Date()
const anchorDate = ref(today.toISOString().slice(0, 10))
const granularity = ref('day')
const amountBasis = ref('amount')
const currency = ref('CNY')
const cloudTypes = ref([])
const analytics = ref(null)
const providerMatrix = ref(null)
const loading = ref(false)

const granularityOptions = [{ label: '日费用', value: 'day' }, { label: '月费用', value: 'month' }, { label: '年费用', value: 'year' }]
const cloudOptions = [['aliyun','阿里云'],['tencent','腾讯云'],['huawei','华为云'],['baidu','百度智能云'],['volcengine','火山引擎'],['jdcloud','京东云'],['ucloud','UCloud'],['ctyun','天翼云']].map(([value,label]) => ({ value, label }))
const activeGranularityLabel = computed(() => ({ day: '每日', month: '每月', year: '年度' })[granularity.value])
const basisLabel = computed(() => ({ amount: '标准金额', payable: '应付金额', paid: '实付金额', original: '原价金额' })[amountBasis.value])

function parseAnchor() { const [year, month, day] = anchorDate.value.split('-').map(Number); return new Date(year, month - 1, day) }
function dateString(value) { return `${value.getFullYear()}-${String(value.getMonth()+1).padStart(2,'0')}-${String(value.getDate()).padStart(2,'0')}` }
function period() {
  const anchor = parseAnchor()
  if (granularity.value === 'day') return { start_date: dateString(new Date(anchor.getFullYear(), anchor.getMonth(), 1)), end_date: dateString(new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0)) }
  if (granularity.value === 'month') return { start_date: `${anchor.getFullYear()}-01-01`, end_date: `${anchor.getFullYear()}-12-31` }
  return { start_date: `${anchor.getFullYear() - 4}-01-01`, end_date: `${anchor.getFullYear()}-12-31` }
}
const periodDescription = computed(() => { const value = period(); return `${value.start_date} — ${value.end_date}` })
const money = (value) => value == null ? '—' : `${currency.value === 'CNY' ? '¥' : `${currency.value} `}${Number(value).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})}`

const trendOption = computed(() => ({
  backgroundColor: 'transparent',
  tooltip: { trigger: 'axis', backgroundColor: '#101620', borderColor: 'rgba(202,216,236,.16)', textStyle: { color: '#f3f6fa' } },
  grid: { top: 28, right: 24, bottom: 28, left: 18, containLabel: true },
  xAxis: { type: 'category', data: (analytics.value?.trend || []).map(item => item.bucket), axisLine: chartTheme.axisLine, axisLabel: { ...chartTheme.axisLabel, hideOverlap: true } },
  yAxis: { type: 'value', axisLabel: { ...chartTheme.axisLabel, formatter: value => value >= 10000 ? `${(value/10000).toFixed(1)}w` : value }, splitLine: chartTheme.splitLine },
  series: [{ type: 'bar', data: (analytics.value?.trend || []).map(item => item.amount), barMaxWidth: 26, itemStyle: { color: '#37d39a', borderRadius: [3,3,0,0] }, emphasis: { itemStyle: { color: '#5ee0b1' } } }],
}))

function providerStatusType(status) { return ({ complete: 'success', partial: 'warning', not_synced: 'info' })[status] || 'info' }
function providerStatusLabel(status) { return ({ complete: '日粒度可用', partial: '仅部分粒度', not_synced: '未同步' })[status] || status }

async function load() {
  loading.value = true
  try {
    const range = period()
    const filters = { ...range, granularity: granularity.value, amount_basis: amountBasis.value, currency: currency.value }
    if (cloudTypes.value.length) filters.cloud_type = cloudTypes.value
    const [summary, matrix] = await Promise.allSettled([
      getCostAnalytics(filters),
      getProviderCostMatrix({ anchor_date: anchorDate.value, amount_basis: amountBasis.value, currency: currency.value }),
    ])
    analytics.value = summary.status === 'fulfilled' ? summary.value : null
    providerMatrix.value = matrix.status === 'fulfilled' ? matrix.value : null
  } finally { loading.value = false }
}

onMounted(load)
</script>

<style scoped>
.cost-analysis { display:flex; flex-direction:column; gap:16px; min-width:0; }
.eyebrow { color:#37d39a; font:650 10px var(--font-mono); letter-spacing:.14em; }
.analysis-toolbar { display:grid; grid-template-columns:auto 160px 170px 130px minmax(220px,1fr) auto; align-items:center; gap:10px; padding:12px 14px; border:1px solid var(--border-color); background:var(--bg-container); }.period-copy { justify-self:end; color:var(--text-tertiary); font:10px var(--font-mono); }
.quality-warning { display:flex; align-items:center; gap:12px; padding:13px 15px; border:1px solid color-mix(in srgb,var(--color-warning) 35%,transparent); background:color-mix(in srgb,var(--color-warning) 7%,var(--bg-container)); color:var(--color-warning); }.quality-warning > div { display:grid; gap:3px; }.quality-warning span { color:var(--text-secondary); font-size:12px; }
.summary-stage { display:grid; grid-template-columns:minmax(340px,.9fr) minmax(560px,1.4fr); border:1px solid var(--border-color); background:var(--bg-container); }.total-block { padding:25px 27px; border-right:1px solid var(--divider); background:radial-gradient(circle at 92% 12%,rgba(55,211,154,.11),transparent 38%); }.total-block > strong { display:block; margin:10px 0 6px; color:var(--text-primary); font:650 clamp(32px,4vw,50px) var(--font-mono); letter-spacing:-.04em; }.total-block > p { margin:0; color:var(--text-tertiary); font:11px var(--font-mono); }.total-meta { display:flex; flex-wrap:wrap; gap:8px 20px; margin-top:25px; color:var(--text-tertiary); font-size:11px; }.total-meta b { margin-left:4px; color:var(--text-secondary); font-weight:600; }
.quality-rail { display:grid; grid-template-columns:repeat(4,1fr); background:var(--divider); gap:1px; }.quality-rail > div { display:flex; flex-direction:column; justify-content:center; gap:7px; padding:18px; background:var(--bg-container); }.quality-rail span,.quality-rail small { color:var(--text-tertiary); font-size:10px; }.quality-rail strong { color:var(--text-primary); font:650 26px var(--font-mono); }
.analysis-grid { display:grid; grid-template-columns:minmax(0,1.5fr) minmax(330px,.7fr); gap:16px; }.trend-panel,.composition-panel,.provider-panel,.product-panel { border:1px solid var(--border-color); background:var(--bg-container); }.panel-head { display:flex; align-items:flex-end; justify-content:space-between; gap:16px; padding:17px 18px 13px; border-bottom:1px solid var(--divider); }.panel-head h3 { margin:4px 0 0; font-size:16px; }.panel-head p { margin:5px 0 0; color:var(--text-tertiary); font-size:11px; }.panel-head > span { color:var(--text-tertiary); font:10px var(--font-mono); }
.cloud-composition { display:grid; padding:14px 17px; gap:14px; }.cloud-composition > div { display:grid; grid-template-columns:90px 1fr 110px 44px; align-items:center; gap:9px; color:var(--text-secondary); font-size:11px; }.cloud-composition > div > div { height:7px; background:var(--surface-hover); overflow:hidden; }.cloud-composition i { display:block; height:100%; background:#37d39a; }.cloud-composition strong { text-align:right; color:var(--text-primary); font:600 11px var(--font-mono); }.cloud-composition small { color:var(--text-tertiary); text-align:right; }
.provider-panel :deep(.el-table) { --el-table-header-bg-color:var(--bg-container-strong); }.provider-code { display:block; margin-top:3px; color:var(--text-tertiary); font:9px var(--font-mono); }.unavailable { color:var(--text-disabled); }.product-panel strong { font-family:var(--font-mono); }
@media(max-width:1200px){.analysis-toolbar{grid-template-columns:repeat(3,minmax(0,1fr))}.period-copy{justify-self:start}.summary-stage,.analysis-grid{grid-template-columns:1fr}.total-block{border-right:0;border-bottom:1px solid var(--divider)}}
@media(max-width:760px){.analysis-toolbar{grid-template-columns:1fr}.quality-rail{grid-template-columns:repeat(2,1fr)}.cloud-composition>div{grid-template-columns:80px 1fr 100px}.cloud-composition small{display:none}}
</style>
