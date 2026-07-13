<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>集群管理</h2>
          <el-button type="primary" @click="showCreateDialog = true">
            添加集群
          </el-button>
        </div>
      </template>

      <!-- 筛选 -->
      <el-row :gutter="20" class="filter-row">
        <el-col :span="8">
          <el-input v-model="filters.name" placeholder="集群名称" clearable />
        </el-col>
        <el-col :span="8">
          <el-select v-model="filters.cluster_type" placeholder="集群类型" clearable>
            <el-option label="ACK" value="ack" />
            <el-option label="TKE" value="tke" />
            <el-option label="EKS" value="eks" />
            <el-option label="自建" value="self" />
          </el-select>
        </el-col>
        <el-col :span="8">
          <el-button @click="handleSearch">查询</el-button>
          <el-button @click="handleReset">重置</el-button>
        </el-col>
      </el-row>

      <!-- 集群列表 -->
      <el-table :data="clusters" stripe style="margin-top: 20px" v-loading="loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="name" label="集群名称" />
        <el-table-column prop="cluster_type" label="集群类型" width="120">
          <template #default="{ row }">
            <el-tag>{{ row.cluster_type?.toUpperCase() || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag
              :type="row.status === 'active' ? 'success' : 'warning'"
            >
              {{ row.status === 'active' ? '正常' : '异常' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="environment" label="环境" width="100" />
        <el-table-column prop="api_server" label="API Server" />
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 创建/编辑对话框 -->
    <el-dialog
      v-model="showCreateDialog"
      :title="editingId ? '编辑集群' : '添加集群'"
      width="700px"
    >
      <el-form :model="formData" label-width="100px">
        <el-form-item label="集群名称">
          <el-input v-model="formData.name" placeholder="请输入集群名称" />
        </el-form-item>
        <el-form-item label="集群类型">
          <el-select v-model="formData.cluster_type" placeholder="请选择集群类型">
            <el-option label="ACK" value="ack" />
            <el-option label="TKE" value="tke" />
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
        <el-form-item label="访问Token">
          <el-input
            v-model="formData.token"
            type="password"
            show-password
            placeholder="请输入访问Token"
          />
        </el-form-item>
        <el-form-item label="证书">
          <el-input
            v-model="formData.ca_cert"
            type="textarea"
            rows="4"
            placeholder="请输入CA证书"
          />
        </el-form-item>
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
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection, Refresh, Edit, Delete } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const clusters = ref([])
const showCreateDialog = ref(false)
const editingId = ref<number | null>(null)

const filters = reactive({
  name: '',
  cluster_type: '',
})

const formData = reactive({
  name: '',
  cluster_type: '',
  api_server: '',
  token: '',
  ca_cert: '',
  environment: '',
})

const loadClusters = async () => {
  loading.value = true
  try {
    const response = await axios.get('/api/k8s-clusters/')
    clusters.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载集群列表失败')
  } finally {
    loading.value = false
  }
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
  formData.token = cluster.token || ''
  formData.ca_cert = cluster.ca_cert || ''
  formData.environment = cluster.environment
  showCreateDialog.value = true
}

const handleSave = async () => {
  try {
    if (editingId.value) {
      await axios.put(`/api/k8s-clusters/${editingId.value}`, formData)
      ElMessage.success('集群更新成功')
    } else {
      await axios.post('/api/k8s-clusters/', formData)
      ElMessage.success('集群添加成功')
    }
    showCreateDialog.value = false
    editingId.value = null
    loadClusters()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.message || '保存失败')
  }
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
  } catch (error) {
    ElMessage.error('连接测试失败')
  }
}

const handleSyncResources = async (cluster: any) => {
  try {
    await axios.post(`/api/k8s-clusters/${cluster.id}/sync`)
    ElMessage.success('资源同步已启动')
  } catch (error) {
    ElMessage.error('资源同步失败')
  }
}

const rowActions = (row: any) => [
  { label: '连接测试', icon: Connection, type: 'primary', pinned: true, onClick: () => handleTestConnection(row) },
  { label: '同步资源', icon: Refresh, type: 'info', onClick: () => handleSyncResources(row) },
  { label: '编辑', icon: Edit, type: 'warning', onClick: () => handleEdit(row) },
  { label: '删除', icon: Delete, type: 'danger', onClick: () => handleDelete(row) },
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
