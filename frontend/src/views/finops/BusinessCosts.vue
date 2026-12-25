<template>
  <main class="finops-cockpit business-costs ui-workbench">
    <FinOpsPageHeader
      title="业务系统成本"
      subtitle="按业务系统核对费用，展开应用查看资源明细和归属。"
      :observed-at="pageQueryState.panel('load').hasData ? observedAt : null"
    >
      <template #actions>
        <el-date-picker :model-value="cycle" type="month" value-format="YYYY-MM" :clearable="false" aria-label="选择成本账期" @change="changeCycle" />
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
        <el-button v-if="can('finops:cost_sync')" type="primary" :icon="Download" :loading="syncing" @click="sync">同步资源账单</el-button>
      </template>
    </FinOpsPageHeader>
    <QueryFeedback :state="pageQueryState" />

    <section class="metric-stage" aria-label="成本归属指标">
      <FinOpsMetricCard v-for="item in metrics" :key="item.label" v-bind="{...item,value:pageQueryState.display(item.value,'load')}" />
    </section>

    <section class="ownership-signal" :class="{ warning: Number(data.unallocated || 0) > 0 }">
      <span class="signal-code">OWNERSHIP</span>
      <div>
        <h2>{{ pageQueryState.panel('load').error ? '费用归属读取失败' : !pageQueryState.panel('load').hasData ? '等待费用归属结果' : ownershipTitle }}</h2>
        <p>先按已确认的资源归属分摊，剩余金额再按规则分配。仍未分配的金额计入待归属成本。</p>
      </div>
      <dl>
        <div><dt>业务系统</dt><dd>{{ pageQueryState.display(formatMoney(data.business_allocated),'load') }}</dd></div>
        <div><dt>平台费用</dt><dd>{{ pageQueryState.display(formatMoney(data.platform),'load') }}</dd></div>
        <div><dt>待归属</dt><dd>{{ pageQueryState.display(formatMoney(data.unallocated),'load') }}</dd></div>
      </dl>
    </section>

    <section class="cost-grid">
      <FinOpsPanel
        title="业务系统成本排名"
        kicker="BUSINESS RANK"
        description="点击业务系统进入应用、环境与资源费用下钻"
        :meta="`${pageQueryState.display(activeSystems.length,'load')} 个有费用系统`"
        :loading="loading"
      >
        <ListEmptyState v-if="pageQueryState.panel('load').error" :error="pageQueryState.panel('load').error" @retry="load" /><CostDistributionChart v-else
          :items="businessRanking"
          height="390px"
          color="green"
          :loading="loading"
          empty-text="暂无业务系统成本，请先配置资源归属或分摊规则"
          aria-label="业务系统成本排名"
          @item-click="openSystemByChart"
        />
      </FinOpsPanel>

      <FinOpsPanel
        title="分摊覆盖结构"
        kicker="ALLOCATION COVERAGE"
        description="已归属包含业务系统与平台费用；待归属成本需要补充资源绑定或分摊规则"
        :meta="`${pageQueryState.display(data.total ? formatPercent(data.allocation_coverage) : '—','load')} 已归属`"
        :loading="loading"
      >
        <ListEmptyState v-if="pageQueryState.panel('load').error" :error="pageQueryState.panel('load').error" @retry="load" /><AllocationCoverage v-else
          :allocated="Number(data.allocated || 0)"
          :unallocated="Number(data.unallocated || 0)"
          height="390px"
          :loading="loading"
        />
      </FinOpsPanel>
    </section>

    <FinOpsPanel
      title="待匹配资源账单"
      kicker="GOVERNANCE QUEUE"
      description="这些账单尚未匹配云资源，部分费用可能已按规则分摊。点击资源标识核对库存，匹配后到应用确认归属。"
      :meta="`${pageQueryState.display(unmatched.total,'loadUnmatched')} 条待处理`"
      :loading="unmatchedLoading"
    >
      <template #actions>
        <el-button v-if="can('app:read')" link type="primary" @click="router.push({ name: 'Applications' })">管理应用归属</el-button>
        <el-button link :loading="unmatchedLoading" @click="loadUnmatched">刷新队列</el-button>
      </template>
      <el-table :data="unmatched.items" stripe class="governance-table" max-height="430">
        <el-table-column label="资源标识" min-width="210" show-overflow-tooltip>
          <template #default="{ row }"><el-button v-if="row.resource_identifier && can('cloud_resource:view')" link type="primary"
            :title="'查找云资源 ' + row.resource_identifier"
            @click="router.push({ name: 'CloudResources', query: { keyword: row.resource_identifier, cloud_type: row.cloud_type, account_id: row.account_id } })">{{ row.resource_identifier }}</el-button>
            <strong v-else>{{ row.resource_identifier || '供应商未提供' }}</strong><small>{{ row.region || '地域未知' }}</small></template>
        </el-table-column>
        <el-table-column prop="product_name" label="产品" min-width="160" show-overflow-tooltip />
        <el-table-column label="云厂商" min-width="125"><template #default="{ row }">{{ cloudName(row.cloud_type) }}</template></el-table-column>
        <el-table-column prop="billing_date" label="账单日" min-width="125"><template #default="{ row }">{{ row.billing_date || '仅月粒度' }}</template></el-table-column>
        <el-table-column prop="billing_status" label="账单状态" min-width="110"><template #default="{ row }">{{ row.billing_status || '未标注' }}</template></el-table-column>
        <el-table-column label="账单金额" min-width="145" align="right"><template #default="{ row }"><strong class="money warning">{{ formatMoney(row.amount, row.currency) }}</strong></template></el-table-column>
        <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="当前账期没有待匹配资源账单" :image-size="64" /></template></template>
      </el-table>
    </FinOpsPanel>

    <el-drawer :model-value="!!selectedId" size="min(780px, 100vw)" @update:model-value="closeSystem" class="cost-detail-drawer" destroy-on-close>
      <template #header>
        <div class="drawer-heading"><span>BUSINESS COST DRILLDOWN</span><h2>{{ systemDetail.business_system || '业务成本下钻' }}</h2><p>{{ systemDetail.department || '未设置部门' }} · {{ systemDetail.billing_cycle || cycle }}</p></div>
      </template>
      <QueryFeedback :state="pageQueryState.panel('openSystem')" /><div v-loading="detailLoading" class="drawer-content">
        <template v-if="pageQueryState.panel('openSystem').hasData && selectedId">
        <section class="detail-metrics">
          <div><span>启用应用资源成本</span><strong>{{ formatMoney(systemDetail.total) }}</strong></div>
          <div><span>启用应用</span><strong>{{ systemDetail.applications?.length || 0 }}</strong></div>
          <div><span>成本中心</span><strong class="text-value">{{ systemDetail.cost_center_code || '未设置' }}</strong></div>
        </section>
        <div class="detail-actions">
          <el-button v-if="can('app:read')" @click="router.push(systemApplications(selectedId))">管理应用</el-button>
          <el-button v-if="can('app:read') && can('finops:governance_manage') && can('finops:budget_manage')" @click="router.push(systemBudget(selectedId, cycle))">新增预算</el-button>
        </div>
        <el-empty v-if="!systemDetail.applications.length" description="该系统暂无启用的应用" :image-size="64" />
        <el-collapse accordion class="application-costs">
          <el-collapse-item v-for="app in systemDetail.applications || []" :key="app.application_id">
            <template #title><div class="application-title"><span>{{ app.application }}</span><em>{{ app.criticality || '未定级' }}</em><strong>{{ formatMoney(app.total) }}</strong></div></template>
            <el-button v-if="can('app:read')" link type="primary" @click="router.push(applicationBindings(app.application_id, cycle))">查看资源归属</el-button>
            <el-table :data="app.items" size="small" max-height="360">
              <el-table-column prop="environment" label="环境" min-width="110" />
              <el-table-column prop="resource_name" label="资源" min-width="180" show-overflow-tooltip />
              <el-table-column prop="product_name" label="产品" min-width="130" show-overflow-tooltip />
              <el-table-column label="分摊金额" min-width="130" align="right"><template #default="{ row }"><span class="money">{{ formatMoney(row.amount, row.currency) }}</span></template></el-table-column>
              <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂无资源账单" :image-size="54" /></template></template>
            </el-table>
          </el-collapse-item>
        </el-collapse>
        </template>
      </div>
    </el-drawer>
  </main>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePermission } from '@/composables/usePermission'
