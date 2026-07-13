<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>ArgoCD管理</h2>
          <el-button type="primary" @click="showCreateDialog = true">
            创建Application
          </el-button>
        </div>
      </template>

      <!-- 筛选 -->
      <el-row :gutter="20" class="filter-row">
        <el-col :span="6">
          <el-select v-model="selectedCluster" placeholder="选择集群" clearable @change="loadApplications">
            <el-option
              v-for="cluster in clusters"
              :key="cluster.id"
              :label="cluster.name"
              :value="cluster.id"
            />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.name" placeholder="Application名称" clearable />
        </el-col>
        <el-col :span="6">
          <el-select v-model="filters.status" placeholder="同步状态" clearable>
            <el-option label="同步中" value="Syncing" />
            <el-option label="已同步" value="Synced" />
            <el-option label="未同步" value="OutOfSync" />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-button @click="handleSearch">查询</el-button>
        </el-col>
      </el-row>

      <!-- Application列表 -->
      <el-table :data="applications" stripe style="margin-top: 20px" v-loading="loading">
        <el-table-column prop="name" label="Application名称" />
        <el-table-column prop="namespace" label="命名空间" width="150" />
        <el-table-column prop="sync_status" label="同步状态" width="120">
          <template #default="{ row }">
            <el-tag :type="getSyncStatusType(row.sync_status)">
              {{ row.sync_status || 'Unknown' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="health_status" label="健康状态" width="120">
          <template #default="{ row }">
            <el-tag :type="getHealthStatusType(row.health_status)">
              {{ row.health_status || 'Unknown' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="source_repo" label="源仓库" width="200" />
        <el-table-column label="操作" width="140">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 创建Application对话框 -->
    <el-dialog v-model="showCreateDialog" title="创建ArgoCD Application" width="600px">
      <el-form :model="formData" label-width="100px">
        <el-form-item label="Application名称">
          <el-input v-model="formData.name" placeholder="请输入名称" />
        </el-form-item>
        <el-form-item label="命名空间">
          <el-input v-model="formData.namespace" placeholder="argocd" />
        </el-form-item>
        <el-form-item label="Git源">
          <el-input v-model="formData.repoUrl" placeholder="https://github.com/user/repo" />
        </el-form-item>
        <el-form-item label="路径">
          <el-input v-model="formData.path" placeholder="k8s/" />
        </el-form-item>
        <el-form-item label="目标集群">
          <el-input v-model="formData.destination" placeholder="https://kubernetes.default.svc" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreateDialog = false">取消</el-button>
        <el-button type="primary" @click="handleCreate">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, View, RefreshLeft } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const clusters = ref([])
const applications = ref([])
const selectedCluster = ref<number | null>(null)
const showCreateDialog = ref(false)

const filters = reactive({
  name: '',
  status: '',
})

const formData = reactive({
  name: '',
  namespace: 'argocd',
  repoUrl: '',
  path: '',
  destination: '',
})

const getSyncStatusType = (status: string) => {
  const typeMap: Record<string, string> = {
    'Synced': 'success',
    'OutOfSync': 'warning',
    'Syncing': 'info',
    'Unknown': 'danger',
  }
  return typeMap[status] || 'info'
}

const getHealthStatusType = (status: string) => {
  const typeMap: Record<string, string> = {
    'Healthy': 'success',
    'Progressing': 'info',
    'Degraded': 'danger',
    'Unknown': 'warning',
  }
  return typeMap[status] || 'info'
}

const loadClusters = async () => {
  try {
    const response = await axios.get('/api/k8s-clusters/')
    clusters.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载集群列表失败')
  }
}

const loadApplications = async () => {
  if (!selectedCluster.value) {
    applications.value = []
    return
  }

  loading.value = true
  try {
    const response = await axios.get(`/api/k8s-clusters/${selectedCluster.value}/argocd-applications`)
    applications.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载Application列表失败')
  } finally {
    loading.value = false
  }
}

const handleSearch = () => {
  loadApplications()
}

const handleCreate = async () => {
  try {
    await axios.post(`/api/k8s-clusters/${selectedCluster.value}/argocd-applications`, formData)
    ElMessage.success('Application创建成功')
    showCreateDialog.value = false
    loadApplications()
  } catch (error) {
    ElMessage.error('创建失败')
  }
}

const handleSync = async (app: any) => {
  try {
    await axios.post(`/api/argocd-applications/${app.name}/sync`)
    ElMessage.success('同步已启动')
    loadApplications()
  } catch (error) {
    ElMessage.error('同步失败')
  }
}

const handleRollback = async (app: any) => {
  try {
    await ElMessageBox.confirm(`确定回滚Application "${app.name}" 吗?`, '确认', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await axios.post(`/api/argocd-applications/${app.name}/rollback`)
    ElMessage.success('回滚已启动')
    loadApplications()
  } catch (error) {
    ElMessage.error('回滚失败')
  }
}

const handleViewDetail = (app: any) => {
  ElMessage.info(`查看Application ${app.name} 的详情`)
}

const rowActions = (row: any) => [
  { label: '同步', icon: Refresh, type: 'primary', pinned: true, onClick: () => handleSync(row) },
  { label: '详情', icon: View, type: 'info', onClick: () => handleViewDetail(row) },
  { label: '回滚', icon: RefreshLeft, type: 'warning', onClick: () => handleRollback(row) },
]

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
}
</style>
