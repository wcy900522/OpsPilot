<template>
  <div class="page-container app-center-page">
    <PageHeader title="应用管理" icon="Box" accent="#35c98b">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="loadApplications">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新增应用</el-button>
      </template>
    </PageHeader>

    <div class="summary-grid">
      <button
        v-for="card in summaryCards"
        :key="card.key"
        class="summary-card"
        :class="{ active: card.status === query.status }"
        type="button"
        @click="applyStatus(card.status)"
      >
        <span class="summary-label">{{ card.label }}</span>
        <span class="summary-value">{{ card.value }}</span>
      </button>
    </div>

    <div class="search-panel">
      <div class="search-row">
        <el-input
          v-model="query.keyword"
          placeholder="应用名称 / 编码 / 部门 / 业务线"
          :prefix-icon="Search"
          clearable
          class="search-keyword"
          @keyup.enter="applyFilters"
          @clear="applyFilters"
        />
        <el-select v-model="query.status" placeholder="状态" clearable class="search-select-xs" @change="applyFilters">
          <el-option label="启用" value="active" />
          <el-option label="停用" value="inactive" />
          <el-option label="归档" value="archived" />
        </el-select>
        <el-input v-model="query.business_line" placeholder="业务线" clearable class="search-select" @keyup.enter="applyFilters" />
        <el-input v-model="query.department" placeholder="部门" clearable class="search-select" @keyup.enter="applyFilters" />
        <div class="grow"></div>
        <el-button :icon="RefreshLeft" @click="resetFilters">重置</el-button>
        <el-button type="primary" :icon="Search" @click="applyFilters">查询</el-button>
      </div>
    </div>

    <el-card shadow="never">
      <el-table v-loading="loading" :data="applications" stripe :max-height="640" @row-click="openDetail">
        <el-table-column label="应用" min-width="240">
          <template #default="{ row }">
            <div class="app-name">{{ row.name }}</div>
            <div class="mono text-muted">{{ row.code }}</div>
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
        <el-table-column label="负责人" width="120">
          <template #default="{ row }">{{ row.owner_name || `用户 ${row.owner_id}` }}</template>
        </el-table-column>
        <el-table-column label="等级" width="100">
          <template #default="{ row }">{{ row.level || '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status" :label="appStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column label="环境 / 资源" width="130">
          <template #default="{ row }">
            <span>{{ row.environment_count }}</span>
            <span class="text-muted"> / {{ row.resource_count }}</span>
          </template>
        </el-table-column>
        <el-table-column label="访问地址" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            <a v-if="row.access_url" :href="row.access_url" target="_blank" rel="noreferrer">{{ row.access_url }}</a>
            <span v-else class="text-muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="appActions(row)" />
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无应用数据" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          :page-sizes="[20, 50, 100, 200]"
          :total="total"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="loadApplications"
          @size-change="onSizeChange"
        />
      </div>
    </el-card>

    <el-drawer v-model="detailVisible" title="应用详情" size="720px" destroy-on-close>
      <template v-if="selectedApp">
        <div class="detail-title">
          <span>{{ selectedApp.name }}</span>
          <StatusTag :status="selectedApp.status" :label="appStatusLabel(selectedApp.status)" />
        </div>
        <el-tabs v-model="detailTab" class="detail-tabs">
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
        <el-tab-pane label="资源架构" name="architecture"><div class="drawer-command"><span>查看期望组件、实际绑定和资源对账。</span><el-button type="primary" :icon="Connection" @click="goArchitecture(selectedApp)">打开资源架构</el-button></div><el-table :data="appReconciliation.items" size="small"><el-table-column prop="resource_type" label="资源类型"/><el-table-column prop="expected" label="期望" width="90"/><el-table-column prop="actual" label="实际" width="90"/><el-table-column label="结果" width="100"><template #default="{row}"><el-tag :type="row.state==='matched'?'success':'danger'">{{row.state==='matched'?'匹配':'缺失'}}</el-tag></template></el-table-column><template #empty><el-empty description="暂无资源需求" :image-size="64"/></template></el-table></el-tab-pane>
        <el-tab-pane label="成本分析" name="cost"><section class="drawer-metrics"><div><span>当月成本</span><strong>¥{{Number(appCost.total||0).toFixed(2)}}</strong></div><div><span>账单资源</span><strong>{{appCost.resource_count||0}}</strong></div></section><el-table :data="appCost.items" size="small"><el-table-column prop="resource_name" label="资源" min-width="160"/><el-table-column prop="product_name" label="产品" min-width="130"/><el-table-column prop="amount" label="金额" width="110" align="right"/><template #empty><el-empty description="暂无资源级成本" :image-size="64"/></template></el-table></el-tab-pane>
        <el-tab-pane label="资源效率" name="efficiency"><el-table :data="appEfficiency" size="small"><el-table-column prop="name" label="资源" min-width="160"/><el-table-column prop="type" label="发现" min-width="150"/><el-table-column prop="evidence" label="证据" min-width="220"/><template #empty><el-empty description="暂无效率发现" :image-size="64"/></template></el-table></el-tab-pane>
        <el-tab-pane label="优化建议" name="recommendations"><el-table :data="appRecommendations" size="small"><el-table-column prop="title" label="建议" min-width="220"/><el-table-column prop="estimated_monthly_saving" label="预估节省" width="110"/><el-table-column prop="status" label="状态" width="100"/><template #empty><el-empty description="暂无优化建议" :image-size="64"/></template></el-table></el-tab-pane>
        </el-tabs>
      </template>
    </el-drawer>

    <el-dialog v-model="formVisible" :title="editingId ? '编辑应用' : '新增应用'" width="720px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="96px">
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
            <el-form-item label="业务系统">
              <el-select v-model="form.business_system_id" clearable filterable placeholder="选择业务系统">
                <el-option v-for="item in businessSystems" :key="item.id" :label="item.name" :value="item.id" />
              </el-select>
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
        <el-button type="primary" :loading="saving" @click="saveApplication">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, RefreshLeft, Search, Edit, Management, Position, Connection, Delete } from '@element-plus/icons-vue'