import { readCostContext } from '@/utils/finops-context'
import { applicationBindings, systemApplications, systemBudget, systemCosts, systemId } from '@/utils/business-links'
import { ElMessage } from 'element-plus'
import { Download, Refresh } from '@element-plus/icons-vue'
import FinOpsPageHeader from '@/components/finops/FinOpsPageHeader.vue'
import FinOpsMetricCard from '@/components/finops/FinOpsMetricCard.vue'
import FinOpsPanel from '@/components/finops/FinOpsPanel.vue'
import CostDistributionChart from '@/components/finops/CostDistributionChart.vue'
import AllocationCoverage from '@/components/finops/AllocationCoverage.vue'
import { getBusinessCosts, getBusinessSystemCosts, listCostLineItems, syncCostLineItems } from '@/api/finops'
import type { BusinessCostSummary, BusinessSystemCostDetail, CostLineItem, FinOpsMetricView } from '@/types/finops-dashboard'
import { cloudLabel as cloudName, money as formatMoney, percent as formatPercent } from '@/utils/finops-format'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
const pageQueryState = usePageQuery()


interface UnmatchedResult { total:number; items:CostLineItem[] }
interface BusinessChartItem { name:string; amount:number; business_system_id:number; [key:string]:unknown }

const route = useRoute()
const router = useRouter()
const { can } = usePermission()
const cycle = computed(() => readCostContext(route.query).cycle)
const selectedId = computed(() => systemId(route.query.business_system_id))

