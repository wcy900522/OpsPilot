<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>命名空间管理</h2>
          <el-button type="primary" @click="showCreateDialog = true">
            创建命名空间
          </el-button>
        </div>
      </template>

      <!-- 筛选 -->
      <el-row :gutter="20" class="filter-row">
        <el-col :span="6">
          <el-select v-model="selectedCluster" placeholder="选择集群" clearable @change="loadNamespaces">
            <el-option
              v-for="cluster in clusters"
              :key="cluster.id"
              :label="cluster.name"
              :value="cluster.id"
            />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.name" placeholder="命名空间名称" clearable />
        </el-col>
        <el-col :span="12">
          <el-button @click="handleSearch">查询</el-button>
        </el-col>
      </el-row>

      <!-- 命名空间列表 -->
      <el-table :data="namespaces" stripe style="margin-top: 20px" v-loading="loading">
        <el-table-column prop="name" label="命名空间名称" />
        <el-table-column prop="labels" label="标签" width="200">
          <template #default="{ row }">
            <el-tag v-for="(v, k) in row.labels" :key="k" style="margin: 2px">
              {{ k }}={{ v }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'Active' ? 'success' : 'warning'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" width="140">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 创建对话框 -->
    <el-dialog v-model="showCreateDialog" title="创建命名空间" width="500px">
      <el-form :model="formData" label-width="100px">
        <el-form-item label="名称">
          <el-input v-model="formData.name" placeholder="请输入命名空间名称" />
        </el-form-item>
        <el-form-item label="标签">
          <el-input v-model="formData.labels" type="textarea" rows="3" placeholder="YAML格式" />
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
import { View, Edit, Delete } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const clusters = ref([])
const namespaces = ref([])
const selectedCluster = ref<number | null>(null)
const showCreateDialog = ref(false)

const filters = reactive({
  name: '',
})

const formData = reactive({
  name: '',
  labels: '',
})

const loadClusters = async () => {
  try {
    const response = await axios.get('/api/k8s-clusters/')
    clusters.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载集群列表失败')
  }
}

const loadNamespaces = async () => {
  if (!selectedCluster.value) {
    namespaces.value = []
    return
  }

  loading.value = true
  try {
    const response = await axios.get(`/api/k8s-clusters/${selectedCluster.value}/namespaces`)
    namespaces.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载命名空间失败')
  } finally {
    loading.value = false
  }
}

const handleSearch = () => {
  loadNamespaces()
}

const handleCreate = async () => {
  try {
    await axios.post(`/api/k8s-clusters/${selectedCluster.value}/namespaces`, {
      name: formData.name,
      labels: formData.labels,
    })
    ElMessage.success('命名空间创建成功')
    showCreateDialog.value = false
    loadNamespaces()
  } catch (error) {
    ElMessage.error('创建失败')
  }
}

const handleDelete = async (ns: any) => {
  try {
    await ElMessageBox.confirm(`确定删除命名空间 "${ns.name}" 吗?`, '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await axios.delete(`/api/k8s-clusters/${selectedCluster.value}/namespaces/${ns.name}`)
    ElMessage.success('命名空间删除成功')
    loadNamespaces()
  } catch (error) {
    ElMessage.error('删除失败')
  }
}

const handleEdit = (ns: any) => {
  ElMessage.info(`编辑命名空间 ${ns.name}`)
}

const handleViewDetail = (ns: any) => {
  ElMessage.info(`查看命名空间 ${ns.name} 的详情`)
}

const rowActions = (row: any) => [
  { label: '编辑', icon: Edit, type: 'warning', pinned: true, onClick: () => handleEdit(row) },
  { label: '详情', icon: View, type: 'info', onClick: () => handleViewDetail(row) },
  {
    label: '删除',
    icon: Delete,
    type: 'danger',
    show: row.name !== 'default' && row.name !== 'kube-system',
    onClick: () => handleDelete(row),
  },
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
