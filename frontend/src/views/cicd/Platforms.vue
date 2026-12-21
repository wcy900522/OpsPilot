<template>
  <ListWorkbench title="CI 平台管理" description="维护构建与交付平台连接，按需检查连通性及远端项目。" icon="Setting" :total="error ? null : filteredPlatforms.length" :count="filteredPlatforms.length" :loading="loading" :error="error" :observed-at="observedAt" note="平台状态来自最近一次连接检查；更新时间不代表实时连接健康。" @refresh="loadPlatforms">
    <template #actions><el-button type="primary" :icon="Plus" v-if="canEditPlatforms" @click="openDialog()">添加平台</el-button></template>
    <template #filters><el-input v-model="keyword" class="list-filter-search" clearable placeholder="平台名称 / 类型 / 地址" aria-label="平台检索" /><div class="list-filter-actions"><el-button @click="keyword = ''">重置</el-button></div></template>

      <el-table class="list-data-table" :data="filteredPlatforms" stripe v-loading="loading">
        <el-table-column v-bind="listColumns.name" prop="name" label="平台名称" />
        <el-table-column prop="platform_type" label="类型" width="140">
          <template #default="{ row }">{{ platformLabel(row.platform_type) }}</template>
        </el-table-column>
        <el-table-column prop="base_url" label="地址" min-width="240" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.quantity" prop="pipeline_count" label="流水线" />
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status || 'unknown'" />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" label="更新时间"><template #default="{ row }">{{ formatTime(row.updated_at) }}</template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="platformActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="error" :loading="loading" :filtered="!!keyword" title="尚未配置 CI 平台" @retry="loadPlatforms" @reset="keyword = ''" /></template></el-table>
    <template #overlays>
    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑CI平台' : '添加CI平台'" width="620px" destroy-on-close>
      <p v-if="editingId" class="credential-note">凭据留空表示保留已有配置。</p>
      <el-form :model="form" label-width="110px">
        <el-form-item label="平台名称" required>
          <el-input v-model="form.name" maxlength="128" />
        </el-form-item>
        <el-form-item label="平台类型" required>
          <el-select v-model="form.platform_type" class="w-full">
            <el-option label="Jenkins" value="jenkins" />
            <el-option label="GitLab CI" value="gitlab_ci" />
            <el-option label="GitHub Actions" value="github_actions" />
            <el-option label="ArgoCD" value="argocd" />
          </el-select>
        </el-form-item>
        <el-form-item label="基础URL" required>
          <el-input v-model="form.base_url" placeholder="https://ci.example.com" />
        </el-form-item>
        <el-form-item label="API Token" :required="!editingId">
          <el-input v-model="form.api_token" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-form-item label="Webhook密钥">
          <el-input v-model="form.webhook_secret" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" type="textarea" :rows="3" maxlength="2000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="savePlatform">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="remoteVisible" :title="remotePlatform ? `${remotePlatform.name} 远端资源` : '远端资源'" width="860px">
      <QueryFeedback v-if="projectState.error" :state="projectState" />
      <ListFilterBar>
        <el-button :loading="projectState.loading" @click="loadRemoteProjects">读取项目</el-button>
        <el-select v-model="selectedProjectKey" filterable placeholder="选择项目" class="project-select" :disabled="projectState.loading || !!projectState.error" @change="loadRemotePipelines">
          <el-option v-for="project in remoteProjects" :key="project.key" :label="project.name" :value="project.key" />
        </el-select>
      </ListFilterBar>
      <QueryFeedback v-if="remoteState.error" :state="remoteState" />
      <DataTableCard>
        <el-table class="list-data-table" :data="remotePipelines" stripe v-loading="remoteState.loading" max-height="360">
        <el-table-column v-bind="listColumns.name" prop="name" label="流水线" />
        <el-table-column v-bind="listColumns.key" prop="key" label="Key" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status || 'unknown'" />
          </template>
        </el-table-column>
        <el-table-column prop="url" label="地址" min-width="240" show-overflow-tooltip />
      <template #empty><ListEmptyState :error="remoteState.error || projectState.error" :loading="remoteState.loading || projectState.loading" :title="selectedProjectKey ? '该项目暂无流水线' : '选择项目查看远端流水线'" @retry="projectState.error ? loadRemoteProjects() : loadRemotePipelines()" /></template></el-table>
      </DataTableCard>
    </el-dialog>
    </template>
  </ListWorkbench>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { useAuthStore } from '@/stores/auth'
const deliveryAuth=useAuthStore()
const canEditPlatforms=computed(()=>deliveryAuth.user?.role==='admin')
import { computed, watch, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Connection, Link, Edit, Delete } from '@element-plus/icons-vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as cicdApi from '@/api/cicd'
import { useListQuery } from '@/composables/useListQuery'
import { useAsyncResource } from '@/composables/useAsyncResource'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import { formatTime } from '@/utils/format'
const { rows: platforms, total, loading, error, observedAt, loadData: loadPlatforms } = useListQuery(cicdApi.listPlatforms, {}, { paged: false })
const keyword = ref('')
const filteredPlatforms = computed(() => platforms.value.filter(item => [item.name, item.base_url, platformLabel(item.platform_type)].join(' ').toLowerCase().includes(keyword.value.trim().toLowerCase())))
const testing = ref(null)


