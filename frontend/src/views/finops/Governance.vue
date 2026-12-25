<template>
  <div class="page-container ui-workbench">
    <PageHeader title="成本治理配置" icon="SetUp" accent="var(--color-primary)">
      <template #subtitle>管理分摊规则、月度预算与业务量。应用和资源归属在「应用与业务」维护。</template>
      <template #actions>
        <el-button v-if="can('app:read')" @click="router.push({ name: 'BusinessSystems' })">管理业务系统</el-button>
        <el-button :icon="Refresh" @click="loadAll">刷新</el-button></template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <el-tabs v-model="tab" class="governance-tabs">
      <el-tab-pane v-if="can('finops:cost_read')" label="费用分摊" name="allocations">
        <div class="tab-actions"><span>先按已确认的资源归属分摊，再按规则分配剩余金额和未重复计费的产品账单。</span><div><el-button @click="tab='history'">查看重算历史</el-button><el-button v-if="can('finops:allocation_manage')" :loading="recalculating" @click="recalculate">重新计算</el-button><el-button v-if="can('finops:allocation_manage')" type="primary" :icon="Plus" @click="ruleDialog=true">新增分摊规则</el-button></div></div>
        <DataTableCard><el-table class="list-data-table" :data="rules" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column v-bind="listColumns.name" prop="name" label="规则"/><el-table-column prop="allocation_method" label="模式" width="120"/><el-table-column prop="cloud_type" label="云厂商" width="120"><template #default="{row}">{{row.cloud_type||'全部'}}</template></el-table-column><el-table-column v-bind="listColumns.key" prop="product_name" label="产品"><template #default="{row}">{{row.product_name||'全部'}}</template></el-table-column><el-table-column prop="allocation_ratio" label="比例" width="110"><template #default="{row}">{{(row.allocation_ratio*100).toFixed(1)}}%</template></el-table-column><el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column><el-table-column v-if="can('finops:allocation_manage')" v-bind="listColumns.action" label="操作"><template #default="{row}"><TableActions :actions="[
            { label: row.status==='active'?'停用':'启用', type: row.status==='active'?'danger':'success', onClick: () => toggleRule(row) },
          ]" /></template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂无分摊规则，系统按已确认的资源归属计算费用"/></template></template></el-table></DataTableCard>
      </el-tab-pane>
      <el-tab-pane v-if="can('finops:cost_read')" label="分摊重算历史" name="history" lazy>
        <AllocationHistory ref="history" />
      </el-tab-pane>
      <el-tab-pane v-if="can('finops:budget_manage')" label="预算" name="budgets">
        <div class="tab-actions"><span>按业务系统、应用或部门设置月度预算</span><div><el-button :loading="notifying" @click="notifyBudgetWarnings">发送预警</el-button><el-button v-if="can('app:read')" type="primary" :icon="Plus" @click="openBudget()">新增预算</el-button></div></div>
        <DataTableCard><el-table class="list-data-table" :data="budgets" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column prop="billing_cycle" label="账期" width="120"/><el-table-column prop="scope_type" label="范围" width="150"/><el-table-column v-bind="listColumns.key" prop="scope_name" label="预算对象"/><el-table-column prop="amount" label="预算金额" width="160" align="right"><template #default="{row}">¥{{Number(row.amount).toFixed(2)}}</template></el-table-column><el-table-column prop="alert_threshold" label="预警阈值" width="130"><template #default="{row}">{{(row.alert_threshold*100).toFixed(0)}}%</template></el-table-column><el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column><el-table-column v-bind="listColumns.action" label="操作"><template #default="{row}"><TableActions :actions="[
            { label: row.status==='active'?'停用':'启用', type: row.status==='active'?'danger':'success', onClick: () => toggleBudget(row) },
          ]" /></template></el-table-column><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table></DataTableCard>
      </el-tab-pane>
      <el-tab-pane v-if="can('finops:cost_read')" label="业务量指标" name="metrics">
        <div class="tab-actions"><span>维护订单量、请求量或活跃用户等业务量，用于计算单位业务成本</span><el-button type="primary" :icon="Plus" @click="metricDialog=true">录入指标</el-button></div>
        <DataTableCard>
          <el-table class="list-data-table" :data="unitCosts" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column v-bind="listColumns.name" prop="business_system" label="业务系统"/><el-table-column prop="billing_cycle" label="账期" width="110"/><el-table-column v-bind="listColumns.key" prop="metric_name" label="指标"/><el-table-column label="业务量" width="150"><template #default="{row}">{{row.metric_value}} {{row.unit}}</template></el-table-column><el-table-column label="单位成本" width="160"><template #default="{row}">¥{{Number(row.unit_cost||0).toFixed(4)}} / {{row.unit}}</template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="尚未录入业务量指标"/></template></template></el-table>
        </DataTableCard>
      </el-tab-pane>
      <el-tab-pane label="数据质量" name="quality">
        <section class="quality-grid">
          <div v-for="item in qualityItems" :key="item.key"><span>{{item.label}}</span><strong>{{ quality[item.key]==null ? '—' : pageQueryState.display(Number(quality[item.key]).toFixed(1)+'%') }}</strong><el-progress v-if="!pageQueryState.error && quality[item.key]!=null" :percentage="Number(quality[item.key])" :show-text="false" /></div>
        </section>
        <el-alert v-if="quality.counts?.ambiguous_resources || quality.counts?.invalid_name_patterns || quality.counts?.timed_out_name_patterns" class="quality-alert" type="warning" :closable="false" show-icon :title="`归属规则待治理：${quality.counts?.ambiguous_resources || 0} 个歧义资源，${quality.counts?.invalid_name_patterns || 0} 条非法规则，${quality.counts?.timed_out_name_patterns || 0} 条超时规则`" />
      </el-tab-pane>
      <el-tab-pane label="审计记录" name="audit">
        <DataTableCard>
          <el-table class="list-data-table" :data="auditLogs" v-loading="(loading) || pageQueryState.loading" stripe height="480"><el-table-column v-bind="listColumns.date" prop="created_at" label="时间"/><el-table-column prop="action" label="动作" width="190"/><el-table-column prop="summary" label="摘要" min-width="240"/><el-table-column v-bind="listColumns.person" prop="operator_id" label="操作人"><template #default="{row}">{{row.operator_id?`用户 ${row.operator_id}`:'系统任务'}}</template></el-table-column><el-table-column prop="target_type" label="对象" width="160"/><template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂无 FinOps 审计记录"/></template></template></el-table>
        </DataTableCard>
      </el-tab-pane>
    </el-tabs>


    <el-dialog v-model="ruleDialog" title="新增费用分摊规则" width="600px" destroy-on-close><el-form :model="ruleForm" label-width="96px"><el-form-item label="规则名称" required><el-input v-model="ruleForm.name"/></el-form-item><el-form-item label="分摊模式" required><el-select popper-class="governance-select-dropdown" v-model="ruleForm.allocation_method"><el-option label="固定比例" value="fixed_ratio"/><el-option label="标签比例" value="tag_ratio"/><el-option label="用量比例" value="usage_ratio"/><el-option label="共享平台" value="platform"/><el-option label="保持未归属" value="unallocated"/></el-select></el-form-item><el-form-item label="业务系统" :required="!['platform','unallocated'].includes(ruleForm.allocation_method)"><el-select popper-class="governance-select-dropdown" v-model="ruleForm.business_system_id" clearable filterable><el-option v-for="item in systems" :key="item.id" :label="item.name" :value="item.id"/></el-select></el-form-item><el-form-item label="云厂商"><el-select popper-class="governance-select-dropdown" v-model="ruleForm.cloud_type" clearable><el-option v-for="item in clouds" :key="item.value" :label="item.label" :value="item.value"/></el-select></el-form-item><el-form-item label="产品名称"><el-input v-model="ruleForm.product_name" placeholder="不填写表示所有产品"/></el-form-item><template v-if="ruleForm.allocation_method==='tag_ratio'"><el-form-item label="标签键" required><el-input v-model="ruleForm.tag_key" placeholder="ops:cost-center"/></el-form-item><el-form-item label="标签值" required><el-input v-model="ruleForm.tag_value"/></el-form-item></template><template v-if="ruleForm.allocation_method==='usage_ratio'"><el-form-item label="目标用量" required><el-input-number v-model="ruleForm.usage_value" :min="0"/></el-form-item><el-form-item label="总用量" required><el-input-number v-model="ruleForm.total_usage" :min="0.01"/></el-form-item></template><el-form-item label="分摊比例" required><el-input-number v-model="ruleForm.allocation_ratio" :min="0.01" :max="1" :step="0.1"/></el-form-item></el-form><template #footer><el-button @click="ruleDialog=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveRule">保存</el-button></template></el-dialog>
    <el-dialog v-model="budgetDialog" title="新增预算" width="560px" destroy-on-close><el-form :model="budgetForm" label-width="96px"><el-form-item label="账期"><el-date-picker v-model="budgetForm.billing_cycle" type="month" value-format="YYYY-MM"/></el-form-item><el-form-item label="范围"><el-select popper-class="governance-select-dropdown" v-model="budgetForm.scope_type" @change="changeBudgetScope"><el-option label="业务系统" value="business_system"/><el-option label="应用" value="application"/><el-option label="部门" value="department"/></el-select></el-form-item><el-form-item label="预算对象" required><el-select popper-class="governance-select-dropdown" v-if="budgetForm.scope_type==='business_system'" v-model="budgetForm.scope_id" filterable><el-option v-for="item in systems" :key="item.id" :label="item.name" :value="item.id"/></el-select><el-select popper-class="governance-select-dropdown" v-else-if="budgetForm.scope_type==='application'" v-model="budgetForm.scope_id" filterable><el-option v-for="item in applications" :key="item.id" :label="item.name" :value="item.id"/></el-select><el-select popper-class="governance-select-dropdown" v-else v-model="budgetForm.scope_id" filterable><el-option v-for="item in departmentOptions" :key="item.id" :label="item.name" :value="item.id"/></el-select></el-form-item><el-form-item label="预算金额"><el-input-number v-model="budgetForm.amount" :min="0" :precision="2"/></el-form-item><el-form-item label="预警阈值"><el-input-number v-model="budgetForm.alert_threshold" :min="0.1" :max="2" :step="0.1"/></el-form-item></el-form><template #footer><el-button @click="budgetDialog=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveBudget">保存</el-button></template></el-dialog>
    <el-dialog v-model="metricDialog" title="录入业务量指标" width="560px" destroy-on-close><el-form :model="metricForm" label-width="96px"><el-form-item label="业务系统" required><el-select popper-class="governance-select-dropdown" v-model="metricForm.business_system_id" filterable><el-option v-for="item in systems" :key="item.id" :label="item.name" :value="item.id"/></el-select></el-form-item><el-form-item label="账期"><el-date-picker v-model="metricForm.billing_cycle" type="month" value-format="YYYY-MM"/></el-form-item><el-form-item label="指标名称" required><el-input v-model="metricForm.metric_name" placeholder="如 completed_orders"/></el-form-item><el-form-item label="业务量" required><el-input-number v-model="metricForm.metric_value" :min="0.01" :precision="2"/></el-form-item><el-form-item label="单位" required><el-input v-model="metricForm.unit" placeholder="如 单、万次、用户"/></el-form-item></el-form><template #footer><el-button @click="metricDialog=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveMetric">保存</el-button></template></el-dialog>
  </div>
