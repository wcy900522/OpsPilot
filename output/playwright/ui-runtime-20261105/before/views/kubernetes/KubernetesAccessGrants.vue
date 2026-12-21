<template>
  <section class="access-page">
    <PageHeader
      title="Kubernetes 访问授权"
      description="动作权限由 RBAC 控制，数据范围在集群与 Namespace 维度收敛"
      icon="Key"
      accent="#4dcbff"
    >
      <template #actions>
        <el-button :loading="loading" @click="loadGrants"><el-icon><Refresh /></el-icon>刷新</el-button>
        <el-button type="primary" @click="openCreate"><el-icon><Plus /></el-icon>新增授权</el-button>
      </template>
    </PageHeader>

    <div class="policy-note">
      <el-icon><Lock /></el-icon>
      <div>
        <strong>默认拒绝，管理员全局放行</strong>
        <span><code>*</code> 表示集群级授权，可访问节点、PV、StorageClass 和全部 Namespace；具体 Namespace 授权不会获得集群级资源。</span>
      </div>
    </div>

    <div class="filter-row">
      <el-select v-model="clusterFilter" clearable placeholder="全部集群" @change="loadGrants">
        <el-option v-for="item in subjects.clusters" :key="item.id" :label="item.name" :value="item.id" />
      </el-select>
      <span>共 {{ grants.length }} 条有效或待生效授权</span>
    </div>

    <div class="table-shell">
      <el-table :data="grants" v-loading="loading" stripe>
        <el-table-column prop="cluster_name" label="集群" min-width="180" />
        <el-table-column prop="namespace" label="范围" min-width="180">
          <template #default="{ row }">
            <el-tag :type="row.namespace === '*' ? 'warning' : 'primary'" effect="dark">
              {{ row.namespace === '*' ? 'Cluster / All Namespaces' : row.namespace }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="subject_type" label="主体类型" width="110" />
        <el-table-column prop="subject_name" label="用户 / 角色" min-width="170" />
        <el-table-column prop="expires_at" label="过期时间" width="190">
          <template #default="{ row }">{{ row.expires_at ? new Date(row.expires_at).toLocaleString() : '永久' }}</template>
        </el-table-column>
        <el-table-column prop="note" label="说明" min-width="220" show-overflow-tooltip />
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="danger" @click="removeGrant(row)">撤销</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dialogVisible" title="新增 Kubernetes 访问授权" width="min(620px, 92vw)" destroy-on-close>
      <el-form label-width="110px">
        <el-form-item label="授权主体">
          <el-radio-group v-model="form.subject_type" @change="resetSubject">
            <el-radio-button value="user">用户</el-radio-button>
            <el-radio-button value="role">角色</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="form.subject_type === 'user' ? '用户' : '角色'" required>
          <el-select v-if="form.subject_type === 'user'" v-model="form.user_id" filterable placeholder="选择用户" style="width:100%">
            <el-option v-for="item in subjects.users" :key="item.id" :label="`${item.name} · ${item.role}`" :value="item.id" />
          </el-select>
          <el-select v-else v-model="form.role_id" filterable placeholder="选择角色" style="width:100%">
            <el-option v-for="item in subjects.roles" :key="item.id" :label="`${item.name} · ${item.code}`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="集群" required>
          <el-select v-model="form.cluster_id" filterable placeholder="选择集群" style="width:100%" @change="loadNamespaces">
            <el-option v-for="item in subjects.clusters" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="数据范围" required>
          <el-select v-model="form.namespace" filterable allow-create default-first-option style="width:100%">
            <el-option label="集群级 / 全部 Namespace (*)" value="*" />
            <el-option v-for="item in namespaceOptions" :key="item.name" :label="item.name" :value="item.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="过期时间">
          <el-date-picker v-model="form.expires_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" placeholder="永久授权" style="width:100%" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="form.note" type="textarea" :rows="3" maxlength="1000" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveGrant">创建授权</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Lock, Plus, Refresh } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import * as k8sApi from '@/api/kubernetes'

const loading = ref(false), saving = ref(false), dialogVisible = ref(false)
const grants = ref<any[]>([]), namespaceOptions = ref<any[]>([]), clusterFilter = ref<number | null>(null)
const subjects = reactive<any>({ users: [], roles: [], clusters: [] })
const form = reactive<any>({ subject_type: 'user', user_id: null, role_id: null, cluster_id: null, namespace: '*', expires_at: null, note: '' })

async function loadSubjects() {
  const data:any = await k8sApi.listAccessSubjects()
  Object.assign(subjects, data)
}

async function loadGrants() {
  loading.value = true
  try {
    const data:any = await k8sApi.listAccessGrants({ cluster_id: clusterFilter.value || undefined })
    grants.value = data.items || []
  } finally { loading.value = false }
}

function resetSubject() { form.user_id = null; form.role_id = null }

async function loadNamespaces() {
  namespaceOptions.value = []
  if (!form.cluster_id) return
  try {
    const data:any = await k8sApi.listResources(form.cluster_id, 'namespaces', { limit: 500 })
    namespaceOptions.value = data.items || []
  } catch {
    // Manual Namespace entry remains available if the cluster is offline.
  }
}

function openCreate() {
  Object.assign(form, { subject_type: 'user', user_id: null, role_id: null, cluster_id: null, namespace: '*', expires_at: null, note: '' })
  namespaceOptions.value = []
  dialogVisible.value = true
}

async function saveGrant() {
  if (!form.cluster_id || (form.subject_type === 'user' ? !form.user_id : !form.role_id)) {
    ElMessage.warning('请选择授权主体和集群')
    return
  }
  saving.value = true
  try {
    await k8sApi.createAccessGrant({
      cluster_id: form.cluster_id,
      namespace: form.namespace,
      user_id: form.subject_type === 'user' ? form.user_id : null,
      role_id: form.subject_type === 'role' ? form.role_id : null,
      expires_at: form.expires_at || null,
      note: form.note || null,
    })
    ElMessage.success('访问授权已创建')
    dialogVisible.value = false
    await loadGrants()
  } finally { saving.value = false }
}

async function removeGrant(row:any) {
  await ElMessageBox.confirm(`确认撤销 ${row.subject_name} 对 ${row.cluster_name}/${row.namespace} 的访问？`, '撤销授权', { type: 'warning' })
  await k8sApi.deleteAccessGrant(row.id)
  ElMessage.success('访问授权已撤销')
  await loadGrants()
}

onMounted(async () => { await Promise.all([loadSubjects(), loadGrants()]) })
</script>

<style scoped>
.policy-note { display:flex; align-items:center; gap:13px; margin:16px 0; padding:14px 16px; border:1px solid var(--accent-border); border-radius:var(--radius-card); background:var(--color-primary-soft); color:var(--color-primary-light); }
.policy-note > div { display:flex; flex-direction:column; gap:4px; }.policy-note span { color:var(--text-secondary); font-size:12px; }.policy-note code { color:var(--color-warning); }
.filter-row { display:flex; align-items:center; justify-content:space-between; gap:16px; margin-bottom:14px; }.filter-row .el-select { width:240px; }.filter-row span { color:var(--text-tertiary); font-size:12px; }
.table-shell { overflow:hidden; border:1px solid var(--border-color); border-radius:var(--radius-card); background:var(--bg-container); box-shadow:var(--shadow-panel); }
</style>