import * as appApi from '@/api/applications'
import { listBusinessSystems } from '@/api/finops'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import { formatTime } from '@/utils/format'

const router = useRouter()

const loading = ref(false)
const saving = ref(false)
const applications = ref([])
const businessSystems = ref([])
const total = ref(0)
const selectedApp = ref(null)
const detailTab = ref('overview')
const appCost = reactive({ items: [] })
const appReconciliation = reactive({ items: [] })
const appEfficiency = ref([])
const appRecommendations = ref([])
const detailVisible = ref(false)
const formVisible = ref(false)
const editingId = ref(null)
const formRef = ref()

const query = reactive({
  page: 1,
  page_size: 20,
  keyword: '',
  status: '',
  business_line: '',
  business_system_id: null,
  department: '',
  cost_center_code: '',
})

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
    { key: 'all', label: '结果总数', value: totalCount, status: '' },
    { key: 'active', label: '启用 (当前页)', value: active, status: 'active' },
    { key: 'inactive', label: '停用 (当前页)', value: inactive, status: 'inactive' },
    { key: 'archived', label: '归档 (当前页)', value: archived, status: 'archived' },
  ]
})

const appStatusLabel = (status) => ({
  active: '启用',
  inactive: '停用',
  archived: '归档',
}[status] || status || '未知')
const systemName = (id) => businessSystems.value.find((item) => item.id === id)?.name || '—'

const buildParams = () => ({
  page: query.page,
  page_size: query.page_size,
  keyword: query.keyword || undefined,
  status: query.status || undefined,
  business_line: query.business_line || undefined,
  department: query.department || undefined,
})

const loadApplications = async () => {
  loading.value = true
  try {
    const data = await appApi.listApplications(buildParams())
    applications.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }
}

const loadBusinessSystems = async () => {
  try {
    businessSystems.value = await listBusinessSystems()
  } catch {
    businessSystems.value = []
  }
}