const saving = ref(false)
const dialogVisible = ref(false)
const editingId = ref(null)
const remoteVisible = ref(false)
const remotePlatform = ref(null)
const selectedProjectKey = ref('')

const form = reactive({
  name: '',
  platform_type: 'jenkins',
  base_url: '',
  api_token: '',
  webhook_secret: '',
  remark: '',
})

const platformLabel = (value) => ({
  jenkins: 'Jenkins',
  gitlab: 'GitLab',
  gitlab_ci: 'GitLab CI',
  github: 'GitHub',
  github_actions: 'GitHub Actions',
  argocd: 'ArgoCD',
}[value] || value || '-')

const cleanPayload = (payload) => Object.fromEntries(Object.entries(payload).filter(([, value]) => value !== '' && value !== null && value !== undefined))

const resetForm = () => {
  form.name = ''
  form.platform_type = 'jenkins'
  form.base_url = ''
  form.api_token = ''
  form.webhook_secret = ''
  form.remark = ''
}

const openDialog = (platform = null) => {
  editingId.value = platform?.id || null
  if (platform) {
    form.name = platform.name
    form.platform_type = platform.platform_type
    form.base_url = platform.base_url
    form.api_token = ''
    form.webhook_secret = ''
    form.remark = platform.remark || ''
  } else {
    resetForm()
  }
  dialogVisible.value = true
}

const savePlatform = async () => {
  if (saving.value) return
  if (!form.name || !form.base_url || (!editingId.value && !form.api_token)) {
    ElMessage.warning('请填写平台名称、地址和Token')
    return
  }
  saving.value = true
  try {
    const payload = cleanPayload({ ...form })
    if (editingId.value) {
      await cicdApi.updatePlatform(editingId.value, payload)
      ElMessage.success('平台已更新')
    } else {
      await cicdApi.createPlatform(payload)
      ElMessage.success('平台已创建')
    }
    dialogVisible.value = false
    await loadPlatforms()
  } catch { /* API interceptor reports errors. */ } finally {
    saving.value = false
  }
}

const testConnection = async platform => {
  if (testing.value != null) return
  testing.value = platform.id
  try {
    const result = await cicdApi.testPlatform(platform.id)
    if (result.status === 'active') ElMessage.success('连接正常')
    else ElMessage.warning('连接检查未通过，请核对平台配置')
    await loadPlatforms()
  } catch { /* API interceptor reports errors. */ } finally { testing.value = null }
}
const removePlatform = async platform => {
  const result = await ElMessageBox.confirm(`确定删除平台「${platform.name}」？关联流水线会一并删除。`, '删除 CI 平台', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }).catch(() => null)
  if (!result) return
  if (testing.value != null) return
  testing.value = platform.id
  try { await cicdApi.deletePlatform(platform.id); ElMessage.success('平台已删除'); await loadPlatforms() }
  catch { /* API interceptor reports errors. */ } finally { testing.value = null }
}
const projectState = useAsyncResource(id => cicdApi.listRemoteProjects(id), [])
const remoteState = useAsyncResource((id, key) => cicdApi.listRemotePipelines(id, { project_key: key }), [])
const remoteProjects = computed(() => projectState.data)
const remotePipelines = computed(() => remoteState.data)
watch(remoteVisible, open => { if (!open) { projectState.clear(); remoteState.clear() } })

const openRemote = async (platform) => {
  remotePlatform.value = platform
  projectState.clear()
  remoteState.clear()
  selectedProjectKey.value = ''
  remoteVisible.value = true
  await loadRemoteProjects()
}

const loadRemoteProjects = () => {
  selectedProjectKey.value = ''
  remoteState.clear()
  return remotePlatform.value ? projectState.load(remotePlatform.value.id) : Promise.resolve()
}
const loadRemotePipelines = () => {
  remoteState.clear()
  return remotePlatform.value && selectedProjectKey.value ? remoteState.load(remotePlatform.value.id, selectedProjectKey.value) : Promise.resolve()
}

const platformActions = (row) => [
  { label: '测试', icon: Connection, type: 'primary', pinned: true, loading: testing.value === row.id, disabled: testing.value != null, onClick: () => testConnection(row) },
  { label: '远端', icon: Link, onClick: () => openRemote(row) },
  { label: '编辑', show: canEditPlatforms.value, icon: Edit, type: 'warning', onClick: () => openDialog(row) },
  { label: '删除', show: canEditPlatforms.value, icon: Delete, type: 'danger', divided: true, disabled: testing.value != null, onClick: () => removePlatform(row) },
]

onMounted(loadPlatforms)
</script>

<style scoped>
.cicd-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.table-panel {
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.w-full {
  width: 100%;
}
.credential-note { color: var(--text-tertiary); font-size: 13px; margin-bottom: 16px; }
.project-select {
  width: 360px;
}
@media (max-width: 768px) {
  .credential-note { color: var(--text-tertiary); font-size: 13px; margin-bottom: 16px; }
  .project-select {
    width: 100%;
  }
}
</style>
