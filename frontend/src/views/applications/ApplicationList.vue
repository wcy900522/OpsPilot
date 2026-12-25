<template>
  <ListWorkbench class="app-center-page" title="应用管理" description="按业务、部门与生命周期管理应用，进入环境与资源架构。" icon="Box" :total="total" :count="applications.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadApplications">
    <template #actions><el-button type="primary" :icon="Plus" v-if="can('app:create')" :disabled="!!query.business_system_id && systemsLoading" @click="openCreate">新增应用</el-button></template>
    <template #summary>
    <div class="summary-grid">
      <button
        v-for="card in summaryCards"
        :key="card.key"
        class="summary-card"
        :class="{ active: card.status === query.status }"
        :aria-pressed="card.status === query.status"
        type="button"
        @click="applyStatus(card.status)"
      >
        <span class="summary-label">{{ card.label }}</span>
        <span class="summary-value">{{ card.value }}</span>
      </button>
    </div>

    </template>
    <template #filters>
        <el-input
          v-model="query.keyword"
          placeholder="应用名称 / 编码 / 部门 / 业务线"
          aria-label="搜索应用"
          :prefix-icon="Search"
          clearable
          class="list-filter-search"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select :model-value="query.business_system_id" aria-label="筛选业务系统" placeholder="业务系统" filterable clearable @change="selectSystem">
          <el-option v-for="item in businessSystems" :key="item.id" :label="item.name" :value="item.id" />
        </el-select>
        <el-select v-model="query.status" aria-label="应用状态" placeholder="状态" clearable @change="applyFilters">
          <el-option label="启用" value="active" />
          <el-option label="停用" value="inactive" />
          <el-option label="归档" value="archived" />
        </el-select>
        <el-input v-model="query.business_line" aria-label="应用业务线" placeholder="业务线" clearable @keyup.enter="applyFilters" />
        <el-input v-model="query.department" aria-label="应用部门" placeholder="部门" @keyup.enter="applyFilters" />
        <div class="list-filter-actions"><el-button :icon="RefreshLeft" @click="resetFilters">重置</el-button>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button></div>
    </template>
      <el-table class="list-data-table" scrollbar-always-on v-loading="loading" :data="applications" stripe :max-height="640" @row-click="openDetail">
        <el-table-column v-bind="listColumns.name" label="应用">
          <template #default="{ row }">
            <div class="app-name list-text-line" :title="row.name">{{ row.name }}</div>
            <div class="mono text-muted list-text-line" :title="row.code">{{ row.code }}</div>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status" :label="appStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column prop="business_line" label="业务线" width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.business_line || '—' }}</template>
        </el-table-column>
        <el-table-column label="业务系统" width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ systemName(row.business_system_id) }}</template>
        </el-table-column>
        <el-table-column prop="department" label="部门" width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.department || '—' }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.person" label="负责人">
          <template #default="{ row }">{{ row.owner_name || `用户 ${row.owner_id}` }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="等级">
          <template #default="{ row }">{{ row.level || '—' }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.quantity" label="环境 / 资源">
          <template #default="{ row }">
            <span>{{ row.environment_count }}</span>
            <span class="text-muted"> / {{ row.resource_count }}</span>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.location" label="访问地址">
          <template #default="{ row }">
            <a v-if="row.access_url" :href="row.access_url" target="_blank" rel="noreferrer">{{ row.access_url }}</a>
            <span v-else class="text-muted">—</span>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" label="更新时间">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column v-bind="listColumns.actionWide" :width="228" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :max="2" :actions="appActions(row)" />
          </template>
        </el-table-column>
        <template #empty>
          <ListEmptyState :loading="loading" :error="error" :filtered="hasFilters" title="暂无应用数据" description="创建应用后，可维护环境、资源归属与业务信息。" @retry="loadApplications" @reset="resetFilters" />
        </template>
      </el-table>

    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="onSizeChange" /></template>
    <template #overlays>
    <el-drawer v-model="detailVisible" title="应用详情" size="min(760px, 100vw)" destroy-on-close>
      <template v-if="selectedApp">
        <div class="detail-title">
          <span>{{ selectedApp.name }}</span>
          <StatusTag :status="selectedApp.status" :label="appStatusLabel(selectedApp.status)" />
        </div>
        <el-tabs v-model="detailTab" class="detail-tabs">
        <el-tab-pane v-if="can('knowledge:read')" label="文档与知识" name="knowledge"><KnowledgeRelated v-if="detailTab === 'knowledge'" kind="application" :target-id="selectedApp.id" /></el-tab-pane>

        <el-tab-pane label="基本信息" name="overview"><el-descriptions :column="1" border size="small" class="detail-desc">
          <el-descriptions-item label="应用编码"><span class="mono">{{ selectedApp.code }}</span></el-descriptions-item>
          <el-descriptions-item label="负责人">{{ selectedApp.owner_name || `用户 ${selectedApp.owner_id}` }}</el-descriptions-item>
          <el-descriptions-item label="业务线">{{ selectedApp.business_line || '—' }}</el-descriptions-item>
          <el-descriptions-item label="业务系统">{{ systemName(selectedApp.business_system_id) }}</el-descriptions-item>
          <el-descriptions-item label="部门">{{ selectedApp.department || '—' }}</el-descriptions-item>
          <el-descriptions-item label="成本中心">{{ selectedApp.cost_center_code || '—' }}</el-descriptions-item>
          <el-descriptions-item label="重要级别">{{ selectedApp.criticality || 'standard' }}</el-descriptions-item>
          <el-descriptions-item label="生命周期">{{ selectedApp.lifecycle_status || 'active' }}</el-descriptions-item>
          <el-descriptions-item label="服务类型">{{ selectedApp.service_type || '—' }}</el-descriptions-item>
          <el-descriptions-item label="应用等级">{{ selectedApp.level || '—' }}</el-descriptions-item>
          <el-descriptions-item label="Git 仓库">{{ selectedApp.git_repo || '—' }}</el-descriptions-item>
          <el-descriptions-item label="访问地址">{{ selectedApp.access_url || '—' }}</el-descriptions-item>
          <el-descriptions-item label="环境数量">{{ selectedApp.environment_count }}</el-descriptions-item>
          <el-descriptions-item label="绑定资源">{{ selectedApp.resource_count }}</el-descriptions-item>
          <el-descriptions-item label="名称匹配规则">
            <template v-if="Array.isArray(selectedApp.tags?.name_patterns) && selectedApp.tags.name_patterns.length">
              <el-tag v-for="p in selectedApp.tags.name_patterns" :key="p" size="small" class="pattern-tag">{{ p }}</el-tag>
            </template>
            <span v-else>—</span>
          </el-descriptions-item>
          <el-descriptions-item label="描述">{{ selectedApp.description || '—' }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatTime(selectedApp.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(selectedApp.updated_at) }}</el-descriptions-item>
        </el-descriptions></el-tab-pane>
        <el-tab-pane label="资源架构" name="architecture"><el-alert v-if="detailErrors.reconciliation" :title="detailErrors.reconciliation" type="warning" show-icon :closable="false" class="detail-alert" /><div class="drawer-command"><span>查看期望组件、实际绑定和资源对账。</span><el-button type="primary" :icon="Connection" @click="goArchitecture(selectedApp)">打开资源架构</el-button></div><el-table :data="appReconciliation.items" size="small"><el-table-column prop="resource_type" label="资源类型"/><el-table-column prop="expected" label="期望" width="90"/><el-table-column prop="actual" label="实际" width="90"/><el-table-column label="结果" width="100"><template #default="{row}"><el-tag :type="row.state==='matched'?'success':'danger'">{{row.state==='matched'?'匹配':'缺失'}}</el-tag></template></el-table-column><template #empty><el-empty :description="detailLoading ? '正在读取详情' : detailErrors.reconciliation ? '数据暂不可用' : '暂无资源需求'" :image-size="64"/></template></el-table></el-tab-pane>
        <el-tab-pane label="成本分析" name="cost"><el-alert v-if="detailErrors.cost" :title="detailErrors.cost" type="warning" show-icon :closable="false" class="detail-alert" /><section class="drawer-metrics"><div><span>当月成本</span><strong>{{ detailLoading || detailErrors.cost ? '—' : money(appCost.total,appCost.currency || 'CNY') }}</strong></div><div><span>账单资源</span><strong>{{ detailLoading || detailErrors.cost ? '—' : appCost.resource_count ?? '—' }}</strong></div></section><el-table :data="appCost.items" size="small"><el-table-column prop="resource_name" label="资源" min-width="160"/><el-table-column prop="product_name" label="产品" min-width="130"/><el-table-column prop="amount" label="金额" width="110" align="right"/><template #empty><el-empty :description="detailLoading ? '正在读取详情' : detailErrors.cost ? '数据暂不可用' : '暂无资源级成本'" :image-size="64"/></template></el-table></el-tab-pane>
        <el-tab-pane label="资源效率" name="efficiency"><el-alert v-if="detailErrors.efficiency" :title="detailErrors.efficiency" type="warning" show-icon :closable="false" class="detail-alert" /><el-table :data="appEfficiency" size="small"><el-table-column prop="name" label="资源" min-width="160"/><el-table-column prop="type" label="发现" min-width="150"/><el-table-column prop="evidence" label="证据" min-width="220"/><template #empty><el-empty :description="detailLoading ? '正在读取详情' : detailErrors.efficiency ? '数据暂不可用' : '暂无效率发现'" :image-size="64"/></template></el-table></el-tab-pane>
        <el-tab-pane label="优化建议" name="recommendations"><el-alert v-if="detailErrors.recommendations" :title="detailErrors.recommendations" type="warning" show-icon :closable="false" class="detail-alert" /><el-table :data="appRecommendations" size="small"><el-table-column prop="title" label="建议" min-width="220"/><el-table-column prop="estimated_monthly_saving" label="预估节省" width="110"/><el-table-column prop="status" label="状态" width="100"/><template #empty><el-empty :description="detailLoading ? '正在读取详情' : detailErrors.recommendations ? '数据暂不可用' : '暂无优化建议'" :image-size="64"/></template></el-table></el-tab-pane>
        </el-tabs>
        <p v-if="detailLoading" class="detail-loading" role="status">正在读取应用的资源与成本详情…</p>
      </template>
    </el-drawer>

    <el-dialog v-model="formVisible" :title="editingId ? '编辑应用' : '新增应用'" width="720px" destroy-on-close>
      <el-form class="grouped-form" ref="formRef" :model="form" :rules="rules" label-position="top">
        <h3 class="form-section-title">基本信息与归属</h3>
        <el-row :gutter="16">
          <el-col :xs="24" :sm="12">
            <el-form-item label="应用名称" prop="name">
              <el-input v-model="form.name" maxlength="128" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="应用编码" prop="code">
              <el-input v-model="form.code" maxlength="128" :disabled="!!editingId" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="业务线">
              <el-input v-model="form.business_line" maxlength="128" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="负责人"><UserPicker v-model="form.owner_id" /></el-form-item>
          </el-col>
          <el-col :span="24">
            <el-form-item label="业务系统">
              <el-select @change="inheritSystemDefaults" v-model="form.business_system_id" clearable filterable placeholder="选择业务系统">
                <el-option v-for="item in businessSystems" :key="item.id" :label="item.name" :value="item.id" />
              </el-select>
              <span class="field-note">选择后补全空的归属字段，已有值保留；后续主数据变更不会覆盖应用。</span>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="部门">
              <el-input v-model="form.department" maxlength="128" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="成本中心">
              <el-input v-model="form.cost_center_code" maxlength="128" />
            </el-form-item>
          </el-col>
          <el-col :span="24"><h3 class="form-section-title">服务分级与生命周期</h3></el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="服务类型">
              <el-select v-model="form.service_type" clearable>
                <el-option label="前端" value="frontend" />
                <el-option label="后端" value="backend" />
                <el-option label="网关" value="gateway" />
                <el-option label="定时任务" value="job" />
                <el-option label="数据服务" value="data" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="应用等级">
              <el-select v-model="form.level" clearable>
                <el-option label="核心" value="core" />
                <el-option label="重要" value="important" />
                <el-option label="普通" value="normal" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="业务重要级别">
              <el-select v-model="form.criticality">
                <el-option label="低" value="low" />
                <el-option label="标准" value="standard" />
                <el-option label="高" value="high" />
                <el-option label="核心" value="critical" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12"><el-form-item label="生命周期"><el-select v-model="form.lifecycle_status"><el-option label="启用" value="active"/><el-option label="停用" value="inactive"/><el-option label="归档" value="archived"/></el-select></el-form-item></el-col>
          <el-col :span="24"><h3 class="form-section-title">访问与资源关联</h3></el-col>
          <el-col :xs="24">
            <el-form-item label="Git 仓库">
              <el-input v-model="form.git_repo" maxlength="255" />
            </el-form-item>
          </el-col>
          <el-col :xs="24">
            <el-form-item label="访问地址">
              <el-input v-model="form.access_url" maxlength="512" placeholder="https://example.com" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="状态" prop="status">
              <el-select v-model="form.status">
                <el-option label="启用" value="active" />
                <el-option label="停用" value="inactive" />
                <el-option label="归档" value="archived" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24">
            <el-form-item label="名称匹配规则" prop="name_patterns">
              <el-select
                v-model="form.name_patterns"
                multiple
                filterable
                allow-create
                default-first-option
                :reserve-keyword="false"
                :multiple-limit="50"
                class="full-width"
                placeholder="回车添加，如 AI-Tools、AI-Tools*、*payment*、re:^svc-.*"
              />
              <div class="form-hint">按资源名称（instance_name）自动归属到本应用，适配不支持标签的云（京东/百度）。最多 50 条、每条 256 字符；支持精确、前缀 <code>AI-Tools*</code>、包含 <code>*payment*</code>、正则 <code>re:^svc-.*</code>，均不区分大小写。正则由后端强制超时保护。</div>
            </el-form-item>
          </el-col>
          <el-col :xs="24">
            <el-form-item label="描述">
              <el-input v-model="form.description" type="textarea" :rows="3" maxlength="2000" show-word-limit />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button v-if="can('app:update')" :loading="saving" @click="saveApplication(true)">保存并绑定资源</el-button>
        <el-button type="primary" :loading="saving" @click="saveApplication()">保存</el-button>
      </template>
    </el-dialog>
    </template>
  </ListWorkbench>