const applyFilters = () => {
  query.page = 1
  loadApplications()
}

const resetFilters = () => {
  query.keyword = ''
  query.status = ''
  query.business_line = ''
  query.department = ''
  query.page = 1
  loadApplications()
}

const applyStatus = (status) => {
  query.status = status
  applyFilters()
}

const onSizeChange = () => {
  query.page = 1
  loadApplications()
}

const resetForm = () => {
  Object.assign(form, {
    name: '',
    code: '',
    business_line: '',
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
  formVisible.value = true
}

const openEdit = (row) => {
  editingId.value = row.id
  Object.assign(form, {
    name: row.name || '',
    code: row.code || '',
    business_line: row.business_line || '',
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

const saveApplication = async () => {
  await formRef.value?.validate()
  saving.value = true
  try {
    if (editingId.value) {
      await appApi.updateApplication(editingId.value, payloadFromForm())
      ElMessage.success('应用更新成功')
    } else {
      await appApi.createApplication(payloadFromForm())
      ElMessage.success('应用创建成功')
    }
    formVisible.value = false
    loadApplications()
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
  // allSettled：单个面板接口失败只降级该面板为空态，不拖垮整个抽屉。
  const [cost, reconciliation, efficiency, recommendations] = await Promise.allSettled([
    appApi.getApplicationCostOverview(row.id),
    appApi.getApplicationResourceReconciliation(row.id),
    appApi.getApplicationEfficiency(row.id),
    appApi.getApplicationRecommendations(row.id),
  ])
  if (cost.status === 'fulfilled') Object.assign(appCost, cost.value)
  if (reconciliation.status === 'fulfilled') Object.assign(appReconciliation, reconciliation.value)
  if (efficiency.status === 'fulfilled') appEfficiency.value = efficiency.value || []
  if (recommendations.status === 'fulfilled') appRecommendations.value = recommendations.value || []
}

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
  { label: '编辑', icon: Edit, type: 'primary', pinned: true, onClick: () => openEdit(row) },
  { label: '环境', icon: Management, type: 'info', onClick: () => goEnvironments(row) },
  { label: '资源架构', icon: Connection, type: 'success', onClick: () => goArchitecture(row) },
  { label: '拓扑', icon: Position, type: 'success', onClick: () => goTopology(row) },
  { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => removeApplication(row) },
]

onMounted(async () => {
  await Promise.all([loadBusinessSystems(), loadApplications()])
})
</script>

<style scoped>
.app-center-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.full-width { width: 100%; }
.form-hint { margin-top: 6px; font-size: 12px; line-height: 1.5; color: var(--text-secondary); }
.form-hint code { padding: 0 4px; border-radius: 4px; background: var(--bg-container); font-family: var(--font-mono, monospace); }
.pattern-tag { margin: 0 6px 6px 0; }
.drawer-command{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px;color:var(--text-secondary);font-size:13px}.drawer-metrics{display:grid;grid-template-columns:repeat(2,1fr);gap:1px;margin-bottom:14px;background:var(--border-color)}.drawer-metrics>div{padding:14px;background:var(--bg-card)}.drawer-metrics span,.drawer-metrics strong{display:block}.drawer-metrics span{color:var(--text-secondary);font-size:12px}.drawer-metrics strong{margin-top:6px;font-size:22px;font-variant-numeric:tabular-nums}.detail-tabs{margin-top:12px}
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
  border-color: rgba(79, 140, 255, 0.72);
  background: color-mix(in srgb, #4f8cff 12%, var(--bg-container));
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
.search-panel {
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.search-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.search-keyword {
  width: 320px;
}
.search-select {
  width: 150px;
}
.search-select-xs {
  width: 120px;
}
.grow {
  flex: 1;
}
.app-name {
  color: var(--txt-strong);
  font-weight: 600;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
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
  .search-keyword,
  .search-select,
  .search-select-xs {
    width: 100%;
  }
}
</style>
