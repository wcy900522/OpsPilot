<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>Helm管理</h2>
          <el-button type="primary" @click="showCreateDialog = true">
            安装Release
          </el-button>
        </div>
      </template>

      <!-- 筛选 -->
      <el-row :gutter="20" class="filter-row">
        <el-col :span="6">
          <el-select v-model="selectedCluster" placeholder="选择集群" clearable @change="loadReleases">
            <el-option
              v-for="cluster in clusters"
              :key="cluster.id"
              :label="cluster.name"
              :value="cluster.id"
            />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.name" placeholder="Release名称" clearable />
        </el-col>
        <el-col :span="6">
          <el-input v-model="filters.namespace" placeholder="命名空间" clearable />
        </el-col>
        <el-col :span="6">
          <el-button @click="handleSearch">查询</el-button>
        </el-col>
      </el-row>

      <!-- Helm Release列表 -->
      <el-table :data="releases" stripe style="margin-top: 20px" v-loading="loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="name" label="Release名称" />
        <el-table-column prop="chart" label="Chart" width="200" />
        <el-table-column prop="namespace" label="命名空间" width="150" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'deployed' ? 'success' : 'warning'">
              {{ row.status || 'unknown' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="version" label="版本" width="100" />
        <el-table-column prop="updated_at" label="更新时间" width="180" />
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 安装Release对话框 -->
    <el-dialog v-model="showCreateDialog" title="安装Helm Release" width="700px">
      <el-form :model="formData" label-width="100px">
        <el-form-item label="集群">
          <el-select v-model="formData.cluster_id" placeholder="请选择集群">
            <el-option
              v-for="cluster in clusters"
              :key="cluster.id"
              :label="cluster.name"
              :value="cluster.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="Release名称">
          <el-input v-model="formData.name" placeholder="请输入Release名称" />
        </el-form-item>
        <el-form-item label="Chart">
          <el-input v-model="formData.chart" placeholder="例如: bitnami/nginx" />
        </el-form-item>
        <el-form-item label="命名空间">
          <el-input v-model="formData.namespace" placeholder="default" />
        </el-form-item>
        <el-form-item label="Values">
          <el-input
            v-model="formData.values"
            type="textarea"
            rows="6"
            placeholder="YAML格式"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreateDialog = false">取消</el-button>
        <el-button type="primary" @click="handleInstall">安装</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Top, View, RefreshLeft, Delete } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const clusters = ref([])
const releases = ref([])
const selectedCluster = ref<number | null>(null)
const showCreateDialog = ref(false)

const filters = reactive({
  name: '',
  namespace: '',
})

const formData = reactive({
  cluster_id: null,
  name: '',
  chart: '',
  namespace: 'default',
  values: '',
})

const loadClusters = async () => {
  try {
    const response = await axios.get('/api/k8s-clusters/')
    clusters.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载集群列表失败')
  }
}

const loadReleases = async () => {
  if (!selectedCluster.value) {
    releases.value = []
    return
  }

  loading.value = true
  try {
    const response = await axios.get(`/api/k8s-clusters/${selectedCluster.value}/helm-releases`)
    releases.value = response.data.data?.items || response.data.data || []
  } catch (error) {
    ElMessage.error('加载Release列表失败')
  } finally {
    loading.value = false
  }
}

const handleSearch = () => {
  loadReleases()
}

const handleInstall = async () => {
  try {
    await axios.post(`/api/k8s-clusters/${formData.cluster_id}/helm-install`, {
      name: formData.name,
      chart: formData.chart,
      namespace: formData.namespace,
      values: formData.values,
    })
    ElMessage.success('Release安装成功')
    showCreateDialog.value = false
    loadReleases()
  } catch (error) {
    ElMessage.error('安装失败')
  }
}

const handleUpgrade = async (release: any) => {
  ElMessage.info(`升级 ${release.name}`)
}

const handleRollback = async (release: any) => {
  try {
    await ElMessageBox.confirm(`确定回滚 ${release.name} 吗?`, '确认', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await axios.post(`/api/helm-releases/${release.id}/rollback`)
    ElMessage.success('回滚成功')
    loadReleases()
  } catch (error) {
    ElMessage.error('回滚失败')
  }
}

const handleUninstall = async (release: any) => {
  try {
    await ElMessageBox.confirm(`确定卸载 ${release.name} 吗?`, '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'danger',
    })
    await axios.delete(`/api/helm-releases/${release.id}`)
    ElMessage.success('卸载成功')
    loadReleases()
  } catch (error) {
    ElMessage.error('卸载失败')
  }
}

const handleViewValues = (release: any) => {
  ElMessage.info(`查看 ${release.name} 的Values`)
}

const rowActions = (row: any) => [
  { label: '升级', icon: Top, type: 'primary', pinned: true, onClick: () => handleUpgrade(row) },
  { label: '查看Values', icon: View, type: 'info', onClick: () => handleViewValues(row) },
  { label: '回滚', icon: RefreshLeft, type: 'warning', onClick: () => handleRollback(row) },
  { label: '卸载', icon: Delete, type: 'danger', onClick: () => handleUninstall(row) },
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
