<template>
  <div class="windows-service-management">
    <el-page-header :icon="Tools" title="Windows 服务管理" content="运维中心" />

    <el-card class="box-card">
      <template #header>
        <div class="card-header">
          <span>服务列表</span>
          <div class="header-actions">
            <el-select
              v-model="selectedResourceId"
              placeholder="选择服务器"
              style="width: 250px"
              clearable
              filterable
              remote
              reserve-keyword
              :remote-method="loadWindowsResources"
              :loading="resourceLoading"
              @visible-change="visible => visible && loadWindowsResources()"
            >
              <el-option
                v-for="resource in windowsResources"
                :key="resource.id"
                :label="formatResourceLabel(resource)"
                :value="resource.id"
              />
            </el-select>
            <el-input
              v-model="searchText"
              placeholder="搜索服务名称"
              style="width: 200px"
              clearable
            />
            <el-button type="primary" @click="loadServices">刷新</el-button>
          </div>
        </div>
      </template>

      <el-table
        v-loading="loading"
        :data="serviceList"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="service_name" label="服务名称" width="150" />
        <el-table-column prop="display_name" label="显示名称" width="250" show-overflow-tooltip />
        <el-table-column prop="state" label="运行状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.state === 'Running' ? 'success' : 'info'">
              {{ row.state }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="startup_type" label="启动类型" width="100" />
        <el-table-column prop="description" label="描述" width="300" show-overflow-tooltip />
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.state === 'Running'"
              type="danger"
              size="small"
              @click="handleServiceAction(row, 'stop')"
              :loading="operatingServiceId === row.service_name"
            >
              停止
            </el-button>
            <el-button
              v-else
              type="success"
              size="small"
              @click="handleServiceAction(row, 'start')"
              :loading="operatingServiceId === row.service_name"
            >
              启动
            </el-button>
            <el-button
              size="small"
              @click="handleServiceAction(row, 'restart')"
              :loading="operatingServiceId === row.service_name"
            >
              重启
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 服务操作日志 -->
    <el-card class="box-card" style="margin-top: 30px">
      <template #header>
        <div class="card-header">
          <span>服务操作日志</span>
        </div>
      </template>

      <el-table
        v-loading="auditLoading"
        :data="auditLogs"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="service_name" label="服务名称" width="150" />
        <el-table-column prop="action" label="操作" width="100" />
        <el-table-column prop="previous_state" label="之前状态" width="100" />
        <el-table-column prop="new_state" label="新状态" width="100" />
        <el-table-column prop="result" label="结果" width="80">
          <template #default="{ row }">
            <el-tag :type="row.result === 'success' ? 'success' : 'danger'">
              {{ row.result }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="操作时间" width="180" />
      </el-table>

      <el-pagination
        v-model:current-page="auditPage"
        v-model:page-size="auditPageSize"
        :page-sizes="[10, 20, 50]"
        :total="auditTotal"
        layout="total, sizes, prev, pager, next, jumper"
        style="margin-top: 20px; text-align: right"
      />
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Tools } from '@element-plus/icons-vue'
import axios from 'axios'

const loading = ref(false)
const auditLoading = ref(false)
const selectedResourceId = ref(null)
const searchText = ref('')
const serviceList = ref([])
const windowsResources = ref([])
const resourceLoading = ref(false)
const auditLogs = ref([])
const operatingServiceId = ref(null)

const auditPage = ref(1)
const auditPageSize = ref(20)
const auditTotal = ref(0)

const formatResourceLabel = (resource) => {
  const preferredIp = resource.private_ip || resource.public_ip || '-'
  return `${resource.instance_name || resource.instance_id} (${preferredIp})`
}

const loadWindowsResources = async (keyword = '') => {
  resourceLoading.value = true
  try {
    const response = await axios.get('/api/ops/resources', {
      params: {
        page: 1,
        page_size: 50,
        keyword: keyword || undefined,
        os_type: 'windows'
      }
    })
    windowsResources.value = response.data.data.items || []
  } catch (error) {
    ElMessage.error('加载资源失败')
  } finally {
    resourceLoading.value = false
  }
}

const loadServices = async () => {
  if (!selectedResourceId.value) {
    ElMessage.warning('请选择服务器')
    return
  }

  loading.value = true
  try {
    const response = await axios.get('/api/windows/service/list', {
      params: {
        resource_id: selectedResourceId.value,
        filter_name: searchText.value || undefined
      }
    })
    serviceList.value = response.data.data || []
    loadAuditLogs()
  } catch (error) {
    ElMessage.error('加载服务列表失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }
}

const loadAuditLogs = async () => {
  if (!selectedResourceId.value) return

  auditLoading.value = true
  try {
    const response = await axios.get('/api/windows/service/audit', {
      params: {
        resource_id: selectedResourceId.value,
        limit: auditPageSize.value,
        offset: (auditPage.value - 1) * auditPageSize.value
      }
    })
    auditLogs.value = response.data.data || []
    auditTotal.value = response.data.data?.length || 0
  } catch (error) {
    ElMessage.error('加载审计日志失败: ' + (error.response?.data?.message || error.message))
  } finally {
    auditLoading.value = false
  }
}

const handleServiceAction = async (service, action) => {
  const actionName = {
    'start': '启动',
    'stop': '停止',
    'restart': '重启'
  }[action]

  try {
    await ElMessageBox.confirm(
      `确定要${actionName}服务 "${service.display_name || service.service_name}" 吗?`,
      '确认',
      { confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning' }
    )

    operatingServiceId.value = service.service_name

    await axios.post('/api/windows/service/action', {
      service_name: service.service_name,
      action: action
    }, {
      params: {
        resource_id: selectedResourceId.value
      }
    })

    ElMessage.success(`服务${actionName}成功`)
    loadServices()
  } catch (error) {
    if (error.message !== 'cancel') {
      ElMessage.error(`${actionName}失败: ` + (error.response?.data?.message || error.message))
    }
  } finally {
    operatingServiceId.value = null
  }
}

onMounted(() => {
  loadWindowsResources()
})
</script>

<style scoped>
.windows-service-management {
  padding: 20px;
}

.box-card {
  margin-top: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-actions {
  display: flex;
  gap: 10px;
  align-items: center;
}
</style>
