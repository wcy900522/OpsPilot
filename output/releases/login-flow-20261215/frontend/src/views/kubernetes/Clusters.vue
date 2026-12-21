<template>
  <div class="page-container ui-workbench">
    <PageHeader title="集群管理" icon="Platform" accent="var(--color-primary)">
      <template v-if="canManage" #actions>
        <div>
          <el-button v-if="syncTargets.length" :loading="syncingAll" @click="handleSyncAll"><el-icon><Refresh /></el-icon>立即同步</el-button>
          <el-button v-if="isAdmin" @click="showImportDialog = true">导入 Kubeconfig</el-button>
          <el-button type="primary" @click="openCreate">添加集群</el-button>
        </div>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard>


      <!-- 筛选 -->
      <ListFilterBar>
        <el-input v-model="filters.name" placeholder="集群名称" clearable />
        <el-select v-model="filters.cluster_type" placeholder="集群类型" clearable>
            <el-option label="ACK" value="ack" />
            <el-option label="TKE" value="tke" />
            <el-option label="CCE" value="cce" />
            <el-option label="EKS" value="eks" />
            <el-option label="自建" value="self" />
          </el-select>
        <div class="list-filter-actions">
          <el-button @click="handleReset">重置</el-button>
          <el-button type="primary" @click="handleSearch">查询</el-button>
        </div>
      </ListFilterBar>

      <!-- 集群列表 -->
      <el-table class="list-data-table" :data="filteredClusters" stripe v-loading="(loading) || pageQueryState.loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column v-bind="listColumns.name" prop="name" label="集群名称" />
        <el-table-column prop="cluster_type" label="集群类型" width="120">
          <template #default="{ row }">
            <el-tag>{{ row.cluster_type?.toUpperCase() || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="version" label="版本" width="115"><template #default="{ row }"><span class="mono">{{ row.version || '-' }}</span></template></el-table-column>
        <el-table-column v-bind="listColumns.quantity" prop="node_count" label="Node" />
        <el-table-column v-bind="listColumns.quantity" prop="namespace_count" label="Namespace" />
        <el-table-column v-bind="listColumns.quantity" prop="pod_count" label="Pod" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <el-tag
              :type="clusterStatusType(row.live_status || row.status)"
            >
              {{ clusterStatusLabel(row.live_status || row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="auth_type" label="认证" width="150"><template #default="{ row }"><el-tag type="info">{{ row.auth_type === 'client_certificate' ? '客户端证书' : 'Bearer Token' }}</el-tag></template></el-table-column>
        <el-table-column v-bind="listColumns.status" label="凭据状态"><template #default="{ row }"><el-tag :type="credentialTag(row.credential_status?.rotation_status)">{{ credentialLabel(row.credential_status?.rotation_status) }}</el-tag></template></el-table-column>
        <el-table-column prop="api_server" label="API Server" />
        <el-table-column prop="last_sync_at" label="最后发现" width="180"><template #default="{ row }">{{ formatTime(row.last_sync_at) }}</template></el-table-column>
        <el-table-column label="自动发现" width="170"><template #default="{ row }"><el-tag :type="row.discovery_enabled ? 'success' : 'info'">{{ row.discovery_enabled ? `${row.discovery_interval_minutes} 分钟` : '已停用' }}</el-tag><div v-if="row.discovery_maintenance_start" class="policy-note">暂停 {{ row.discovery_maintenance_start }}–{{ row.discovery_maintenance_end }}</div></template></el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间" />
        <el-table-column v-if="filteredClusters.some(hasClusterScope)" v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions v-if="hasClusterScope(row)" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </DataTableCard>

    <!-- 创建/编辑对话框 -->
    <el-dialog
      v-if="canManage"
      v-model="showCreateDialog"
      :title="editingId ? '编辑集群' : '添加集群'"
      width="700px"
    >
      <el-form class="grouped-form" :model="formData" label-width="116px">
        <h3 class="form-section-title">集群连接</h3>
        <el-form-item label="集群名称">
          <el-input v-model="formData.name" placeholder="请输入集群名称" />
        </el-form-item>
        <el-form-item label="集群类型">
          <el-select v-model="formData.cluster_type" placeholder="请选择集群类型">
            <el-option label="ACK" value="ack" />
            <el-option label="TKE" value="tke" />
            <el-option label="CCE" value="cce" />
            <el-option label="EKS" value="eks" />
            <el-option label="自建" value="self" />
          </el-select>
        </el-form-item>
        <el-form-item label="API Server">
          <el-input
            v-model="formData.api_server"
            placeholder="https://kubernetes.example.com"
          />
        </el-form-item>
        <h3 class="form-section-title">认证与证书</h3>
        <el-form-item label="认证方式">
          <el-radio-group v-model="formData.auth_type"><el-radio-button value="token">Bearer Token</el-radio-button><el-radio-button value="client_certificate">客户端证书</el-radio-button></el-radio-group>
        </el-form-item>
        <el-form-item v-if="formData.auth_type === 'token'" label="访问Token">
          <el-input
            v-model="formData.token"
            type="password"
            show-password
            :placeholder="editingId ? '留空表示不轮换Token' : '请输入访问Token'"
          />
        </el-form-item>
        <template v-else>
          <el-form-item label="客户端证书"><el-input v-model="formData.client_cert" type="textarea" :rows="5" :placeholder="editingId ? '留空表示不轮换证书' : '-----BEGIN CERTIFICATE-----'" /></el-form-item>
          <el-form-item label="客户端私钥"><el-input v-model="formData.client_key" type="textarea" :rows="5" :placeholder="editingId ? '留空表示不轮换私钥' : '-----BEGIN PRIVATE KEY-----'" /></el-form-item>
        </template>
        <el-form-item label="证书">
          <el-input
            v-model="formData.ca_cert"
            type="textarea"
            rows="4"
            placeholder="请输入CA证书"
          />
        </el-form-item>
        <el-form-item label="校验 TLS">
          <el-switch v-model="formData.verify_tls" />
        </el-form-item>
        <el-alert
          v-if="!formData.verify_tls"
          class="tls-warning"
          type="warning"
          :closable="false"
          show-icon
          title="已关闭 API Server 证书校验，仅建议用于使用自签名证书的受信任测试集群；生产环境请配置 CA 证书。"
        />
        <h3 class="form-section-title">资源自动发现策略</h3>
        <el-form-item label="自动发现">
          <el-switch v-model="formData.discovery_enabled" />
        </el-form-item>
        <template v-if="formData.discovery_enabled">
          <el-form-item label="发现周期">
            <el-input-number v-model="formData.discovery_interval_minutes" :min="5" :max="10080" :step="5" />
            <span class="field-unit">分钟</span>
          </el-form-item>
          <el-form-item label="总超时">
            <el-input-number v-model="formData.discovery_timeout_seconds" :min="30" :max="1800" :step="30" />
            <span class="field-unit">秒</span>
          </el-form-item>
          <el-form-item label="维护暂停窗口">
            <el-time-select v-model="formData.discovery_maintenance_start" clearable start="00:00" step="00:30" end="23:30" placeholder="开始" />
            <span class="window-separator">至</span>
            <el-time-select v-model="formData.discovery_maintenance_end" clearable start="00:00" step="00:30" end="23:30" placeholder="结束" />
          </el-form-item>
          <el-alert class="policy-alert" type="info" :closable="false" show-icon title="维护暂停窗口按 Asia/Shanghai 时区计算，支持跨午夜；该窗口内仅暂停自动发现，手动发现仍可执行。" />
        </template>
        <el-form-item label="环境">
          <el-select v-model="formData.environment" placeholder="请选择环境">
            <el-option label="DEV" value="dev" />
            <el-option label="TEST" value="test" />
            <el-option label="UAT" value="uat" />
            <el-option label="PRE" value="pre" />
            <el-option label="PROD" value="prod" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreateDialog = false">取消</el-button>
        <el-button type="primary" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-if="isAdmin" v-model="showImportDialog" title="安全导入 Kubeconfig" width="760px">
      <el-alert type="info" :closable="false" show-icon title="仅接受内嵌 Token 或客户端证书；exec、auth-provider 和本地文件引用会被拒绝。" />
      <el-form :model="importData" label-width="110px" class="import-form grouped-form">
        <h3 class="form-section-title">集群信息</h3>
        <el-form-item label="集群名称"><el-input v-model="importData.name" /></el-form-item>
        <el-form-item label="Context"><el-input v-model="importData.context" placeholder="留空使用 current-context" /></el-form-item>
        <el-form-item label="集群类型"><el-select v-model="importData.cluster_type"><el-option label="ACK" value="ack" /><el-option label="TKE" value="tke" /><el-option label="CCE" value="cce" /><el-option label="EKS" value="eks" /><el-option label="自建" value="self" /></el-select></el-form-item>
        <h3 class="form-section-title">连接配置</h3>
        <el-form-item label="Kubeconfig"><el-input v-model="importData.kubeconfig" type="textarea" :rows="14" placeholder="粘贴完整 kubeconfig YAML" /></el-form-item>
        <el-form-item label="强制校验TLS"><el-switch v-model="importData.verify_tls" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="showImportDialog = false">取消</el-button><el-button type="primary" :loading="importing" @click="handleImport">导入</el-button></template>
    </el-dialog>

    <el-drawer v-model="auditVisible" title="凭据轮换与连接审计" size="68%">
      <el-table :data="credentialAudits" v-loading="(auditLoading) || pageQueryState.loading" stripe>
        <el-table-column prop="created_at" label="时间" width="180"><template #default="{ row }">{{ formatTime(row.created_at) }}</template></el-table-column>
        <el-table-column prop="action" label="动作" width="150" />
        <el-table-column prop="auth_type" label="认证方式" width="150" />
        <el-table-column prop="username" label="操作人" width="130" />
        <el-table-column prop="client_ip" label="来源IP" width="140" />
        <el-table-column prop="success" label="结果" width="90"><template #default="{ row }"><el-tag :type="row.success ? 'success' : 'danger'">{{ row.success ? '成功' : '失败' }}</el-tag></template></el-table-column>
        <el-table-column prop="expires_at" label="到期时间" width="180"><template #default="{ row }">{{ formatTime(row.expires_at) }}</template></el-table-column>
        <el-table-column prop="credential_fingerprint" label="凭据指纹" min-width="220"><template #default="{ row }"><code>{{ row.credential_fingerprint || '-' }}</code></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { computed, ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection, Refresh, Edit, Delete, Document } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'
import * as k8sApi from '@/api/kubernetes'
import { usePageQuery } from '@/composables/usePageQuery'
import { usePermission } from '@/composables/usePermission'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()
const { can, isAdmin } = usePermission()
const canManage = computed(() => can('k8s:manage'))

// Inventory visibility alone does not grant live or cluster-wide access.
type ClusterScope = { access_scope?: { allowed: boolean, all_namespaces: boolean } }
const hasLiveScope = (row: ClusterScope) => isAdmin.value || row.access_scope?.allowed === true
const hasClusterScope = (row: ClusterScope) => isAdmin.value || (row.access_scope?.allowed === true && row.access_scope.all_namespaces === true)

const loading = ref(false)
const clusters = ref<(ClusterScope & { id: number, status: string, name: string, cluster_type: string })[]>([])
const syncTargets = computed(() => canManage.value
  ? clusters.value.filter(row => row.status === 'active' && hasClusterScope(row))
  : [])
const showCreateDialog = ref(false)
const showImportDialog = ref(false)
const importing = ref(false)
const syncingAll = ref(false)
const auditVisible = ref(false)
const auditLoading = ref(false)
const credentialAudits = ref<any[]>([])
const editingId = ref<number | null>(null)

const filters = reactive({
  name: '',
  cluster_type: '',
})

const formData = reactive({
  name: '',
  cluster_type: '',
  api_server: '',
  auth_type: 'token',
  token: '',
  client_cert: '',
  client_key: '',
  ca_cert: '',
  verify_tls: true,
  discovery_enabled: true,
  discovery_interval_minutes: 360,
  discovery_timeout_seconds: 300,
  discovery_maintenance_start: '',
  discovery_maintenance_end: '',
  environment: '',
})

const importData = reactive({ name: '', context: '', cluster_type: 'self', kubeconfig: '', verify_tls: true })
const filteredClusters = computed(() => clusters.value.filter((cluster:any) => (
  (!filters.name || cluster.name?.toLowerCase().includes(filters.name.toLowerCase()))
  && (!filters.cluster_type || cluster.cluster_type === filters.cluster_type)
)))

const resetForm = () => Object.assign(formData, { name: '', cluster_type: 'self', api_server: '', auth_type: 'token', token: '', client_cert: '', client_key: '', ca_cert: '', verify_tls: true, discovery_enabled: true, discovery_interval_minutes: 360, discovery_timeout_seconds: 300, discovery_maintenance_start: '', discovery_maintenance_end: '', environment: '' })
const openCreate = () => { editingId.value = null; resetForm(); showCreateDialog.value = true }

const loadClusters = async () => {
  return pageQueryState.run("loadClusters", async (_isCurrentQuery) => {
clusters.value=[]


  loading.value = true
  try {
    const response = await axios.get('/api/k8s-clusters/')
 if (!_isCurrentQuery()) return;

    const items:any[] = response.data.data?.items || response.data.data || []
    const overviews = await Promise.all(items.map(async (cluster:any) => {
      if (cluster.status !== 'active') return null
      if (!hasLiveScope(cluster)) return { status: 'inventory' }
      try { return await k8sApi.getClusterOverview(cluster.id) } catch { return { status: 'error', counts: {} } }
    }))
 if (!_isCurrentQuery()) return;

    clusters.value = items.map((cluster:any, index:number) => {
      const overview:any = overviews[index]
      return {
        ...cluster,
        live_status: cluster.status === 'active' ? overview?.status || 'error' : cluster.status,
        version: overview?.version || null,
        node_count: overview?.counts?.nodes ?? null,
        namespace_count: overview?.counts?.namespaces ?? null,
        pod_count: overview?.counts?.pods ?? null,
      }
    })
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadClusters", error);

    ElMessage.error('加载集群列表失败')
  } finally {
    loading.value = false
  }

  })
}

const handleSearch = () => {
  loadClusters()
}

const handleReset = () => {
  filters.name = ''
  filters.cluster_type = ''
  loadClusters()
}

const handleEdit = (cluster: any) => {
  editingId.value = cluster.id
  formData.name = cluster.name
  formData.cluster_type = cluster.cluster_type
  formData.api_server = cluster.api_server
  formData.auth_type = cluster.auth_type || 'token'
  formData.token = ''
  formData.client_cert = ''
  formData.client_key = ''
  formData.ca_cert = ''
  formData.verify_tls = cluster.verify_tls !== false
  formData.discovery_enabled = cluster.discovery_enabled !== false
  formData.discovery_interval_minutes = cluster.discovery_interval_minutes || 360
  formData.discovery_timeout_seconds = cluster.discovery_timeout_seconds || 300
  formData.discovery_maintenance_start = cluster.discovery_maintenance_start || ''
  formData.discovery_maintenance_end = cluster.discovery_maintenance_end || ''
  formData.environment = cluster.environment
  showCreateDialog.value = true
}

const handleSave = async () => {
  try {
    if (Boolean(formData.discovery_maintenance_start) !== Boolean(formData.discovery_maintenance_end)) {
      ElMessage.warning('维护暂停窗口必须同时选择开始和结束时间')
      return
    }
    if (formData.discovery_maintenance_start && formData.discovery_maintenance_start === formData.discovery_maintenance_end) {
      ElMessage.warning('维护暂停窗口的开始和结束时间不能相同')
      return
    }
    const payload:any = { ...formData }
    delete payload.environment
    payload.discovery_maintenance_start ||= null
    payload.discovery_maintenance_end ||= null
    if (editingId.value) {
      for (const key of ['token', 'client_cert', 'client_key', 'ca_cert']) if (!payload[key]) delete payload[key]
    }
    if (editingId.value) {
      await axios.put(`/api/k8s-clusters/${editingId.value}`, payload)
      ElMessage.success('集群更新成功')
    } else {
      await axios.post('/api/k8s-clusters/', payload)
      ElMessage.success('集群添加成功')
    }
    showCreateDialog.value = false
    editingId.value = null
    loadClusters()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.message || '保存失败')
  }
}

const handleImport = async () => {
  importing.value = true
  try {
    await axios.post('/api/k8s-clusters/import-kubeconfig', importData)
    ElMessage.success('Kubeconfig 导入成功')
    showImportDialog.value = false
    Object.assign(importData, { name: '', context: '', cluster_type: 'self', kubeconfig: '', verify_tls: true })
    await loadClusters()
  } catch (error:any) { ElMessage.error(error.response?.data?.message || 'Kubeconfig 导入失败') }
  finally { importing.value = false }
}

const openCredentialAudit = async (cluster:any) => {
  auditVisible.value = true
  auditLoading.value = true
  try {
    const response = await axios.get(`/api/k8s-clusters/${cluster.id}/credential-audits`)
    credentialAudits.value = response.data.data?.items || []
  } finally { auditLoading.value = false }
}

const handleDelete = async (cluster: any) => {
  try {
    await ElMessageBox.confirm(`确定删除集群 "${cluster.name}" 吗?`, '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await axios.delete(`/api/k8s-clusters/${cluster.id}`)
    ElMessage.success('集群删除成功')
    loadClusters()
  } catch (error) {
    ElMessage.error('删除失败')
  }
}

const handleTestConnection = async (cluster: any) => {
  try {
    await axios.post(`/api/k8s-clusters/${cluster.id}/test-connection`)
    ElMessage.success('连接测试成功')
  } catch (error: any) {
    ElMessage.error(error.response?.data?.message || error.message || '连接测试失败')
  }
}

const handleSyncResources = async (cluster: any) => {
  try {
    await axios.post(`/api/k8s-clusters/${cluster.id}/sync`)
    ElMessage.success('资源同步已完成')
    await loadClusters()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.message || error.message || '资源同步失败')
  }
}

const handleSyncAll = async () => {
  const active = syncTargets.value
  if (!active.length) { ElMessage.warning('没有可同步的在线集群'); return }
  syncingAll.value = true
  try {
    const results = await Promise.allSettled(active.map((cluster:any) => axios.post(`/api/k8s-clusters/${cluster.id}/sync`)))
    const failed = results.filter((item) => item.status === 'rejected').length
    if (failed) ElMessage.warning(`${active.length - failed} 个集群同步成功，${failed} 个失败`)
    else ElMessage.success(`${active.length} 个集群同步完成`)
    await loadClusters()
  } finally { syncingAll.value = false }
}

const rowActions = (row: any) => [
  { label: '连接测试', show: canManage.value, icon: Connection, type: 'primary', pinned: true, onClick: () => handleTestConnection(row) },
  { label: '同步资源', show: canManage.value, icon: Refresh, type: 'info', onClick: () => handleSyncResources(row) },
  { label: '编辑', show: canManage.value, icon: Edit, type: 'warning', onClick: () => handleEdit(row) },
  { label: '凭据审计', icon: Document, type: 'info', onClick: () => openCredentialAudit(row) },
  { label: '删除', show: canManage.value, icon: Delete, type: 'danger', onClick: () => handleDelete(row) },
]

const credentialTag = (status:string) => status === 'healthy' ? 'success' : status === 'expiring' ? 'warning' : status === 'expired' ? 'danger' : 'info'
const credentialLabel = (status:string) => ({ healthy: '健康', expiring: '即将到期', expired: '已过期', unknown: '未知' } as Record<string,string>)[status] || '未知'
const clusterStatusType = (status:string) => status === 'active' ? 'success' : ['inactive', 'inventory'].includes(status) ? 'info' : 'danger'
const clusterStatusLabel = (status:string) => ({ active: '在线', inactive: '已停用', inventory: '仅目录', error: '异常' } as Record<string,string>)[status] || status || '未知'
const formatTime = (value:string) => value ? new Date(value).toLocaleString() : '-'

onMounted(() => {
  loadClusters()
})
</script>

<style scoped lang="less">
.page-container {
  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;

    h2 {
      margin: 0;
      font-size: 18px;
    }
  }

  .filter-row {
    margin-bottom: 20px;
  }

  .tls-warning {
    margin: -4px 0 18px 100px;
    width: calc(100% - 100px);
  }

  .import-form { margin-top: 18px; }
  code { color: var(--text-secondary); font: 11px var(--font-mono); }
  .field-unit { margin-left: 10px; color: var(--text-secondary); }
  .window-separator { margin: 0 10px; color: var(--text-tertiary); }
  .policy-alert { margin: -4px 0 18px 100px; width: calc(100% - 100px); }
  .policy-note { margin-top: 4px; color: var(--text-tertiary); font: 10px var(--font-mono); }
}
</style>