</template>

<script setup>
import { applicationBindings, systemCosts, systemId } from '@/utils/business-links'
import { listColumns } from '@/components/common/listColumns'
import { usePermission } from '@/composables/usePermission'
const {can}=usePermission()
import UserPicker from '@/components/common/UserPicker.vue'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import KnowledgeRelated from '@/components/knowledge/KnowledgeRelated.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, RefreshLeft, Search, Edit, Management, Position, Connection, Delete } from '@element-plus/icons-vue'

import * as appApi from '@/api/applications'
import { listBusinessSystems } from '@/api/finops'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import { useListQuery } from '@/composables/useListQuery'
import { money } from '@/utils/finops-format'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import { formatTime } from '@/utils/format'

const router = useRouter()
const route = useRoute()

const saving = ref(false)
const systemsLoading = ref(true)
const businessSystems = ref([])
const selectedApp = ref(null)
const detailTab = ref('overview')
const detailLoading = ref(false)
const detailErrors = reactive({cost:'',reconciliation:'',efficiency:'',recommendations:''})
let detailVersion = 0
const appCost = reactive({ items: [] })
const appReconciliation = reactive({ items: [] })
const appEfficiency = ref([])
const appRecommendations = ref([])
const detailVisible = ref(false)
const formVisible = ref(false)
const editingId = ref(null)
const formRef = ref()

