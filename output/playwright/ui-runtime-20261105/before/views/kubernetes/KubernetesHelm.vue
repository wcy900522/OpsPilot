<template>
  <section class="helm-live">
    <PageHeader title="Helm Releases" description="受控 Helm Runner · 实时 Release 状态 · 全生命周期审计" icon="Coin" accent="#4dcbff">
      <template #actions>
        <span class="live"><i /> LIVE</span>
        <el-select v-model="clusterId" class="cluster-select" placeholder="选择集群" @change="handleClusterChange">
          <el-option v-for="cluster in clusters" :key="cluster.id" :label="cluster.name" :value="cluster.id" />
        </el-select>
        <el-button :loading="loading" @click="load"><el-icon><Refresh /></el-icon>刷新</el-button>
        <el-button v-if="canManage" type="primary" :disabled="!managementAvailable" @click="openInstall"><el-icon><Plus /></el-icon>安装 Release</el-button>
      </template>
    </PageHeader>

    <div v-if="managementReason" class="capability-note"><el-icon><InfoFilled /></el-icon><span>{{ managementReason }}</span></div>

    <div class="filters">
      <el-select v-model="namespace" placeholder="全部 Namespace" clearable filterable @change="load">
        <el-option v-for="item in namespaces" :key="item.name" :label="item.name" :value="item.name" />
      </el-select>
      <el-input v-model="keyword" :prefix-icon="Search" placeholder="搜索 Release / Chart" clearable />
      <el-tag :type="managementAvailable ? 'success' : 'warning'" effect="dark">{{ managementAvailable ? `Runner ${runnerVersion || 'READY'}` : 'READ ONLY' }}</el-tag>
      <span>{{ observedAt ? `观测于 ${new Date(observedAt).toLocaleTimeString()}` : '' }}</span>
    </div>

    <div class="table-shell">
      <el-table :data="filtered" v-loading="loading" stripe>
        <el-table-column prop="name" label="Release" min-width="210"><template #default="{ row }"><span class="mono">{{ row.name }}</span></template></el-table-column>
        <el-table-column prop="namespace" label="Namespace" width="150" />
        <el-table-column prop="chart" label="Chart" min-width="220"><template #default="{ row }">{{ row.chart || '-' }}</template></el-table-column>
        <el-table-column prop="app_version" label="App Version" width="130" />
        <el-table-column prop="revision" label="Revision" width="90" />
        <el-table-column prop="status" label="状态" width="120"><template #default="{ row }"><el-tag :type="row.status === 'deployed' ? 'success' : 'warning'" effect="dark">{{ row.status }}</el-tag></template></el-table-column>
        <el-table-column prop="updated_at" label="更新时间" width="190"><template #default="{ row }">{{ formatTime(row.updated_at || row.created_at) }}</template></el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="showDetails(row)">详情</el-button>
            <el-button v-if="canManage && managementAvailable" link type="primary" @click="openUpgrade(row)">升级</el-button>
            <el-button v-if="canManage && managementAvailable" link type="warning" @click="rollback(row)">回滚</el-button>
            <el-button v-if="canManage && managementAvailable" link type="danger" @click="uninstall(row)">卸载</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-drawer v-model="detailsVisible" size="min(820px, 92vw)" title="Helm Release 详情" destroy-on-close>
      <div class="history-title"><strong>{{ selected?.name }}</strong><span>{{ selected?.namespace }} · Revision {{ selected?.revision }}</span></div>
      <el-tabs v-model="detailTab" @tab-change="loadDetailTab">
        <el-tab-pane label="History" name="history">
          <el-table :data="history" v-loading="historyLoading">
            <el-table-column prop="revision" label="Revision" width="100" />
            <el-table-column prop="status" label="状态" width="120" />
            <el-table-column prop="chart" label="Chart" min-width="180" />
            <el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip />
            <el-table-column prop="created_at" label="时间" width="180"><template #default="{ row }">{{ formatTime(row.created_at) }}</template></el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane v-if="canReveal" label="Values" name="values">
          <el-alert type="warning" :closable="false" show-icon title="Values 可能包含敏感信息，本响应禁止缓存且不会写入操作审计。" />
          <pre class="values-viewer">{{ valuesYaml || '切换到本页后读取 Values。' }}</pre>
        </el-tab-pane>
        <el-tab-pane label="操作审计" name="audit">
          <el-table :data="releaseOperations" v-loading="operationsLoading">
            <el-table-column prop="started_at" label="时间" width="180"><template #default="{ row }">{{ formatTime(row.started_at) }}</template></el-table-column>
            <el-table-column prop="action" label="操作" width="100" />
            <el-table-column prop="status" label="状态" width="110" />
            <el-table-column prop="username" label="用户" width="120" />
            <el-table-column prop="duration_ms" label="耗时" width="110"><template #default="{ row }">{{ row.duration_ms == null ? '-' : `${row.duration_ms} ms` }}</template></el-table-column>
            <el-table-column prop="error" label="错误" min-width="220" show-overflow-tooltip />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-drawer>

    <el-dialog v-model="editorVisible" :title="editorMode === 'install' ? '安装 Helm Release' : `升级 ${selected?.name}`" width="min(760px, 92vw)" destroy-on-close>
      <el-form label-width="110px">
        <el-form-item v-if="editorMode === 'install'" label="Release" required><el-input v-model="form.release_name" placeholder="例如 monitoring-stack" /></el-form-item>
        <el-form-item v-if="editorMode === 'install'" label="Namespace" required>
          <el-select v-model="form.namespace" filterable allow-create style="width:100%"><el-option v-for="item in namespaces" :key="item.name" :label="item.name" :value="item.name" /></el-select>
        </el-form-item>
        <el-form-item label="Chart" required><el-input v-model="form.chart" placeholder="repo/chart、oci://registry/chart 或本地受控路径" /></el-form-item>
        <el-form-item label="Repository URL"><el-input v-model="form.repository_url" placeholder="可选，例如 https://charts.example.com/" /></el-form-item>
        <el-form-item label="Chart Version"><el-input v-model="form.version" placeholder="留空使用仓库默认版本" /></el-form-item>
        <el-form-item label="Values YAML"><el-input v-model="form.values_yaml" type="textarea" :rows="14" class="values-editor" placeholder="replicaCount: 2" /></el-form-item>
        <el-form-item><el-checkbox v-if="editorMode === 'install'" v-model="form.create_namespace">创建 Namespace</el-checkbox><el-checkbox v-else v-model="form.reuse_values">复用现有 Values</el-checkbox><el-checkbox v-model="form.wait">等待资源就绪</el-checkbox><el-checkbox v-model="form.atomic">失败自动回滚</el-checkbox><el-checkbox v-model="form.disable_openapi_validation">跳过 OpenAPI 校验</el-checkbox><el-checkbox v-if="editorMode === 'upgrade'" v-model="form.skip_hooks">跳过 Chart Hooks</el-checkbox></el-form-item>
        <el-alert v-if="form.disable_openapi_validation || form.skip_hooks" type="warning" :closable="false" show-icon title="故障恢复选项仅用于已完成 Dry Run 且影响范围明确的升级；不会跳过 Kubernetes API 鉴权与 RBAC。" />
        <el-form-item label="超时"><el-input-number v-model="form.timeout_seconds" :min="30" :max="1800" :step="30" /> 秒</el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button :loading="saving" @click="submitEditor(true)">Dry Run</el-button>
        <el-button type="primary" :loading="saving" @click="submitEditor(false)">{{ editorMode === 'install' ? '安装' : '升级' }}</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { InfoFilled, Plus, Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import * as k8sApi from '@/api/kubernetes'

const auth = useAuthStore()
const clusters = ref<any[]>([]), namespaces = ref<any[]>([]), releases = ref<any[]>([]), history = ref<any[]>([]), operations = ref<any[]>([])
const clusterId = ref<number | null>(null), namespace = ref(''), keyword = ref(''), observedAt = ref(''), managementReason = ref(''), runnerVersion = ref('')
const loading = ref(false), historyLoading = ref(false), operationsLoading = ref(false), detailsVisible = ref(false), editorVisible = ref(false), saving = ref(false)
const selected = ref<any>(null), detailTab = ref('history'), valuesYaml = ref(''), editorMode = ref<'install' | 'upgrade'>('install')
const managementAvailable = ref(false)
const canManage = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:manage'))
const canReveal = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:secret_reveal'))
const filtered = computed(() => {
  const value = keyword.value.toLowerCase()
  return value ? releases.value.filter((item) => `${item.name} ${item.chart || ''}`.toLowerCase().includes(value)) : releases.value
})
const releaseOperations = computed(() => operations.value.filter((item) => !selected.value || (item.namespace === selected.value.namespace && item.release_name === selected.value.name)))
const form = reactive<any>({ release_name: '', namespace: 'default', chart: '', repository_url: '', version: '', values_yaml: '', create_namespace: false, reuse_values: false, wait: true, atomic: true, disable_openapi_validation: false, skip_hooks: false, timeout_seconds: 300 })

async function loadNamespaces() {
  const data:any = await k8sApi.listResources(clusterId.value, 'namespaces', { limit: 500 })
  namespaces.value = data.items || []
  const scope = clusters.value.find((item) => item.id === clusterId.value)?.access_scope
  if (scope && !scope.all_namespaces && !namespace.value) namespace.value = namespaces.value[0]?.name || ''
}

async function load() {
  if (!clusterId.value) return
  loading.value = true
  try {
    const data:any = await k8sApi.listHelmReleases(clusterId.value, { namespace: namespace.value || undefined })
    releases.value = data.items || []
    observedAt.value = data.observed_at
    managementReason.value = data.management_reason || ''
    managementAvailable.value = Boolean(data.management_available)
    runnerVersion.value = data.runner_version || ''
  } finally { loading.value = false }
}

async function loadOperations() {
  if (!clusterId.value) return
  operationsLoading.value = true
  try { const data:any = await k8sApi.listHelmOperations(clusterId.value); operations.value = data.items || [] } finally { operationsLoading.value = false }
}

async function handleClusterChange() { namespace.value = ''; await loadNamespaces(); await Promise.all([load(), loadOperations()]) }

async function showDetails(row:any) {
  selected.value = row; detailsVisible.value = true; detailTab.value = 'history'; valuesYaml.value = ''
  await Promise.all([loadHistory(), loadOperations()])
}

async function loadHistory() {
  historyLoading.value = true
  try { const data:any = await k8sApi.getHelmHistory(clusterId.value, selected.value.namespace, selected.value.name); history.value = data.items || [] } finally { historyLoading.value = false }
}

async function loadDetailTab(name:string) {
  if (name === 'values' && !valuesYaml.value) {
    const data:any = await k8sApi.getHelmValues(clusterId.value, selected.value.namespace, selected.value.name)
    valuesYaml.value = data.yaml || '{}\n'
  }
  if (name === 'audit') await loadOperations()
}

function resetForm() { Object.assign(form, { release_name: '', namespace: namespace.value || namespaces.value[0]?.name || 'default', chart: '', repository_url: '', version: '', values_yaml: '', create_namespace: false, reuse_values: false, wait: true, atomic: true, disable_openapi_validation: false, skip_hooks: false, timeout_seconds: 300 }) }
function openInstall() { editorMode.value = 'install'; selected.value = null; resetForm(); editorVisible.value = true }
function openUpgrade(row:any) { editorMode.value = 'upgrade'; selected.value = row; resetForm(); form.namespace = row.namespace; editorVisible.value = true }

async function submitEditor(dryRun:boolean) {
  if (!form.chart || (editorMode.value === 'install' && !form.release_name)) { ElMessage.warning('请填写 Release 和 Chart'); return }
  saving.value = true
  try {
    const payload = { chart: form.chart, repository_url: form.repository_url || null, version: form.version || null, values_yaml: form.values_yaml || null, wait: form.wait, atomic: form.atomic, disable_openapi_validation: form.disable_openapi_validation, timeout_seconds: form.timeout_seconds, dry_run: dryRun }
    if (editorMode.value === 'install') await k8sApi.installHelmRelease(clusterId.value, { ...payload, release_name: form.release_name, namespace: form.namespace, create_namespace: form.create_namespace })
    else await k8sApi.upgradeHelmRelease(clusterId.value, selected.value.namespace, selected.value.name, { ...payload, reuse_values: form.reuse_values, skip_hooks: form.skip_hooks })
    ElMessage.success(dryRun ? 'Helm Dry Run通过' : `${editorMode.value === 'install' ? '安装' : '升级'}成功`)
    if (!dryRun) editorVisible.value = false
    await Promise.all([load(), loadOperations()])
  } finally { saving.value = false }
}

async function rollback(row:any) {
  const answer = await ElMessageBox.prompt('请输入目标 Revision', `回滚 ${row.name}`, { inputPattern: /^[1-9]\d*$/, inputErrorMessage: '请输入正整数' })
  await ElMessageBox.confirm(`确认将 ${row.namespace}/${row.name} 回滚到 Revision ${answer.value}？`, 'Helm 回滚', { type: 'warning' })
  await k8sApi.rollbackHelmRelease(clusterId.value, row.namespace, row.name, { revision: Number(answer.value), wait: true, timeout_seconds: 300, dry_run: false })
  ElMessage.success('回滚成功'); await Promise.all([load(), loadOperations()])
}

async function uninstall(row:any) {
  await ElMessageBox.confirm(`确认卸载 ${row.namespace}/${row.name}？Release历史将保留。`, 'Helm 卸载', { type: 'error', confirmButtonText: '确认卸载' })
  await k8sApi.uninstallHelmRelease(clusterId.value, row.namespace, row.name, { keep_history: true, wait: true, timeout_seconds: 300 })
  ElMessage.success('卸载成功'); await Promise.all([load(), loadOperations()])
}

function formatTime(value:string) { return value ? new Date(value).toLocaleString() : '-' }
onMounted(async () => { const data:any = await k8sApi.listClusters(); clusters.value = data?.items || []; clusterId.value = clusters.value[0]?.id || null; if (clusterId.value) await handleClusterChange() })
</script>

<style scoped>
.cluster-select { width:210px; }.live { display:inline-flex; align-items:center; gap:6px; color:var(--color-success); font:600 11px var(--font-mono); }.live i { width:7px; height:7px; border-radius:50%; background:currentColor; box-shadow:0 0 9px currentColor; }
.capability-note { display:flex; align-items:center; gap:9px; margin:16px 0 0; padding:11px 13px; color:var(--color-warning); border:1px solid color-mix(in srgb, var(--color-warning) 30%, transparent); border-radius:var(--radius); background:color-mix(in srgb, var(--color-warning) 7%, var(--bg-container)); }
.filters { display:flex; align-items:center; gap:10px; padding:16px 0; }.filters .el-select { width:190px; }.filters .el-input { width:260px; }.filters > span { margin-left:auto; color:var(--text-tertiary); font-size:12px; }
.table-shell { overflow:hidden; border:1px solid var(--border-color); border-radius:var(--radius-card); background:var(--bg-container); box-shadow:var(--shadow-panel); }
.history-title { display:flex; flex-direction:column; gap:4px; margin-bottom:16px; }.history-title strong { font-size:18px; }.history-title span { color:var(--text-tertiary); font:12px var(--font-mono); }
.values-viewer { min-height:420px; max-height:calc(100vh - 260px); margin-top:12px; padding:16px; overflow:auto; border:1px solid var(--border-color); border-radius:var(--radius); background:#080c12; color:#c7d5e5; font:12px/1.65 var(--font-mono); white-space:pre-wrap; }.values-editor :deep(textarea) { font:12px/1.6 var(--font-mono); }
</style>
