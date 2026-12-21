<template>
  <div class="page-container billing-page ui-workbench">
    <PageHeader title="账单与分摊" icon="Tickets" accent="var(--color-primary)">
      <template #subtitle>核对云厂商汇总与资源级账单，查看完整财务口径和分摊历史</template>
      <template #actions>
        <el-date-picker v-model="filters.billing_cycle" type="month" value-format="YYYY-MM" aria-label="账期" :clearable="false" @change="changeCycle" />
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
        <el-button v-if="canExport" :icon="Download" @click="exportCsv">导出</el-button>
        <el-button v-if="can('finops:cost_sync')" type="primary" :icon="Refresh" :loading="syncing" @click="sync">同步账单</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <ListFilterBar v-if="tab === 'lines'" label="账单筛选">
      <el-select v-model="filters.cloud_type" multiple collapse-tags clearable aria-label="云厂商" placeholder="云厂商" @change="loadLines">
        <el-option v-for="item in clouds" :key="item.value" :label="item.label" :value="item.value" />
      </el-select>
      <el-select v-model="filters.currency" clearable aria-label="明细币种" placeholder="全部币种" @change="loadLines"><el-option label="CNY" value="CNY" /><el-option label="USD" value="USD" /></el-select>
      <el-input v-model="filters.product_name" clearable placeholder="产品名称" @keyup.enter="loadLines" @clear="loadLines" />
      <el-select v-model="filters.billing_status" clearable placeholder="出账状态" @change="loadLines">
        <el-option label="已出账" value="billed" /><el-option label="待出账" value="pending" />
      </el-select>
      <el-checkbox v-model="filters.unmatched_only" @change="loadLines">仅看未匹配资源</el-checkbox>
      <template #actions>
        <el-button :icon="Search" @click="loadLines">查询</el-button>
      </template>
    </ListFilterBar>

    <el-tabs v-model="tab" class="billing-tabs">
      <el-tab-pane label="账单明细" name="lines">
        <p v-if="route.query.anchor_date">当前为 {{ filters.billing_cycle }} 资源级账单；分析参考列：{{ bases[basis][0] }}。月度明细不等于跨期汇总或已具备日粒度的样本。</p>
        <DataTableCard>
          <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="lines.items" stripe height="520">
          <el-table-column prop="billing_date" label="账单日期" width="120" />
          <el-table-column prop="cloud_type" label="云厂商" width="110" />
          <el-table-column v-bind="listColumns.location" prop="account_id" label="账号 ID" />
          <el-table-column v-bind="listColumns.key" prop="resource_identifier" label="资源标识"><template #default="{row}"><AssetReference :resource-id="row.cloud_resource_id" :label="row.resource_identifier" /><small v-if="row.cloud_resource_id == null && row.resource_identifier" class="unmatched-resource">未匹配库存资产</small></template></el-table-column>
          <el-table-column v-bind="listColumns.key" prop="product_name" label="产品" />
          <el-table-column label="标准账单金额" width="140" align="right"><template #default="{row}">{{ money(row.amount, row.currency) }}</template></el-table-column>
          <el-table-column label="原价" width="120" align="right"><template #default="{row}">{{ money(row.original_amount, row.currency) }}</template></el-table-column>
          <el-table-column label="优惠" width="110" align="right"><template #default="{row}">{{ money(row.discount_amount, row.currency) }}</template></el-table-column>
          <el-table-column label="应付" width="120" align="right"><template #default="{row}">{{ money(row.payable_amount, row.currency) }}</template></el-table-column>
          <el-table-column label="实付" width="120" align="right"><template #default="{row}">{{ money(row.paid_amount, row.currency) }}</template></el-table-column>
          <el-table-column label="代金券" width="110" align="right"><template #default="{row}">{{ money(row.coupon_amount, row.currency) }}</template></el-table-column>
          <el-table-column label="退款" width="110" align="right"><template #default="{row}">{{ money(row.refund_amount, row.currency) }}</template></el-table-column>
          <el-table-column label="欠费" width="110" align="right"><template #default="{row}">{{ money(row.arrears_amount, row.currency) }}</template></el-table-column>
          <el-table-column v-bind="listColumns.status" prop="billing_status" label="状态"><template #default="{row}">{{ row.billing_status || '—' }}</template></el-table-column>
          <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="当前筛选条件下没有账单明细" /></template></template>
        </el-table>
        </DataTableCard>
        <ListPagination show-total :page="page" :page-size="pageSize" :total="lines.total" :disabled="loading || !!pageQueryState.error" @page-change="changePage" @size-change="changeSize" />
      </el-tab-pane>

      <el-tab-pane label="账单对账" name="reconciliation">
        <DataTableCard>
          <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="reconciliation.items" stripe>
          <el-table-column v-bind="listColumns.location" prop="account_name" label="云账号" />
          <el-table-column prop="cloud_type" label="云厂商" width="120" />
          <el-table-column label="产品汇总" width="150" align="right"><template #default="{row}">{{ money(row.product_total) }}</template></el-table-column>
          <el-table-column label="资源账单" width="150" align="right"><template #default="{row}">{{ money(row.resource_total) }}</template></el-table-column>
          <el-table-column label="差异" width="140" align="right"><template #default="{row}"><span :class="{danger:row.status==='mismatch'}">{{ money(row.difference) }}</span></template></el-table-column>
          <el-table-column v-bind="listColumns.status" label="核对状态"><template #default="{row}"><el-tag :type="reconcileType(row.status)">{{ reconcileLabel(row.status) }}</el-tag></template></el-table-column>
          <el-table-column prop="explanation" label="差异说明" min-width="260" />
          <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂无可对账账号" /></template></template>
        </el-table>
        </DataTableCard>
      </el-tab-pane>

      <el-tab-pane label="分摊批次" name="runs">
        <div class="tab-command">
          <span>每次重算生成不可变版本，历史账期不会被覆盖。</span>
          <el-button v-if="can('finops:allocation_manage')" :loading="recalculating" @click="recalculate">重新计算</el-button>
        </div>
        <DataTableCard>
          <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="runs" stripe>
          <el-table-column prop="billing_cycle" label="账期" width="110" /><el-table-column prop="calculation_version" label="版本" width="90" />
          <el-table-column prop="total_amount" label="总额" width="140" /><el-table-column prop="allocated_amount" label="已归属" width="140" />
          <el-table-column prop="unallocated_amount" label="未归属" width="140" /><el-table-column v-bind="listColumns.quantity" prop="source_line_count" label="资源账单数" />
          <el-table-column prop="calculation_note" label="说明" min-width="220" />
          <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="尚未执行分摊重算" /></template></template>
        </el-table>
        </DataTableCard>
      </el-tab-pane>
      <el-tab-pane label="单位成本与跨云比价" name="comparison">
        <section class="comparison-grid"><div><h3>单位业务成本</h3><DataTableCard>
          <el-table class="list-data-table" :data="unitCosts" size="small" height="380"><el-table-column v-bind="listColumns.name" prop="business_system" label="业务系统"/><el-table-column v-bind="listColumns.key" prop="metric_name" label="业务指标"/><el-table-column label="业务量" width="110" align="right"><template #default="{row}">{{row.metric_value}} {{row.unit}}</template></el-table-column><el-table-column label="单位成本" width="130" align="right"><template #default="{row}">{{money(row.unit_cost)}} / {{row.unit}}</template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="尚未配置业务量指标" :image-size="54"/></template></template></el-table>
        </DataTableCard></div><div><h3>同类资源跨云均价</h3><DataTableCard>
          <el-table class="list-data-table" :data="cloudComparison" size="small" height="380"><el-table-column prop="resource_type" label="资源类型"/><el-table-column prop="cloud_type" label="云厂商"/><el-table-column v-bind="listColumns.quantity" prop="resource_count" label="资源数"/><el-table-column label="平均成本" width="120" align="right"><template #default="{row}">{{money(row.average_cost)}}</template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂无可比较的资源账单" :image-size="54"/></template></template></el-table>
        </DataTableCard></div></section>
      </el-tab-pane>
      <el-tab-pane label="后台任务" name="tasks"><DataTableCard>
        <el-table class="list-data-table" :data="tasks" stripe height="460"><el-table-column prop="task_no" label="任务号" min-width="190"/><el-table-column prop="action" label="任务类型" width="190"/><el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><el-tag :type="row.status==='success'?'success':row.status==='failed'?'danger':'warning'">{{row.status}}</el-tag></template></el-table-column><el-table-column v-bind="listColumns.date" prop="started_at" label="开始时间"/><el-table-column v-bind="listColumns.date" prop="ended_at" label="结束时间"/><el-table-column prop="error_message" label="错误" min-width="220" show-overflow-tooltip/><template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂无后台任务"/></template></template></el-table>
      </DataTableCard></el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import AssetReference from '@/components/common/AssetReference.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { bases, readCostContext } from '@/utils/finops-context'