const {query,rows:applications,total,loading,error,observedAt,loadData:loadApplications,applyFilters,resetFilters:resetQuery,changePage,changePageSize:onSizeChange}=useListQuery(appApi.listApplications,{
  page: 1,
  page_size: 20,
  keyword: '',
  status: '',
  business_line: '',
  owner_id:null,
  business_system_id: null,
  department: '',
  cost_center_code: '',
})
function selectSystem(id) {
  router.replace({ query: { ...route.query, business_system_id: id || undefined } })
}
function resetFilters() {
  if (route.query.business_system_id) selectSystem(null)
  resetQuery()
}
watch(() => route.query.business_system_id, (raw) => {
  const id = systemId(raw)
  if (route.name !== 'Applications' || query.business_system_id === id) return
  query.business_system_id = id
  applyFilters()
})
query.business_system_id = systemId(route.query.business_system_id)
const hasFilters = computed(() => !!(query.business_system_id || query.keyword || query.status || query.business_line || query.department))

const form = reactive({
  name: '',
  code: '',
  business_line: '',
  department: '',
  service_type: '',
  level: '',
  criticality: 'standard',
  lifecycle_status: 'active',
  git_repo: '',
  access_url: '',
  status: 'active',
  description: '',
  name_patterns: [],
  tags: null,
})