function changeCycle(value: string) {
  router.replace({ query: { ...route.query, billing_cycle: value } })
}
function closeSystem() {
  router.replace({ query: { ...route.query, business_system_id: undefined } })
}
const loading = ref(false)
const syncing = ref(false)
const unmatchedLoading = ref(false)
const detailLoading = ref(false)
const observedAt = ref<string | null>(null)
const data = reactive<BusinessCostSummary>({ billing_cycle:'', total:0, allocated:0, business_allocated:0, platform:0, unallocated:0, allocation_coverage:0, resource_billed:0, product_billed:0, direct_resource_allocated:0, resource_line_count:0, items:[] })
const unmatched = reactive<UnmatchedResult>({ total:0, items:[] })
const systemDetail = reactive<BusinessSystemCostDetail>({ applications:[] })

const activeSystems = computed(() => data.items.filter(item => Number(item.amount || 0) > 0))
const businessRanking = computed<BusinessChartItem[]>(() => activeSystems.value.map(item => ({ name:item.business_system, amount:Number(item.amount || 0), business_system_id:item.business_system_id })))
const ownershipTitle = computed(() => Number(data.total || 0) === 0 ? '当前账期暂无已读取费用' : Number(data.unallocated || 0) > 0 ? `${formatMoney(data.unallocated)} 成本等待责任归属` : '当前账期成本已完成责任归属')
const metrics = computed<FinOpsMetricView[]>(() => [
  { label:'已分摊成本', value:formatMoney(data.allocated), hint:`${cycle.value} 业务系统与平台已归属费用`, tone:'primary', featured:true },
  { label:'待归属成本', value:formatMoney(data.unallocated), hint:'资源绑定及规则分摊后的剩余金额', tone:Number(data.unallocated || 0) ? 'warning' : 'success' },
  { label:'分摊覆盖率', value:data.total ? formatPercent(data.allocation_coverage) : '—', hint:'已归属费用占当前账期总成本', tone:Number(data.allocation_coverage || 0) >= 95 ? 'success' : 'warning' },
  { label:'资源级账单', value:formatMoney(data.resource_billed), hint:`${data.resource_line_count || 0} 条可追溯资源明细`, tone:'neutral' },
])

