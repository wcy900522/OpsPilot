<template>
  <div class="page-container architecture-page ui-workbench">
    <PageHeader title="应用资源架构" icon="Connection" accent="var(--color-primary)">
      <template #subtitle>定义应用服务、资源需求和实际云资源归属，作为成本分摊与资源对账的可信依据</template>
      <template #actions>
        <el-button v-if="selectedApplication?.business_system_id && can('finops:cost_read')" @click="router.push(systemCosts(selectedApplication.business_system_id, costCycle))">查看系统成本</el-button>
        <el-button :icon="Refresh" :loading="loading" @click="loadData">刷新</el-button></template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <section class="control-strip">
      <el-select v-model="applicationId" filterable aria-label="应用" placeholder="选择应用" class="application-select">
        <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
      </el-select>
      <span v-if="selectedApplication" class="system-context">{{ selectedApplication.business_line || '未设置业务线' }} · {{ selectedApplication.department || '未设置部门' }}</span>
    </section>

    <template v-if="applicationId">
      <section class="architecture-metrics">
        <div><span>服务组件</span><strong>{{ pageQueryState.display(components.length,'components') }}</strong></div>
        <div><span>资源需求</span><strong>{{ pageQueryState.display(requirements.length,'requirements') }}</strong></div>
        <div><span>有效绑定</span><strong>{{ pageQueryState.display(activeBindings.length,'bindings') }}</strong></div>
        <div><span>对账缺口</span><strong :class="{ warning: missingCount }">{{ pageQueryState.display(missingCount,'reconciliation') }}</strong></div>
      </section>

      <el-tabs v-model="tab" class="architecture-tabs">
        <el-tab-pane label="服务组件" name="components">
          <div class="tab-actions"><span>描述应用内可独立交付和负责的服务单元</span><el-button type="primary" :icon="Plus" @click="componentDialog=true">新增组件</el-button></div>
          <el-card shadow="never"><el-table :data="components" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column label="组件" min-width="220"><template #default="{row}"><strong>{{ row.name }}</strong><div class="mono muted">{{ row.code }}</div></template></el-table-column><el-table-column prop="component_type" label="类型" width="140"/><el-table-column prop="status" label="状态" width="110"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column><el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip/><el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{row}"><TableActions><el-button text type="danger" @click="removeComponent(row)">删除</el-button></TableActions></template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.panel('components').error || pageQueryState.panel('components').loading" :error="pageQueryState.panel('components').error" :loading="pageQueryState.panel('components').loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂未定义服务组件"/></template></template></el-table></el-card>
        </el-tab-pane>
        <el-tab-pane label="资源需求" name="requirements">
          <div class="tab-actions"><span>声明服务在不同环境中需要的资源类型、数量和用途</span><el-button type="primary" :icon="Plus" @click="requirementDialog=true">新增需求</el-button></div>
          <el-card shadow="never"><el-table :data="requirements" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column label="服务组件" min-width="150"><template #default="{row}">{{ componentName(row.application_service_id) }}</template></el-table-column><el-table-column label="环境" width="130"><template #default="{row}">{{ environmentName(row.environment_id) }}</template></el-table-column><el-table-column prop="resource_type" label="资源类型" width="140"/><el-table-column prop="role" label="角色" width="130"><template #default="{row}">{{row.role||'—'}}</template></el-table-column><el-table-column prop="quantity" label="期望数量" width="110"/><el-table-column label="共享" width="100"><template #default="{row}">{{row.shared_allowed?'允许':'不允许'}}</template></el-table-column><el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{row}"><TableActions><el-button text type="danger" @click="removeRequirement(row)">删除</el-button></TableActions></template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.panel('requirements').error || pageQueryState.panel('requirements').loading" :error="pageQueryState.panel('requirements').error" :loading="pageQueryState.panel('requirements').loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂未定义资源需求"/></template></template></el-table></el-card>
        </el-tab-pane>
        <el-tab-pane label="资源归属" name="bindings">
          <div class="tab-actions"><span>绑定资产台账中已同步的云资源；自动发现结果必须确认后才参与成本分摊</span><div v-if="can('app:update')" class="action-set"><el-button :loading="matching" @click="autoMatch">自动发现</el-button><el-button type="primary" :icon="Plus" @click="bindingDialog=true">绑定资源</el-button></div></div>
          <el-card shadow="never"><el-table :data="bindings" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column label="云资源" min-width="210"><template #default="{row}"><AssetReference :resource-id="row.cloud_resource_id" :label="row.resource_name" /><div class="mono muted">{{row.cloud_type}} · {{row.resource_type}} · {{environmentName(row.environment_id)}}</div></template></el-table-column><el-table-column prop="region" label="地域" width="130"/><el-table-column prop="relation_role" label="业务角色" width="130"><template #default="{row}">{{row.relation_role||'—'}}</template></el-table-column><el-table-column prop="ownership_type" label="归属" width="110"/><el-table-column label="来源" width="110"><template #default="{row}"><el-tag size="small" effect="plain" :type="row.mapping_source==='name'?'success':'info'">{{sourceLabel(row.mapping_source)}}</el-tag></template></el-table-column><el-table-column label="比例" width="100"><template #default="{row}">{{(Number(row.allocation_ratio)*100).toFixed(0)}}%</template></el-table-column><el-table-column label="状态" width="110"><template #default="{row}"><el-tag :type="row.valid_to?'info':row.confidence==='confirmed'?'success':'warning'">{{row.valid_to?'已关闭':row.confidence==='confirmed'?'已确认':'待确认'}}</el-tag></template></el-table-column><el-table-column v-if="can('app:update')" v-bind="listColumns.action" label="操作" fixed="right"><template #default="{row}"><TableActions><el-button v-if="!row.valid_to&&row.confidence!=='confirmed'" text type="primary" @click="confirmResourceBinding(row)">确认</el-button><el-button v-if="!row.valid_to" text type="warning" @click="closeResourceBinding(row)">关闭</el-button></TableActions></template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.panel('bindings').error || pageQueryState.panel('bindings').loading" :error="pageQueryState.panel('bindings').error" :loading="pageQueryState.panel('bindings').loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂未绑定云资源"/></template></template></el-table></el-card>
        </el-tab-pane>
        <el-tab-pane label="资源对账" name="reconciliation">
          <div class="reconciliation-note">对账基于当前有效绑定和资源需求，不会修改资产台账中的云资源数据。</div>
          <el-card shadow="never"><el-table :data="reconciliation.items" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column prop="resource_type" label="资源类型" min-width="150"/><el-table-column prop="role" label="角色" width="150"><template #default="{row}">{{row.role||'—'}}</template></el-table-column><el-table-column prop="expected" label="期望" width="120"/><el-table-column prop="actual" label="实际" width="120"/><el-table-column label="结果" width="120"><template #default="{row}"><el-tag :type="row.state==='matched'?'success':'danger'">{{row.state==='matched'?'匹配':'缺失'}}</el-tag></template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.panel('reconciliation').error || pageQueryState.panel('reconciliation').loading" :error="pageQueryState.panel('reconciliation').error" :loading="pageQueryState.panel('reconciliation').loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="暂无资源需求，无法生成对账结果"/></template></template></el-table></el-card>
          <el-card shadow="never" class="unexpected-card"><template #header>未声明的已绑定资源</template><el-table :data="reconciliation.unexpected_resources" size="small"><el-table-column label="资源" min-width="200"><template #default="{row}"><AssetReference :resource-id="row.cloud_resource_id" :label="row.resource_name" /></template></el-table-column><el-table-column prop="resource_type" label="类型" width="130"/><el-table-column prop="cloud_type" label="云厂商" width="120"/><template #empty><ListEmptyState v-if="pageQueryState.panel('reconciliation').error || pageQueryState.panel('reconciliation').loading" :error="pageQueryState.panel('reconciliation').error" :loading="pageQueryState.panel('reconciliation').loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="没有未声明的绑定资源" :image-size="64"/></template></template></el-table></el-card>
        </el-tab-pane>
        <el-tab-pane v-if="can('finops:cost_read')" label="成本证据" name="costs">
          <div class="cost-summary">{{ costCycle }} 已匹配资源账单：<strong>{{ pageQueryState.display(money(appCost.total),'costs') }}</strong></div>
          <el-card shadow="never"><el-table :data="appCost.items" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column prop="resource_name" label="资源" min-width="180"/><el-table-column prop="resource_type" label="类型" width="110"/><el-table-column prop="product_name" label="产品" min-width="140"/><el-table-column prop="cloud_type" label="云厂商" width="110"/><el-table-column prop="region" label="地域" width="120"/><el-table-column prop="amount" label="账单金额" width="130" align="right"><template #default="{row}">{{ money(row.amount,row.currency) }}</template></el-table-column><template #empty><ListEmptyState v-if="pageQueryState.panel('costs').error || pageQueryState.panel('costs').loading" :error="pageQueryState.panel('costs').error" :loading="pageQueryState.panel('costs').loading" @retry="pageQueryState.retry" /><template v-else><el-empty description="尚无已匹配的资源级账单"/></template></template></el-table></el-card>
        </el-tab-pane>
      </el-tabs>
    </template>
    <el-empty v-else :description="pageQueryState.error ? '数据读取失败，请重新读取' : (&quot;请选择一个应用以维护其资源架构&quot;)" />

    <el-dialog v-model="componentDialog" title="新增服务组件" width="520px" destroy-on-close><el-form :model="componentForm" label-width="88px"><el-form-item label="名称" required><el-input v-model="componentForm.name"/></el-form-item><el-form-item label="编码" required><el-input v-model="componentForm.code"/></el-form-item><el-form-item label="类型"><el-select v-model="componentForm.component_type"><el-option label="服务" value="service"/><el-option label="前端" value="frontend"/><el-option label="数据" value="data"/><el-option label="中间件" value="middleware"/></el-select></el-form-item><el-form-item label="说明"><el-input v-model="componentForm.description" type="textarea" :rows="3"/></el-form-item></el-form><template #footer><el-button @click="componentDialog=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveComponent">保存</el-button></template></el-dialog>
    <el-dialog v-model="requirementDialog" title="新增资源需求" width="560px" destroy-on-close><el-form :model="requirementForm" label-width="88px"><el-form-item label="资源类型" required><el-select v-model="requirementForm.resource_type"><el-option v-for="item in resourceTypes" :key="item" :label="item" :value="item"/></el-select></el-form-item><el-form-item label="服务组件"><el-select v-model="requirementForm.application_service_id" clearable><el-option v-for="item in components" :key="item.id" :label="item.name" :value="item.id"/></el-select></el-form-item><el-form-item label="环境"><el-select v-model="requirementForm.environment_id" clearable><el-option v-for="item in environments" :key="item.id" :label="item.name" :value="item.id"/></el-select></el-form-item><el-form-item label="业务角色"><el-input v-model="requirementForm.role" placeholder="如 web、primary、cache"/></el-form-item><el-form-item label="期望数量"><el-input-number v-model="requirementForm.quantity" :min="1"/></el-form-item><el-form-item label="容量基线"><div class="capacity-row"><el-input-number v-model="requirementForm.cpu_cores" :min="0" placeholder="CPU 核"/><el-input-number v-model="requirementForm.memory_gb" :min="0" placeholder="内存 GB"/></div></el-form-item><el-form-item label="共享资源"><el-switch v-model="requirementForm.shared_allowed"/></el-form-item></el-form><template #footer><el-button @click="requirementDialog=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveRequirement">保存</el-button></template></el-dialog>
    <el-dialog v-model="bindingDialog" title="绑定云资源" width="600px" destroy-on-close><el-form :model="bindingForm" label-width="88px"><el-form-item label="云资源" required><el-select v-model="bindingForm.cloud_resource_id" filterable clearable placeholder="选择已同步的云资源"><el-option v-for="item in resources" :key="item.numeric_id" :label="`${item.name} (${item.meta?.resource_type || item.display_type})`" :value="item.numeric_id"><span>{{item.name}}</span><span class="option-meta">{{item.subtitle}}</span></el-option></el-select></el-form-item><el-form-item label="服务组件"><el-select v-model="bindingForm.application_service_id" clearable><el-option v-for="item in components" :key="item.id" :label="item.name" :value="item.id"/></el-select></el-form-item><el-form-item label="环境"><el-select v-model="bindingForm.environment_id" clearable><el-option v-for="item in environments" :key="item.id" :label="item.name" :value="item.id"/></el-select></el-form-item><el-form-item label="归属方式"><el-select v-model="bindingForm.ownership_type"><el-option label="专属" value="dedicated"/><el-option label="共享" value="shared"/><el-option label="平台公共" value="platform"/></el-select></el-form-item><el-form-item label="分摊比例"><el-input-number v-model="bindingForm.allocation_ratio" :min="0.01" :max="1" :step="0.1" :disabled="bindingForm.ownership_type==='platform'"/></el-form-item><el-form-item label="业务角色"><el-input v-model="bindingForm.relation_role"/></el-form-item></el-form><template #footer><el-button @click="bindingDialog=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveBinding">保存</el-button></template></el-dialog>
  </div>