const normalizeNamePatterns = (patterns) => {
  const seen = new Set()
  return (patterns || []).map((item) => String(item).trim()).filter((pattern) => {
    const key = pattern.toLocaleLowerCase()
    if (!pattern || seen.has(key)) return false
    seen.add(key)
    return true
  })
}

const validateNamePatterns = (_rule, value, callback) => {
  const patterns = normalizeNamePatterns(value)
  if (patterns.length > 50) return callback(new Error('每个应用最多配置 50 条名称匹配规则'))
  const tooLong = patterns.find((pattern) => pattern.length > 256)
  if (tooLong) return callback(new Error('单条名称匹配规则不能超过 256 个字符'))
  const unsafe = patterns.find((pattern) => /^[*?]+$/.test(pattern) || /^re:\s*$/.test(pattern))
  if (unsafe) return callback(new Error('不允许全量通配符或空正则规则'))
  callback()
}

const rules = {
  name: [{ required: true, message: '应用名称不能为空', trigger: 'blur' }],
  code: [
    { required: true, message: '应用编码不能为空', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9_.-]+$/, message: '仅支持字母、数字、点、下划线和中划线', trigger: 'blur' },
  ],
  status: [{ required: true, message: '请选择状态', trigger: 'change' }],
  name_patterns: [{ validator: validateNamePatterns, trigger: 'change' }],
}

