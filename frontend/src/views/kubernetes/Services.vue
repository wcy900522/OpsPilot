<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>Service管理</h2>
          <el-button type="primary" @click="showCreateDialog = true">
            创建Service
          </el-button>
        </div>
      </template>

      <!-- 筛选 -->
      <el-row :gutter="20" class="filter-row">
        <el-col :span="6">
          <el-select v-model="selectedCluster" placeholder="选择集群" clearable @change="loadServices">
            <el-option
              v-for="cluster in clusters"
              :key="cluster.id"
              :label="cluster.name"
              :value="cluster.id"
            />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.name" placeholder="Service名称" clearable />
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.namespace" placeholder="命名空间" clearable />
        </el-col>
        <el-col :span="6">
          <el-button @click="handleSearch">查询</el-button>
        </el-col>
      </el-row>

      <!-- Service列表 -->
      <el-table :data="services" stripe style="margin-top: 20px" v-loading="loading">
        <el-table-column prop="name" label="Service名称" />
        <el-table-column prop="namespace" label="命名空间" width="150" />
        <el-table-column prop="type" label="类型" width="120">
          <template #default="{ row }">
            <el-tag>{{ row.type || 'ClusterIP' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="cluster_ip" label="Cluster IP" width="150" />
        <el-table-column prop="external_ip" label="External IP" width="150" />
        <el-table-column prop="ports" label="端口" width="150">
          <template #default="{ row }">
            {{ row.ports?.join(', ') || '-' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 创建对话框 -->
    <el-dialog v-model="showCreateDialog" title="创建Service" width="600px">
      <el-form :model="formData" label-width="100px">
        <el-form-item label="Service名称">
          <el-input v-model="formData.name" placeholder="请输入Service名称" />
        </el-form-item>
        <el-form-item label="命名空间">
          <el-input v-model="formData.namespace" placeholder="default" />
        </el-form-item>
        <el-form-item label="Service类型">
          <el-select v-model="formData.type" placeholder="请选择类型">
            <el-option label="ClusterIP" value="ClusterIP" />
            <el-option label="NodePort" value="NodePort" />
            <el-option label="LoadBalancer" value="LoadBalancer" />
            <el-option label="ExternalName" value="ExternalName" />
          </el-select>
        </el-form-item>
        <el-form-item label="YAML">
          <el-input v-model="formData.yaml" type="textarea" rows="8" placeholder="YAML配置" />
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
import { Document, Delete } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const clusters = ref([])
const services = ref([])
const selectedCluster = ref<number | null>(null)
const showCreateDialog = ref(false)

const filters = reactive({
  name: '',
  namespace: '',
})

const formData = reactive({
  name: '',
  namespace: 'default',
  type: 'ClusterIP',
  yaml: '',
})

const loadClusters = async () => {
  try {
    const response = await axios.get('/api/k8s-clusters/')
    clusters.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载集群列表失败')
  }
}

const loadServices = async () => {
  if (!selectedCluster.value) {
    services.value = []
    return
  }

  loading.value = true
  try {
    const response = await axios.get(`/api/k8s-clusters/${selectedCluster.value}/services`)
    services.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载Service列表失败')
  } finally {
    loading.value = false
  }
}

const handleSearch = () => {
  loadServices()
}

const handleCreate = async () => {
  try {
    await axios.post(`/api/k8s-clusters/${selectedCluster.value}/services`, formData)
    ElMessage.success('Service创建成功')
    showCreateDialog.value = false
    loadServices()
  } catch (error) {
    ElMessage.error('创建失败')
  }
}

const handleDelete = async (service: any) => {
  try {
    await ElMessageBox.confirm(`确定删除Service "${service.name}" 吗?`, '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await axios.delete(`/api/k8s-clusters/${selectedCluster.value}/services/${service.name}`)
    ElMessage.success('Service删除成功')
    loadServices()
  } catch (error) {
    ElMessage.error('删除失败')
  }
}

const handleViewDetail = (service: any) => {
  ElMessage.info(`查看Service ${service.name} 的详情`)
}

const rowActions = (row: any) => [
  { label: '详情', icon: Document, pinned: true, type: 'info', onClick: () => handleViewDetail(row) },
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