import ListPagination from '@/components/common/ListPagination.vue'
import { Download, Refresh, Search } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import { exportCostLineItems, getBillingReconciliation, getCloudCostComparison, getUnitCosts, listAllocationRuns, listCostLineItems, listFinOpsTasks, recalculateAllocations, syncCostLineItems } from '@/api/finops'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import { usePermission } from '@/composables/usePermission'
const pageQueryState = usePageQuery()
const { can } = usePermission()
const canExport = computed(() => can('finops:cost_read') && can('finops:cost_export'))


const tab = ref('lines'), loading = computed(() => pageQueryState.loading), syncing = ref(false), recalculating = ref(false)
const page = ref(1), pageSize = ref(50)
const route = useRoute(), basis = ref('amount')
const filters = reactive({ billing_cycle: '', cloud_type: [], currency:'', product_name: '', billing_status: '', unmatched_only: false })
const lines = reactive({ items: [], total: null }), reconciliation = reactive({ items: [] }), runs = ref([])
const unitCosts=ref([]),cloudComparison=ref([])
const tasks=ref([])
const clouds = [['aliyun','阿里云'],['tencent','腾讯云'],['huawei','华为云'],['baidu','百度智能云'],['volcengine','火山引擎'],['jdcloud','京东云'],['ucloud','UCloud']].map(([value,label])=>({value,label}))
const money = (value, currency = 'CNY') => value == null ? '—' : `${currency === 'CNY' ? '¥' : `${currency} `}${Number(value).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})}`
const reconcileType = (status) => ({matched:'success',mismatch:'danger',review:'warning',pending:'info'}[status] || 'info')
const reconcileLabel = (status) => ({matched:'已核对',mismatch:'有差异',review:'待复核',pending:'待同步'}[status] || status)
const lineParams = () => Object.fromEntries(Object.entries(filters).filter(([,value]) => value !== '' && value != null && (!Array.isArray(value) || value.length)))
function changeCycle() { page.value = 1; return load() }
function loadLines() { page.value = 1; return load() }
function changePage(next) { if (!loading.value && next !== page.value) { page.value = next; return load() } }
function changeSize(next) { pageSize.value = next; return loadLines() }
function load() {
  return pageQueryState.run('active', async current => {
    const cycle = {billing_cycle: filters.billing_cycle}
    if (tab.value === 'lines') {
      lines.items = []; lines.total = null
      const data = await listCostLineItems({...lineParams(), page:page.value, limit:pageSize.value})
      if (current()) Object.assign(lines, {items:data.items, total:data.total})
    } else if (tab.value === 'comparison') {
      unitCosts.value = []; cloudComparison.value = []
      const results = await Promise.allSettled([getUnitCosts(cycle), getCloudCostComparison(cycle)])
      if (!current()) return
      if (results[0].status === 'fulfilled') unitCosts.value = results[0].value
      if (results[1].status === 'fulfilled') cloudComparison.value = results[1].value
      const failure = results.find(r => r.status === 'rejected')
      if (failure) throw failure.reason
    } else if (tab.value === 'reconciliation') {
      reconciliation.items = []
      const data = await getBillingReconciliation(cycle)
      if (current()) reconciliation.items = data.items
    } else if (tab.value === 'runs') {
      runs.value = []
      const data = await listAllocationRuns(cycle)
      if (current()) runs.value = data
    } else if (tab.value === 'tasks') {
      tasks.value = []
      const data = await listFinOpsTasks()
      if (current()) tasks.value = data
    }
  })
}
watch(tab, load)
async function sync(){ syncing.value=true; try { const result=await syncCostLineItems({billing_cycle:filters.billing_cycle}); ElMessage.success(result.created?'账单同步任务已入队':'相同账期任务正在执行') } finally { syncing.value=false } }
async function recalculate(){ recalculating.value=true; try { const result=await recalculateAllocations({billing_cycle:filters.billing_cycle}); ElMessage.success(result.created?'分摊任务已入队':'相同账期任务正在执行') } finally { recalculating.value=false } }
async function exportCsv(){const blob=await exportCostLineItems(lineParams());const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=`cloud-cost-${filters.billing_cycle}.csv`;link.click();URL.revokeObjectURL(url)}
watch(() => route.fullPath, () => {
  if (route.path !== '/finops/billing') return
  const context=readCostContext(route.query)
  Object.assign(filters,{billing_cycle:context.cycle,cloud_type:context.clouds,currency:context.currency,product_name:'',billing_status:'',unmatched_only:false})
  basis.value=context.basis; page.value=1
  if (tab.value === 'lines') void load()
  else tab.value='lines'
}, {immediate:true})
</script>

<style scoped>
.unmatched-resource{display:block;color:var(--text-secondary)}
.billing-page{display:flex;flex-direction:column;gap:14px}.billing-tabs{min-height:580px}.tab-command{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;color:var(--text-secondary);font-size:13px}.danger{color:var(--color-danger);font-weight:600}.comparison-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.comparison-grid h3{margin:0 0 12px;font-size:15px}@media(max-width:900px){.comparison-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:640px){.comparison-grid{grid-template-columns:1fr}}
</style>