const summaryCards = computed(() => {
  const totalCount = total.value
  // 注意：状态明细只能统计当前页数据（后端未提供聚合），故标注「当前页」避免误导。
  const active = applications.value.filter((item) => item.status === 'active').length
  const inactive = applications.value.filter((item) => item.status === 'inactive').length
  const archived = applications.value.filter((item) => item.status === 'archived').length
  return [
    { key: 'all', label: '结果总数', value: error.value || totalCount == null ? '—' : totalCount, status: '' },
    { key: 'active', label: '启用 (当前页)', value: error.value || !observedAt.value ? '—' : active, status: 'active' },
    { key: 'inactive', label: '停用 (当前页)', value: error.value || !observedAt.value ? '—' : inactive, status: 'inactive' },
    { key: 'archived', label: '归档 (当前页)', value: error.value || !observedAt.value ? '—' : archived, status: 'archived' },
  ]
})

const appStatusLabel = (status) => ({
  active: '启用',
  inactive: '停用',
  archived: '归档',
}[status] || status || '未知')
const systemName = (id) => businessSystems.value.find((item) => item.id === id)?.name || '—'

const loadBusinessSystems = async () => {
  try {
    businessSystems.value = await listBusinessSystems()
  } catch {
    businessSystems.value = []
    ElMessage.warning('业务系统加载失败，请刷新页面后重试')
  } finally {
    systemsLoading.value = false
  }
}

const applyStatus = (status) => {
  query.status = status
  applyFilters()
}

// Only replace fields filled automatically during this form session.
const inherited = new Map()
const inheritSystemDefaults = () => {
  const system=businessSystems.value.find(item=>item.id===form.business_system_id)
  for (const field of ['department', 'business_line', 'cost_center_code']) {
    if (form[field] && form[field] !== inherited.get(field)) continue
    form[field] = system?.[field] || ''
    inherited.set(field, form[field])
  }
}
const resetForm = () => {
  Object.assign(form, {
    name: '',
    code: '',
    business_line: '',
    owner_id:null,
  business_system_id: null,
    department: '',
    cost_center_code: '',
    service_type: '',
    level: '',
    criticality: 'standard',
    lifecycle_status: 'active',
    git_repo: '',
    access_url: '',
    status: 'active',
    description: '',
    name_patterns: [],
    tags: null,
  })
}

const openCreate = () => {
  editingId.value = null
  resetForm()
  inherited.clear()
  if (query.business_system_id) {
    if (!businessSystems.value.some(item => item.id === query.business_system_id)) {
      return ElMessage.warning('当前业务系统不可用，请重新选择')
    }
    form.business_system_id = query.business_system_id
    inheritSystemDefaults()
  }
  formVisible.value = true
}

