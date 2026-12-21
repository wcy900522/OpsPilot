<template>
  <div class="page-container cicd-page ui-workbench">
    <PageHeader title="CI平台管理" icon="Setting" accent="var(--color-primary)">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="loadPlatforms">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openDialog()">添加平台</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="table-panel">
      <el-table :data="platforms" stripe v-loading="(loading) || pageQueryState.loading">
        <el-table-column prop="name" label="平台名称" min-width="160" />
        <el-table-column prop="platform_type" label="类型" width="140">
          <template #default="{ row }">{{ platformLabel(row.platform_type) }}</template>
        </el-table-column>
        <el-table-column prop="base_url" label="地址" min-width="240" show-overflow-tooltip />
        <el-table-column prop="pipeline_count" label="流水线" width="100" />
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status || 'unknown'" />
          </template>
        </el-table-column>
        <el-table-column prop="updated_at" label="更新时间" width="180" />
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="platformActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑CI平台' : '添加CI平台'" width="620px" destroy-on-close>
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
      <div class="remote-toolbar">
        <el-button :loading="remoteLoading" @click="loadRemoteProjects">读取项目</el-button>
        <el-select v-model="selectedProjectKey" filterable placeholder="选择项目" class="project-select" @change="loadRemotePipelines">
          <el-option v-for="project in remoteProjects" :key="project.key" :label="project.name" :value="project.key" />
        </el-select>
      </div>
      <el-table :data="remotePipelines" stripe v-loading="(remoteLoading) || pageQueryState.loading" max-height="360">
        <el-table-column prop="name" label="流水线" min-width="180" />
        <el-table-column prop="key" label="Key" width="200" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status || 'unknown'" />
          </template>
        </el-table-column>
        <el-table-column prop="url" label="地址" min-width="240" show-overflow-tooltip />
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Connection, Link, Edit, Delete } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as cicdApi from '@/api/cicd'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const saving = ref(false)
const platforms = ref([])
const dialogVisible = ref(false)
const editingId = ref(null)
const remoteVisible = ref(false)
const remoteLoading = ref(false)
const remotePlatform = ref(null)
const remoteProjects = ref([])
const remotePipelines = ref([])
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

const loadPlatforms = async () => {
  return pageQueryState.run("loadPlatforms", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const _queriedValue0 = await cicdApi.listPlatforms();
 if (!_isCurrentQuery()) return;
 platforms.value = _queriedValue0;
 if (!_isCurrentQuery()) return;

  } finally {
    loading.value = false
  }

  })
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
  } finally {
    saving.value = false
  }
}

const testConnection = async (platform) => {
  await cicdApi.testPlatform(platform.id)
  ElMessage.success('连接正常')
  await loadPlatforms()
}

const removePlatform = async (platform) => {
  await ElMessageBox.confirm(`确定删除平台 "${platform.name}" 吗？关联流水线会一并删除。`, '删除CI平台', {
    type: 'warning',
    confirmButtonText: '删除',
    cancelButtonText: '取消',
  })
  await cicdApi.deletePlatform(platform.id)
  ElMessage.success('平台已删除')
  await loadPlatforms()
}

const openRemote = async (platform) => {
  remotePlatform.value = platform
  remoteProjects.value = []
  remotePipelines.value = []
  selectedProjectKey.value = ''
  remoteVisible.value = true
  await loadRemoteProjects()
}

const loadRemoteProjects = async () => {
  return pageQueryState.run("loadRemoteProjects", async (_isCurrentQuery) => {

  if (!remotePlatform.value) return
  remoteLoading.value = true
  try {
    const _queriedValue1 = await cicdApi.listRemoteProjects(remotePlatform.value.id);
 if (!_isCurrentQuery()) return;
 remoteProjects.value = _queriedValue1;
 if (!_isCurrentQuery()) return;

  } finally {
    remoteLoading.value = false
  }

  })
}

const loadRemotePipelines = async () => {
  return pageQueryState.run("loadRemotePipelines", async (_isCurrentQuery) => {

  if (!remotePlatform.value || !selectedProjectKey.value) return
  remoteLoading.value = true
  try {
    const _queriedValue2 = await cicdApi.listRemotePipelines(remotePlatform.value.id, { project_key: selectedProjectKey.value });
 if (!_isCurrentQuery()) return;
 remotePipelines.value = _queriedValue2;
 if (!_isCurrentQuery()) return;

  } finally {
    remoteLoading.value = false
  }

  })
}

const platformActions = (row) => [
  { label: '测试', icon: Connection, type: 'primary', pinned: true, onClick: () => testConnection(row) },
  { label: '远端', icon: Link, onClick: () => openRemote(row) },
  { label: '编辑', icon: Edit, type: 'warning', onClick: () => openDialog(row) },
  { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => removePlatform(row) },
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
.remote-toolbar {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
}
.project-select {
  width: 360px;
}
@media (max-width: 768px) {
  .remote-toolbar {
    flex-direction: column;
  }
  .project-select {
    width: 100%;
  }
}
</style>