async function loadUnmatched() {
  return pageQueryState.run("loadUnmatched", async (_isCurrentQuery) => {

  unmatched.items=[];unmatched.total=0
  unmatchedLoading.value = true
  try {
    const result = await listCostLineItems({ billing_cycle:cycle.value, unmatched_only:true, limit:100 })
 if (!_isCurrentQuery()) return;

    unmatched.total = Number(result.total || 0)
    unmatched.items = result.items || []
  } finally { unmatchedLoading.value = false }

  })
}
async function load() {
  return pageQueryState.run("load", async (_isCurrentQuery) => {

  data.items=[]
  loading.value = true
  try {
    const [costResult] = await Promise.all([getBusinessCosts({ billing_cycle:cycle.value }), loadUnmatched()])
 if (!_isCurrentQuery()) return;

    if(!costResult || costResult.total==null)throw new Error('Missing business cost total')
    Object.assign(data, costResult)
    observedAt.value = new Date().toISOString()
  } finally { loading.value = false }

  })
}
async function sync() {
  syncing.value = true
  try {
    const result = await syncCostLineItems({ billing_cycle:cycle.value })
    ElMessage.success(result.created ? '资源账单同步任务已入队' : '已有相同账期任务正在执行')
    window.setTimeout(load, 800)
  } finally { syncing.value = false }
}
async function openSystem(id: number){
 return pageQueryState.run('openSystem',async current=>{
  detailLoading.value=true
  Object.assign(systemDetail,{business_system:'',department:'',applications:[]})
  try{const result=await getBusinessSystemCosts(id,{billing_cycle:cycle.value});if(current())Object.assign(systemDetail,result)}finally{if(current())detailLoading.value=false}
 })
}
function openSystemByChart(item:{[key:string]:unknown}) { if (item.business_system_id) router.replace(systemCosts(Number(item.business_system_id), cycle.value)) }

watch(cycle, () => {
  if (route.name === 'FinOpsBusinessCosts') load()
}, { immediate: true })
watch([selectedId, cycle], ([id]) => {
  if (route.name === 'FinOpsBusinessCosts' && id) openSystem(id)
  else pageQueryState.clear('openSystem')
}, { immediate: true })
</script>

<style scoped>
.detail-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.detail-actions .el-button { margin: 0; }