const openEdit = (row) => {
  inherited.clear()
  editingId.value = row.id
  Object.assign(form, {
    name: row.name || '',
    code: row.code || '',
    business_line: row.business_line || '',
    owner_id:row.owner_id,
    business_system_id: row.business_system_id || null,
    department: row.department || '',
    cost_center_code: row.cost_center_code || '',
    service_type: row.service_type || '',
    level: row.level || '',
    criticality: row.criticality || 'standard',
    lifecycle_status: row.lifecycle_status || 'active',
    git_repo: row.git_repo || '',
    access_url: row.access_url || '',
    status: row.status || 'active',
    description: row.description || '',
    name_patterns: Array.isArray(row.tags?.name_patterns) ? [...row.tags.name_patterns] : [],
    tags: row.tags || null,
  })
  formVisible.value = true
}

const payloadFromForm = () => ({
  name: form.name.trim(),
  code: form.code.trim(),
  business_line: form.business_line.trim() || null,
  owner_id:form.owner_id||null,
  business_system_id: form.business_system_id || null,
  department: form.department.trim() || null,
  cost_center_code: form.cost_center_code.trim() || null,
  service_type: form.service_type || null,
  level: form.level || null,
  criticality: form.criticality,
  lifecycle_status: form.lifecycle_status,
  git_repo: form.git_repo.trim() || null,
  access_url: form.access_url.trim() || null,
  status: form.status,
  description: form.description.trim() || null,
  tags: buildTags(),
})

// Merge the name-match patterns into the free-form tags dict without clobbering
// other rule keys (cloud_account_ids/project_ids/…); send null when nothing set.
const buildTags = () => {
  const base = { ...(form.tags || {}) }
  const patterns = normalizeNamePatterns(form.name_patterns)
  if (patterns.length) base.name_patterns = patterns
  else delete base.name_patterns
  return Object.keys(base).length ? base : null
}

const saveApplication = async (bind = false) => {
  if (saving.value) return
  await formRef.value?.validate()
  saving.value = true
  try {
    let id = editingId.value
    if (id) {
      await appApi.updateApplication(editingId.value, payloadFromForm())
      ElMessage.success('应用更新成功')
    } else {
      id = (await appApi.createApplication(payloadFromForm())).id
      ElMessage.success('应用创建成功')
    }
    formVisible.value = false
    if (bind && id) return router.push(applicationBindings(id))
    if (query.business_system_id && query.business_system_id !== form.business_system_id) {
      selectSystem(form.business_system_id)
    } else {
      loadApplications()
    }
  } finally {
    saving.value = false
  }
}

const removeApplication = async (row) => {
  await ElMessageBox.confirm(`确定删除应用 "${row.name}" 吗？关联环境和绑定关系会同步删除。`, '删除应用', {
    type: 'warning',
    confirmButtonText: '删除',
    cancelButtonText: '取消',
  })
  await appApi.deleteApplication(row.id)
  ElMessage.success('应用删除成功')
  loadApplications()
}

const openDetail = async (row) => {
  const version = ++detailVersion
  detailLoading.value = true
  Object.keys(detailErrors).forEach(key => { detailErrors[key] = '' })
  selectedApp.value = row
  detailTab.value = 'overview'
  detailVisible.value = true
  // 切换详情前先清空目标 ref，避免面板残留上一条应用的数据。
  for (const key of Object.keys(appCost)) delete appCost[key]
  appCost.items = []
  for (const key of Object.keys(appReconciliation)) delete appReconciliation[key]
  appReconciliation.items = []
  appEfficiency.value = []
  appRecommendations.value = []
  // Independent requests keep failures visible without blocking the other detail tabs.
  const [cost, reconciliation, efficiency, recommendations] = await Promise.allSettled([
    appApi.getApplicationCostOverview(row.id),
    appApi.getApplicationResourceReconciliation(row.id),
    appApi.getApplicationEfficiency(row.id),
    appApi.getApplicationRecommendations(row.id),
  ])
  if(version !== detailVersion)return
  detailLoading.value = false
  for(const [key,result] of [['cost',cost],['reconciliation',reconciliation],['efficiency',efficiency],['recommendations',recommendations]]) {
    if(result.status === 'rejected')detailErrors[key] = result.reason?.response?.status === 403 ? '当前账号无权查看本项详情。' : '本项详情读取失败，请重新打开应用详情重试。'
  }
  if (cost.status === 'fulfilled') Object.assign(appCost, cost.value)
  if (reconciliation.status === 'fulfilled') Object.assign(appReconciliation, reconciliation.value)
  if (efficiency.status === 'fulfilled') appEfficiency.value = efficiency.value || []
  if (recommendations.status === 'fulfilled') appRecommendations.value = recommendations.value || []
}

