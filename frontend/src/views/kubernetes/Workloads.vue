<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <h2>Workload管理</h2>
      </template>

      <!-- 筛选 -->
      <el-row :gutter="20" class="filter-row">
        <el-col :span="6">
          <el-select v-model="selectedCluster" placeholder="选择集群" clearable @change="loadWorkloads">
            <el-option
              v-for="cluster in clusters"
              :key="cluster.id"
              :label="cluster.name"
              :value="cluster.id"
            />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.namespace" placeholder="命名空间" clearable />
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.name" placeholder="Workload名称" clearable />
        </el-col>
        <el-col :span="6">
          <el-button @click="handleSearch">查询</el-button>
        </el-col>
      </el-row>

      <!-- Workload列表 -->
      <el-table :data="workloads" stripe style="margin-top: 20px" v-loading="loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="name" label="Workload名称" />
        <el-table-column prop="namespace" label="命名空间" width="150" />
        <el-table-column prop="type" label="类型" width="120">
          <template #default="{ row }">
            <el-tag>{{ row.type || 'Deployment' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="replicas" label="副本数" width="100" />
        <el-table-column prop="ready_replicas" label="就绪副本" width="100" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'Running' ? 'success' : 'warning'">
              {{ row.status || 'Unknown' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="130">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { View, Document } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const clusters = ref([])
const workloads = ref([])
const selectedCluster = ref<number | null>(null)

const filters = reactive({
  namespace: '',
  name: '',
})

const loadClusters = async () => {
  try {
    const response = await axios.get('/api/k8s-clusters/')
    clusters.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载集群列表失败')
  }
}

const loadWorkloads = async () => {
  if (!selectedCluster.value) {
    workloads.value = []
    return
  }

  loading.value = true
  try {
    const response = await axios.get(`/api/k8s-clusters/${selectedCluster.value}/workloads`)
    workloads.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载Workload列表失败')
  } finally {
    loading.value = false
  }
}

const handleSearch = () => {
  loadWorkloads()
}

const handleViewPods = (workload: any) => {
  ElMessage.info(`查看 ${workload.name} 的Pod`)
}

const handleViewDetails = (workload: any) => {
  ElMessage.info(`查看 ${workload.name} 的详细信息`)
}

const rowActions = (row: any) => [
  { label: '查看Pod', icon: View, pinned: true, type: 'primary', onClick: () => handleViewPods(row) },
  { label: '详情', icon: Document, type: 'info', onClick: () => handleViewDetails(row) },
]

onMounted(() => {
  loadClusters()
})
</script>

<style scoped lang="less">
.page-container {
  h2 {
    margin: 0;
    font-size: 18px;
  }

  .filter-row {
    margin-bottom: 20px;
  }
}
</style>