.finops-cockpit { display:flex; flex-direction:column; gap:14px; min-width:0; color:var(--text-secondary); }
.metric-stage { display:grid; grid-template-columns:1.35fr repeat(3,minmax(0,1fr)); gap:10px; }
.ownership-signal { position:relative;display:grid; grid-template-columns:auto minmax(300px,1fr) minmax(420px,.8fr); align-items:center; gap:22px; padding:19px 21px; overflow:hidden;border:1px solid rgba(57,201,145,.28); background:radial-gradient(circle at 5% 50%,rgba(57,201,145,.13),transparent 20%),linear-gradient(90deg,rgba(57,201,145,.075),transparent 64%),var(--bg-container); box-shadow:inset 3px 0 0 rgba(57,201,145,.55),0 12px 28px rgba(2,8,18,.12);}
.ownership-signal::after{position:absolute;top:0;right:0;width:92px;height:1px;background:linear-gradient(90deg,transparent,var(--color-success));box-shadow:0 0 10px rgba(57,201,145,.34);content:''}.ownership-signal.warning { border-color:rgba(240,180,90,.32); background:radial-gradient(circle at 5% 50%,rgba(240,180,90,.12),transparent 20%),linear-gradient(90deg,rgba(240,180,90,.07),transparent 64%),var(--bg-container);box-shadow:inset 3px 0 0 rgba(240,180,90,.58),0 12px 28px rgba(2,8,18,.12) }
.signal-code { color:var(--color-success); font:650 var(--font-size-caption) var(--font-mono); letter-spacing:.12em; writing-mode:vertical-rl; }.ownership-signal.warning .signal-code{color:var(--color-warning)}
.ownership-signal h2{margin:0;color:var(--text-primary);font-size:var(--font-size-panel-title)}.ownership-signal p{max-width:72ch;margin:5px 0 0;color:var(--text-tertiary);font-size:var(--font-size-body);line-height:var(--line-height-body)}
.ownership-signal dl{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;margin:0;background:var(--divider)}.ownership-signal dl div{padding:13px 15px;background:linear-gradient(145deg,rgba(255,255,255,.014),transparent),var(--bg-container)}.ownership-signal dt{color:var(--text-tertiary);font-size:var(--font-size-caption)}.ownership-signal dd{margin:7px 0 0;color:var(--text-primary);font:680 18px var(--font-mono)}
.cost-grid{display:grid;grid-template-columns:minmax(0,1.45fr) minmax(360px,.7fr);gap:14px}.governance-table{width:100%}.governance-table :deep(.cell){font-size:var(--font-size-body);line-height:1.55}.governance-table :deep(.el-table__row){height:54px}.governance-table strong{display:block;color:var(--text-primary)}.governance-table small{display:block;margin-top:4px;color:var(--text-tertiary);font-size:var(--font-size-caption)}.money{color:var(--text-primary);font-family:var(--font-mono);font-variant-numeric:tabular-nums}.money.warning{color:var(--color-warning);text-shadow:0 0 12px rgba(240,180,90,.16)}
.drawer-heading span{color:var(--color-success);font:650 var(--font-size-caption) var(--font-mono);letter-spacing:.12em}.drawer-heading h2{margin:4px 0 0;color:var(--text-primary);font-size:var(--font-size-page-title)}.drawer-heading p{margin:4px 0 0;color:var(--text-tertiary);font-size:var(--font-size-body)}.drawer-content{min-height:240px}.detail-metrics{display:grid;grid-template-columns:1.25fr .7fr 1fr;gap:1px;margin-bottom:18px;background:var(--divider)}.detail-metrics>div{padding:15px;background:var(--bg-container)}.detail-metrics span{display:block;color:var(--text-tertiary);font-size:var(--font-size-caption)}.detail-metrics strong{display:block;margin-top:7px;color:var(--text-primary);font:650 22px var(--font-mono)}.detail-metrics .text-value{font-size:var(--font-size-body-emphasis)}
.application-title{width:100%;display:grid;grid-template-columns:minmax(180px,1fr) auto 150px;align-items:center;gap:10px;padding-right:12px}.application-title span{color:var(--text-primary);font-size:var(--font-size-body-emphasis)}.application-title em{color:var(--text-tertiary);font:normal var(--font-size-caption) var(--font-sans)}.application-title strong{text-align:right;color:var(--color-success);font:600 var(--font-size-body) var(--font-mono)}
@media(max-width:1300px){.ownership-signal{grid-template-columns:auto 1fr}.ownership-signal dl{grid-column:2}.cost-grid{grid-template-columns:1fr}}
@media(max-width:900px){.metric-stage{grid-template-columns:repeat(2,1fr)}}
@media(max-width:640px){.metric-stage,.ownership-signal,.detail-metrics{grid-template-columns:1fr}.ownership-signal dl{grid-column:auto;grid-template-columns:1fr}.signal-code{writing-mode:horizontal-tb}.application-title{grid-template-columns:1fr}.application-title strong{text-align:left}}
</style>