// Deep links from knowledge retain the application's existing authorization.
watch(() => route.query.app_id, async raw => {
  if (!raw || !/^[1-9]\d*$/.test(String(raw))) return
  try {
    const app = await appApi.getApplication(Number(raw))
    await openDetail(app)
    if (route.query.tab === 'knowledge') detailTab.value = 'knowledge'
  } catch { detailVisible.value = false }
}, { immediate: true })

const goEnvironments = (row) => {
  router.push({ name: 'Environments', query: { app_id: row.id } })
}

const goTopology = (row) => {
  router.push({ name: 'Topology', query: { app_id: row.id } })
}

const goArchitecture = (row) => {
  router.push({ name: 'ApplicationArchitecture', query: { app_id: row.id } })
}

const appActions = (row) => [
  { label: '编辑', show: can('app:update'), icon: Edit, type: 'primary', pinned: true, onClick: () => openEdit(row) },
  { label: '资源归属', onClick: () => router.push(applicationBindings(row.id)) },
  { label: '系统成本', show: !!row.business_system_id && can('finops:cost_read'), onClick: () => router.push(systemCosts(row.business_system_id)) },
  { label: '环境', icon: Management, type: 'info', onClick: () => goEnvironments(row) },
  { label: '资源架构', icon: Connection, type: 'success', onClick: () => goArchitecture(row) },
  { label: '拓扑', icon: Position, type: 'success', onClick: () => goTopology(row) },
  { label: '删除', show: can('app:delete'), icon: Delete, type: 'danger', divided: true, onClick: () => removeApplication(row) },
]

onMounted(async () => {
  await Promise.all([loadBusinessSystems(), loadApplications()])
})
</script>

<style scoped>
.detail-alert{margin:8px 0 14px}.detail-loading{padding:14px 0;font-size:13px;color:var(--text-secondary)}

.app-center-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.full-width { width: 100%; }
.form-hint { margin-top: 6px; font-size: 12px; line-height: 1.5; color: var(--text-secondary); }
.form-hint code { padding: 0 4px; border-radius: 4px; background: var(--bg-container); font-family: var(--font-mono, monospace); }
.pattern-tag { margin: 0 6px 6px 0; }
.drawer-command{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px;color:var(--text-secondary);font-size:13px}.drawer-metrics{display:grid;grid-template-columns:repeat(2,1fr);gap:1px;margin-bottom:14px;background:var(--border-color)}.drawer-metrics>div{padding:14px;background:var(--bg-container)}.drawer-metrics span,.drawer-metrics strong{display:block}.drawer-metrics span{color:var(--text-secondary);font-size:12px}.drawer-metrics strong{margin-top:6px;font-size:22px;font-variant-numeric:tabular-nums}.detail-tabs{margin-top:12px}.drawer-metrics strong{overflow-wrap:anywhere;font-family:var(--font-mono)}.drawer-command{flex-wrap:wrap}.detail-title{overflow-wrap:anywhere}.summary-card{border-radius:var(--radius-card);transition:border-color var(--motion-fast),background var(--motion-fast)}.summary-card:hover{background:var(--surface-hover)}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}
.summary-card {
  min-height: 82px;
  padding: 14px 16px;
  text-align: left;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
  color: var(--txt-strong);
  cursor: pointer;
}
.summary-card.active {
  border-color: var(--color-primary);
  background: color-mix(in srgb, var(--color-primary) 10%, var(--bg-container));
}
.summary-label,
.summary-value {
  display: block;
}
.summary-label {
  color: var(--text-secondary);
  font-size: 13px;
}
.summary-value {
  margin-top: 10px;
  font-size: 26px;
  font-weight: 700;
}
.app-name {
  color: var(--txt-strong);
  font-weight: 600;
}
.detail-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
  font-size: 18px;
  font-weight: 700;
}
.detail-desc {
  margin-top: 8px;
}
@media (max-width: 980px) {
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