</template>
<script setup>
import AllocationHistory from '@/components/finops/AllocationHistory.vue'
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import { systemId } from '@/utils/business-links'
import { localDate, readCostContext } from '@/utils/finops-context'
import { useRoute, useRouter } from 'vue-router'
import { usePermission } from '@/composables/usePermission'
const route=useRoute(),router=useRouter(),{can}=usePermission()
import {computed,onMounted,reactive,ref} from 'vue'; import {ElMessage} from 'element-plus'; import {Plus,Refresh} from '@element-plus/icons-vue'; import PageHeader from '@/components/common/PageHeader.vue'; import * as appApi from '@/api/applications'; import {createAllocationRule,createBudget,getDataQuality,getUnitCosts,listAllocationRules,listBudgets,listBusinessSystems,listFinOpsAuditLogs,notifyBudgets,recalculateAllocations,updateAllocationRule,updateBudget,upsertBusinessMetric} from '@/api/finops';
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()
const history = ref(null)

const availableTabs = [
  ...(can('finops:cost_read') ? ['allocations', 'history'] : []),
  ...(can('finops:budget_manage') ? ['budgets'] : []),
  ...(can('finops:cost_read') ? ['metrics'] : []),
  'quality', 'audit',
]
const tab = ref(availableTabs.includes(route.query.tab) ? route.query.tab : availableTabs[0])
const loading=ref(false),saving=ref(false),recalculating=ref(false),notifying=ref(false),systems=ref([]),applications=ref([]),rules=ref([]),budgets=ref([]),unitCosts=ref([]),auditLogs=ref([]),quality=reactive({}),ruleDialog=ref(false),budgetDialog=ref(false),metricDialog=ref(false)
const month=localDate().slice(0,7)
const clouds=[['aliyun','阿里云'],['tencent','腾讯云'],['huawei','华为云'],['baidu','百度智能云'],['volcengine','火山引擎'],['jdcloud','京东云'],['ucloud','UCloud']].map(([value,label])=>({value,label}));
// Department budgets reference a representative business system, not the label.
const departmentOptions = computed(() => {
  const departments = new Map()
  for (const { id, department } of systems.value) {
    if (department && !departments.has(department)) departments.set(department, { id, name: department })
  }
  return [...departments.values()]
})
const ruleDefaults={name:'',business_system_id:null,cloud_type:'',product_name:'',allocation_method:'fixed_ratio',allocation_ratio:1,tag_key:'',tag_value:'',usage_value:0,total_usage:1}
const ruleForm=reactive({...ruleDefaults})
const budgetDefaults = { billing_cycle: month, scope_type: 'business_system', scope_id: null, amount: 0, alert_threshold: .8 }
const budgetForm = reactive({ ...budgetDefaults })
function openBudget(id = null, cycle = month) {
  Object.assign(budgetForm, budgetDefaults, { scope_id: id, billing_cycle: cycle })
  budgetDialog.value = true
}
const metricForm=reactive({business_system_id:null,billing_cycle:month,metric_name:'',metric_value:1,unit:''}); const qualityItems=computed(()=>[{key:'resource_ownership_rate',label:'资源归属率'},{key:'cost_allocation_rate',label:'费用归属率'},{key:'tag_compliance_rate',label:'可归属率'},{key:'bill_match_rate',label:'账单匹配率'},{key:'recommendation_verification_rate',label:'建议验证率'}]);
async function loadAll(){
  void history.value?.refresh()
  return pageQueryState.run("loadAll", async (_isCurrentQuery) => {
systems.value=[];rules.value=[];budgets.value=[];unitCosts.value=[];auditLogs.value=[]

loading.value=true;try{const [systemData,ruleData,budgetData,unitData,qualityData,auditData]=await Promise.allSettled([
  can('app:read') ? listBusinessSystems() : [],
  can('finops:cost_read') ? listAllocationRules() : [],
  can('finops:budget_manage') ? listBudgets() : [],
  can('finops:cost_read') ? getUnitCosts({billing_cycle:month}) : [],
  getDataQuality(), listFinOpsAuditLogs({limit:200}),
]);
 if (!_isCurrentQuery()) return;
const failed=[systemData,ruleData,budgetData,unitData,qualityData,auditData].find(item=>item.status==='rejected');if(failed)pageQueryState.fail('loadAll',failed.reason);systems.value=systemData.status==='fulfilled'?(systemData.value||[]):[];rules.value=ruleData.status==='fulfilled'?(ruleData.value||[]):[];budgets.value=budgetData.status==='fulfilled'?(budgetData.value||[]):[];unitCosts.value=unitData.status==='fulfilled'?(unitData.value||[]):[];if(qualityData.status==='fulfilled')Object.assign(quality,qualityData.value||{});auditLogs.value=auditData.status==='fulfilled'?(auditData.value||[]):[]}finally{loading.value=false}
  })
} function reset(form,values){Object.assign(form,values)} async function saveRule(){if(!ruleForm.name||(!ruleForm.business_system_id&&!['platform','unallocated'].includes(ruleForm.allocation_method)))return ElMessage.warning('请填写规则名称和归属对象');let rule_definition=null;if(ruleForm.allocation_method==='tag_ratio'){if(!ruleForm.tag_key||!ruleForm.tag_value)return ElMessage.warning('请填写标签键值');rule_definition={tags:{[ruleForm.tag_key]:ruleForm.tag_value}}}if(ruleForm.allocation_method==='usage_ratio'){if(!ruleForm.total_usage)return ElMessage.warning('总用量必须大于 0');rule_definition={usage_value:ruleForm.usage_value,total_usage:ruleForm.total_usage}}const {tag_key,tag_value,usage_value,total_usage,...base}=ruleForm;saving.value=true;try{await createAllocationRule({...base,rule_definition,cloud_type:ruleForm.cloud_type||null,product_name:ruleForm.product_name||null});ElMessage.success('分摊规则已创建');ruleDialog.value=false;reset(ruleForm,ruleDefaults);await loadAll()}finally{saving.value=false}} async function saveBudget(){if(!budgetForm.scope_id)return ElMessage.warning('请选择预算对象');saving.value=true;try{await createBudget(budgetForm);ElMessage.success('预算已创建');budgetDialog.value=false;await loadAll()}finally{saving.value=false}} async function saveMetric(){if(!metricForm.business_system_id||!metricForm.metric_name||!metricForm.unit)return ElMessage.warning('请完整填写业务量指标');saving.value=true;try{await upsertBusinessMetric(metricForm);metricDialog.value=false;ElMessage.success('业务量指标已保存');await loadAll()}finally{saving.value=false}} async function recalculate(){recalculating.value=true;try{const result=await recalculateAllocations({billing_cycle:month});ElMessage.success(result.created?'分摊重算任务已入队':'已有相同账期任务正在执行');setTimeout(loadAll,800)}finally{recalculating.value=false}} async function notifyBudgetWarnings(){notifying.value=true;try{const result=await notifyBudgets({billing_cycle:month});ElMessage.success(result.created?'预算预警任务已入队':'预算预警任务正在执行')}finally{notifying.value=false}} async function toggleRule(row){await updateAllocationRule(row.id,{status:row.status==='active'?'inactive':'active'});await loadAll()} async function toggleBudget(row){await updateBudget(row.id,{status:row.status==='active'?'inactive':'active'});await loadAll()}
onMounted(async () => {
  if (route.query.tab === 'systems' && can('app:read')) {
    return router.replace({ name: 'BusinessSystems' })
  }
  const id = systemId(route.query.business_system_id)
  await loadAll()
  if (!id || tab.value !== 'budgets' || route.name !== 'FinOpsGovernance') return
  if (systems.value.some(system => system.id === id)) {
    openBudget(id, readCostContext(route.query).cycle)
  } else {
    ElMessage.warning('未找到可用的业务系统，请检查访问权限或刷新后重试')
  }
  router.replace({ query: { tab: 'budgets' } })
})
function changeBudgetScope(scope) {
  budgetForm.scope_id = null
  if (scope === 'application' && !applications.value.length) loadApplications()
}
async function loadApplications(){
  return pageQueryState.run("loadApplications", async (_isCurrentQuery) => {
applications.value=[]

const data=await appApi.listAllApplications();
 if (!_isCurrentQuery()) return;
applications.value=data.items||[]
  })
}
</script>
<style scoped>.tab-actions{display:flex;align-items:center;justify-content:space-between;margin:0 0 14px;color:var(--text-secondary);font-size:13px}.tab-actions>div{display:flex;gap:8px}.muted{color:var(--text-tertiary);font-size:12px;margin-top:3px}.run-card{margin-top:14px}.governance-tabs :deep(.el-tabs__content){padding-top:8px}.quality-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:1px;background:var(--border-color)}.quality-grid>div{min-height:130px;padding:18px;background:var(--bg-card)}.quality-grid span,.quality-grid strong{display:block}.quality-grid span{color:var(--text-secondary);font-size:13px}.quality-grid strong{margin:12px 0;font-size:27px;font-variant-numeric:tabular-nums}.quality-alert{margin-top:14px}@media(max-width:900px){.quality-grid{grid-template-columns:repeat(2,1fr)}}@media(max-width:640px){.tab-actions{align-items:flex-start;gap:12px;flex-direction:column}.quality-grid{grid-template-columns:1fr}}</style>

<style>
.governance-select-dropdown { max-width: min(400px, calc(100vw - 32px)); }
.governance-select-dropdown .el-select-dropdown__wrap { max-height: 240px; }
</style>