</template>

<script setup>
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import { usePermission } from '@/composables/usePermission'
import { systemCosts } from '@/utils/business-links'
import { readCostContext } from '@/utils/finops-context'
import AssetReference from '@/components/common/AssetReference.vue'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import * as appApi from '@/api/applications'
import { autoMatchResourceBindings, closeBinding, confirmBinding, createBinding, createComponent, createRequirement, deleteComponent, deleteRequirement, getApplicationCostOverview, getReconciliation, listBindings, listComponents, listRequirements } from '@/api/finops'
import PageHeader from '@/components/common/PageHeader.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const { can } = usePermission()
const pageQueryState = usePageQuery()


const resourceTypes = ['ECS', 'RDS', 'REDIS', 'LB', 'OSS', 'VPC', 'EIP', 'K8S', 'DISK', 'DNS', 'SECURITY_GROUP']
const route = useRoute()
const router = useRouter()
const loading = ref(false), saving = ref(false), matching = ref(false)
const applications = ref([]), environments = ref([]), resources = ref([]), components = ref([]), requirements = ref([]), bindings = ref([])
const costCycle = computed(() => readCostContext(route.query).cycle)
const tabs = ['components', 'requirements', 'bindings', 'reconciliation']
if (can('finops:cost_read')) tabs.push('costs')
const applicationId = computed({
  get() {
    const raw = route.query.app_id
    if (raw === undefined) return applications.value[0]?.id ?? null
    return applications.value.find(app => String(app.id) === raw)?.id ?? null
  },
  set(value) { router.replace({query: {...route.query, app_id: String(value)}}) },
})
const tab = computed({
  get: () => tabs.includes(route.query.tab) ? route.query.tab : 'components',
  set(value) { router.replace({query: {...route.query, app_id: String(applicationId.value), tab: value}}) },
})
const reconciliation = reactive({ items: [], unexpected_resources: [] })
const appCost = reactive({ total: 0, items: [] })
const componentDialog = ref(false), requirementDialog = ref(false), bindingDialog = ref(false)
const componentForm = reactive({ code: '', name: '', component_type: 'service', description: '' })
const requirementForm = reactive({ application_service_id: null, environment_id: null, resource_type: 'ECS', role: '', quantity: 1, cpu_cores: 0, memory_gb: 0, shared_allowed: false })
const bindingForm = reactive({ cloud_resource_id: null, application_service_id: null, environment_id: null, ownership_type: 'dedicated', allocation_ratio: 1, relation_role: '' })
const selectedApplication = computed(() => applications.value.find(item => item.id === applicationId.value))
const activeBindings = computed(() => bindings.value.filter(item => !item.valid_to && item.confidence === 'confirmed'))
const missingCount = computed(() => reconciliation.items.filter(item => item.state === 'missing').length)
const componentName = id => components.value.find(item => item.id === id)?.name || '—'
const environmentName = id => environments.value.find(item => item.id === id)?.name || '—'
const money = (value, currency = 'CNY') => `${currency === 'CNY' ? '¥' : `${currency} `}${Number(value || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
function reset(form, values) { Object.assign(form, values) }
async function loadData(){
  if(!applicationId.value)return
  const id=applicationId.value
  loading.value=true
  const listReader=(key,fetcher,target)=>pageQueryState.run(key,async current=>{target.value=[];const result=await fetcher();if(current())target.value=Array.isArray(result)?result:result?.items||[]})
  try{await Promise.allSettled([
    listReader('environments',()=>appApi.listApplicationEnvironments(id,{page:1,page_size:200}),environments),
    listReader('components',()=>listComponents(id),components),
    listReader('requirements',()=>listRequirements(id),requirements),
    listReader('bindings',()=>listBindings(id),bindings),
    pageQueryState.run('reconciliation',async current=>{Object.assign(reconciliation,{items:[],unexpected_resources:[]});const result=await getReconciliation(id);if(current())Object.assign(reconciliation,result||{})}),
    can('finops:cost_read') && pageQueryState.run('costs',async current=>{Object.assign(appCost,{total:null,items:[]});const result=await getApplicationCostOverview(id, { billing_cycle: costCycle.value });if(!result||result.total==null)throw new Error('Missing cost summary');if(current())Object.assign(appCost,result)}),
  ])}finally{loading.value=false}
}
async function loadInitial() {
  return pageQueryState.run("loadInitial", async (_isCurrentQuery) => {
applications.value=[];resources.value=[]


  loading.value = true
  try {
    const appData = await appApi.listAllApplications()
 if (!_isCurrentQuery()) return;

    applications.value = appData.items || []
  } finally { loading.value = false }

  })
}
async function saveComponent() { if (!componentForm.name || !componentForm.code) return ElMessage.warning('请填写组件名称和编码'); saving.value = true; try { await createComponent(applicationId.value, componentForm); componentDialog.value = false; reset(componentForm, { code: '', name: '', component_type: 'service', description: '' }); await loadData(); ElMessage.success('服务组件已创建') } finally { saving.value = false } }
async function saveRequirement() { saving.value = true; try { const {cpu_cores,memory_gb,...base}=requirementForm; await createRequirement(applicationId.value, {...base,capacity_baseline:(cpu_cores||memory_gb)?{cpu_cores,memory_gb}:null}); requirementDialog.value = false; reset(requirementForm, { application_service_id: null, environment_id: null, resource_type: 'ECS', role: '', quantity: 1, cpu_cores: 0, memory_gb: 0, shared_allowed: false }); await loadData(); ElMessage.success('资源需求已创建') } finally { saving.value = false } }
async function saveBinding() { if (!bindingForm.cloud_resource_id) return ElMessage.warning('请选择云资源'); saving.value = true; try { const payload = { ...bindingForm, relation_role: bindingForm.relation_role || null, allocation_ratio: bindingForm.ownership_type === 'platform' ? 1 : bindingForm.allocation_ratio }; await createBinding(applicationId.value, payload); bindingDialog.value = false; reset(bindingForm, { cloud_resource_id: null, application_service_id: null, environment_id: null, ownership_type: 'dedicated', allocation_ratio: 1, relation_role: '' }); await loadData(); ElMessage.success('云资源已绑定') } finally { saving.value = false } }
async function autoMatch() { matching.value = true; try { const result = await autoMatchResourceBindings({ application_id: applicationId.value }); const issues = []; if (result.ambiguous) issues.push(`${result.ambiguous} 条多应用冲突`); if (result.invalid_patterns) issues.push(`${result.invalid_patterns} 条非法历史规则`); if (result.timed_out_patterns) issues.push(`${result.timed_out_patterns} 条规则执行超时`); const message = `发现 ${result.created || 0} 条待确认归属${issues.length ? `；${issues.join('，')}，请查看审计记录并细化规则` : ''}`; if (issues.length) ElMessage.warning({message,duration:6000}); else ElMessage.success(message); await loadData() } finally { matching.value = false } }
const sourceLabel = (s) => ({ name: '名称规则', tag: '标签', rule: '规则', inferred: '名称推断', manual: '手动' }[s] || s || '手动')
async function confirmResourceBinding(row) { await ElMessageBox.confirm(`确认“${row.resource_name}”归属当前应用并参与成本分摊？`, '确认资源归属', { type: 'warning' }); await confirmBinding(applicationId.value, row.id); await loadData(); ElMessage.success('资源归属已确认') }
async function removeComponent(row) { await ElMessageBox.confirm(`删除组件“${row.name}”后，关联的需求和绑定会失去组件关联。`, '删除组件', { type: 'warning' }); await deleteComponent(applicationId.value, row.id); await loadData(); ElMessage.success('组件已删除') }
async function removeRequirement(row) { await ElMessageBox.confirm('确认删除这条资源需求？', '删除资源需求', { type: 'warning' }); await deleteRequirement(applicationId.value, row.id); await loadData(); ElMessage.success('资源需求已删除') }
async function closeResourceBinding(row) { await ElMessageBox.confirm(`关闭“${row.resource_name}”的归属关系？历史成本记录会保留。`, '关闭资源绑定', { type: 'warning' }); await closeBinding(applicationId.value, row.id); await loadData(); ElMessage.success('资源绑定已关闭') }
watch(() => bindingForm.ownership_type, value => { if (value === 'dedicated') bindingForm.allocation_ratio = 1 })
watch([applicationId, costCycle], loadData)
watch(bindingDialog, open => {
  if (!open) return
  pageQueryState.run('candidates', async current => {
    resources.value = []
    const data = await appApi.listResourceCandidates({target_type: 'cloud_resource', page: 1, page_size: 200})
    if (current()) resources.value = data.items || []
  })
})
onMounted(loadInitial)
</script>

<style scoped>
.architecture-page{display:flex;flex-direction:column;gap:16px}.control-strip{display:flex;align-items:center;gap:14px;padding:13px 16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}.application-select{width:360px;max-width:100%}.system-context,.muted,.reconciliation-note{font-size:12px;color:var(--text-tertiary)}.architecture-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.architecture-metrics>div{display:flex;flex-direction:column;gap:8px;padding:14px 16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}.architecture-metrics span{font-size:12px;color:var(--text-secondary)}.architecture-metrics strong{font-size:24px;color:var(--txt-strong)}.architecture-metrics .warning{color:var(--color-warning)}.tab-actions{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 14px;font-size:13px;color:var(--text-secondary)}.unexpected-card{margin-top:14px}.option-meta{float:right;margin-left:12px;color:var(--text-tertiary);font-size:12px}@media(max-width:720px){.control-strip,.tab-actions{align-items:flex-start;flex-direction:column}.application-select{width:100%}.architecture-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}}
.action-set{display:flex;gap:8px}.cost-summary{margin:0 0 14px;color:var(--text-secondary);font-size:13px}.cost-summary strong{color:var(--color-success);font-size:18px}
.capacity-row{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;width:100%}
</style>
