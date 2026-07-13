<template>
  <div class="windows-management">
    <el-page-header :icon="Monitor" title="Windows管理" content="运维中心" />

    <el-tabs class="management-tabs">
      <!-- 命令执行标签页 -->
      <el-tab-pane label="PowerShell 命令执行" name="command">
        <el-card class="box-card">
          <template #header>
            <div class="card-header">
              <span>命令执行与审计</span>
            </div>
          </template>

          <el-form :model="commandForm" label-width="100px" style="margin-bottom: 20px">
            <el-form-item label="选择服务器" required>
              <el-select
                v-model="commandForm.resourceId"
                placeholder="选择 Windows 服务器"
                filterable
                remote
                reserve-keyword
                :remote-method="loadWindowsResources"
                :loading="resourcesLoading"
                @visible-change="visible => visible && loadWindowsResources()"
              >
                <el-option
                  v-for="resource in windowsResources"
                  :key="resource.id"
                  :label="formatResourceLabel(resource)"
                  :value="resource.id"
                />
              </el-select>
            </el-form-item>
            <el-form-item label="命令" required>
              <el-input
                v-model="commandForm.command"
                type="textarea"
                rows="4"
                placeholder="输入 PowerShell 或 CMD 命令，例如：Get-Process"
              />
            </el-form-item>
            <el-form-item label="超时(秒)">
              <el-input-number v-model="commandForm.timeout" :min="1" :max="600" :step="1" />
            </el-form-item>
          </el-form>

          <el-button type="primary" @click="executeCommand" :loading="commandExecuting">
            执行命令
          </el-button>
          <el-button @click="loadCommandAudit">
            刷新审计日志
          </el-button>

          <!-- 执行结果 -->
          <el-alert v-if="commandResult" type="success" :closable="false" style="margin-top: 20px">
            <template #title>执行成功</template>
            <pre style="overflow-x: auto; max-height: 300px">{{ commandResult }}</pre>
          </el-alert>

          <!-- 命令审计日志 -->
          <el-divider style="margin-top: 30px" />
          <h3>命令执行历史</h3>
          <el-table
            v-loading="commandAuditLoading"
            :data="commandAuditList"
            stripe
            style="width: 100%; margin-top: 10px"
          >
            <el-table-column prop="command" label="命令" min-width="160" show-overflow-tooltip />
            <el-table-column prop="exit_code" label="退出码" width="100" />
            <el-table-column prop="risk_level" label="风险等级" width="110">
              <template #default="{ row }">
                <el-tag :type="getRiskLevelType(row.risk_level)">
                  {{ row.risk_level }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="execution_time_ms" label="执行时间(ms)" width="100" />
            <el-table-column prop="created_at" label="执行时间" width="170" />
            <el-table-column label="操作" width="120" fixed="right">
              <template #default="{ row }">
                <TableActions :max="1" :actions="commandActions(row)" />
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 服务管理标签页 -->
      <el-tab-pane label="服务管理" name="services">
        <el-card class="box-card">
          <template #header>
            <div class="card-header">
              <span>Windows 服务管理</span>
              <el-select
                v-model="serviceForm.resourceId"
                placeholder="选择服务器"
                style="width: 200px"
                filterable
                remote
                reserve-keyword
                :remote-method="loadWindowsResources"
                :loading="resourcesLoading"
                @visible-change="visible => visible && loadWindowsResources()"
              >
                <el-option
                  v-for="resource in windowsResources"
                  :key="resource.id"
                  :label="formatResourceLabel(resource)"
                  :value="resource.id"
                />
              </el-select>
              <el-button type="primary" @click="loadServiceList" :loading="serviceListLoading">
                刷新列表
              </el-button>
            </div>
          </template>

          <el-table
            v-loading="serviceListLoading"
            :data="serviceList"
            stripe
            style="width: 100%"
          >
            <el-table-column prop="service_name" label="服务名称" min-width="180" />
            <el-table-column prop="display_name" label="显示名称" width="180" show-overflow-tooltip />
            <el-table-column prop="state" label="状态" width="120">
              <template #default="{ row }">
                <el-tag :type="row.state === 'Running' ? 'success' : 'info'">
                  {{ row.state }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="startup_type" label="启动类型" width="110" />
            <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip />
            <el-table-column label="操作" width="120" fixed="right">
              <template #default="{ row }">
                <TableActions :max="1" :actions="serviceActions(row)" />
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 文件管理标签页 -->
      <el-tab-pane label="文件操作" name="files">
        <el-card class="box-card">
          <template #header>
            <div class="card-header">
              <span>Windows 文件操作</span>
            </div>
          </template>

          <el-form :model="fileForm" label-width="100px" style="margin-bottom: 20px">
            <el-form-item label="选择服务器" required>
              <el-select
                v-model="fileForm.resourceId"
                placeholder="选择 Windows 服务器"
                filterable
                remote
                reserve-keyword
                :remote-method="loadWindowsResources"
                :loading="resourcesLoading"
                @visible-change="visible => visible && loadWindowsResources()"
              >
                <el-option
                  v-for="resource in windowsResources"
                  :key="resource.id"
                  :label="formatResourceLabel(resource)"
                  :value="resource.id"
                />
              </el-select>
            </el-form-item>
            <el-form-item label="操作类型" required>
              <el-select v-model="fileForm.operation" placeholder="选择操作">
                <el-option label="列出文件夹" value="list" />
                <el-option label="读取文件" value="read" />
                <el-option label="上传文件" value="upload" />
                <el-option label="下载文件" value="download" />
                <el-option label="删除文件" value="delete" />
              </el-select>
            </el-form-item>
            <el-form-item label="文件路径" required>
              <el-input
                v-model="fileForm.filePath"
                placeholder="如: C:\\Windows\\System32 或 D:\\data\\file.txt"
              />
            </el-form-item>
          </el-form>

          <el-button type="primary" @click="executeFileOperation" :loading="fileOperating">
            执行操作
          </el-button>
          <el-button @click="loadFileAudit">
            刷新审计日志
          </el-button>

          <!-- 操作结果 -->
          <el-alert v-if="fileResult" type="success" :closable="false" style="margin-top: 20px">
            <template #title>操作成功</template>
            {{ fileResult }}
          </el-alert>

          <!-- 文件操作审计 -->
          <el-divider style="margin-top: 30px" />
          <h3>文件操作历史</h3>
          <el-table
            v-loading="fileAuditLoading"
            :data="fileAuditList"
            stripe
            style="width: 100%; margin-top: 10px"
          >
            <el-table-column prop="operation" label="操作" width="120" />
            <el-table-column prop="file_path" label="文件路径" min-width="160" show-overflow-tooltip />
            <el-table-column prop="result" label="结果" width="80">
              <template #default="{ row }">
                <el-tag :type="row.result === 'success' ? 'success' : 'danger'">
                  {{ row.result }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="created_at" label="操作时间" width="170" />
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 审计统计标签页 -->
      <el-tab-pane label="审计统计" name="stats">
        <el-card class="box-card">
          <el-row :gutter="20">
            <el-col :xs="24" :sm="12" :md="6">
              <el-statistic title="总命令执行数" :value="totalCommands" />
            </el-col>
            <el-col :xs="24" :sm="12" :md="6">
              <el-statistic title="高风险命令" :value="criticalCommands" style="color: #f56c6c" />
            </el-col>
            <el-col :xs="24" :sm="12" :md="6">
              <el-statistic title="文件操作数" :value="totalFileOps" />
            </el-col>
            <el-col :xs="24" :sm="12" :md="6">
              <el-statistic title="失败操作" :value="failedOps" style="color: #f56c6c" />
            </el-col>
          </el-row>
        </el-card>
      </el-tab-pane>
    </el-tabs>

    <!-- 命令结果详情对话框 -->
    <el-dialog v-model="commandDetailVisible" title="命令执行结果" width="600px">
      <pre style="overflow-x: auto; max-height: 400px">{{ selectedCommandResult }}</pre>
      <template #footer>
        <el-button @click="commandDetailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Monitor, View, VideoPause, VideoPlay, RefreshRight } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

// 状态
const windowsResources = ref([])
const resourcesLoading = ref(false)

const formatResourceLabel = (resource) => {
  const preferredIp = resource.private_ip || resource.public_ip || '-'
  return `${resource.instance_name || resource.instance_id} (${preferredIp})`
}

// 命令执行
const commandForm = ref({
  resourceId: null,
  command: '',
  timeout: 30
})
const commandExecuting = ref(false)
const commandResult = ref('')
const commandDetailVisible = ref(false)
const selectedCommandResult = ref('')

// 命令审计
const commandAuditList = ref([])
const commandAuditLoading = ref(false)

// 服务管理
const serviceForm = ref({
  resourceId: null
})
const serviceList = ref([])
const serviceListLoading = ref(false)
const controllingServiceId = ref(null)

// 文件管理
const fileForm = ref({
  resourceId: null,
  operation: 'list',
  filePath: 'C:\\Windows'
})
const fileOperating = ref(false)
const fileResult = ref('')

// 文件审计
const fileAuditList = ref([])
const fileAuditLoading = ref(false)

// 统计数据
const totalCommands = ref(0)
const criticalCommands = ref(0)
const totalFileOps = ref(0)
const failedOps = ref(0)

// 加载Windows资源列表
const loadWindowsResources = async (keyword = '') => {
  resourcesLoading.value = true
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
    ElMessage.error('加载Windows资源失败: ' + (error.response?.data?.message || error.message))
  } finally {
    resourcesLoading.value = false
  }
}

// 执行命令
const executeCommand = async () => {
  if (!commandForm.value.resourceId) {
    ElMessage.warning('请选择服务器')
    return
  }
  if (!commandForm.value.command) {
    ElMessage.warning('请输入命令')
    return
  }

  commandExecuting.value = true
  commandResult.value = ''
  try {
    const response = await axios.post('/api/windows/command/execute', {
      resource_id: commandForm.value.resourceId,
      command: commandForm.value.command,
      timeout_seconds: commandForm.value.timeout
    })
    commandResult.value = response.data.data.result || '命令执行成功'
    ElMessage.success('命令执行成功')
    loadCommandAudit()
  } catch (error) {
    commandResult.value = `执行失败: ${error.response?.data?.message || error.message}`
    ElMessage.error('执行失败: ' + (error.response?.data?.message || error.message))
  } finally {
    commandExecuting.value = false
  }
}

// 加载命令审计
const loadCommandAudit = async () => {
  if (!commandForm.value.resourceId) return

  commandAuditLoading.value = true
  try {
    const response = await axios.get('/api/windows/command/audit', {
      params: {
        resource_id: commandForm.value.resourceId,
        limit: 20
      }
    })
    commandAuditList.value = response.data.data || []
  } catch (error) {
    ElMessage.error('加载审计日志失败: ' + (error.response?.data?.message || error.message))
  } finally {
    commandAuditLoading.value = false
  }
}

// 查看命令结果
const viewCommandResult = (row) => {
  selectedCommandResult.value = row.result || '无结果'
  commandDetailVisible.value = true
}

// 命令审计行操作
const commandActions = (row) => [
  {
    label: '查看',
    icon: View,
    type: 'info',
    pinned: true,
    onClick: () => viewCommandResult(row),
  },
]

// 服务行操作
const serviceActions = (row) => [
  {
    label: '停止',
    icon: VideoPause,
    type: 'danger',
    pinned: true,
    show: row.state === 'Running',
    loading: row.id === controllingServiceId.value,
    onClick: () => controlService(row, 'stop'),
  },
  {
    label: '启动',
    icon: VideoPlay,
    type: 'success',
    pinned: true,
    show: row.state !== 'Running',
    loading: row.id === controllingServiceId.value,
    onClick: () => controlService(row, 'start'),
  },
  {
    label: '重启',
    icon: RefreshRight,
    loading: row.id === controllingServiceId.value,
    onClick: () => controlService(row, 'restart'),
  },
]

// 获取风险等级颜色
const getRiskLevelType = (level) => {
  const map = {
    'normal': 'info',
    'high': 'warning',
    'critical': 'danger'
  }
  return map[level] || 'info'
}

// 加载服务列表
const loadServiceList = async () => {
  if (!serviceForm.value.resourceId) {
    ElMessage.warning('请选择服务器')
    return
  }

  serviceListLoading.value = true
  try {
    const response = await axios.get('/api/windows/service/list', {
      params: {
        resource_id: serviceForm.value.resourceId
      }
    })
    serviceList.value = response.data.data || []
  } catch (error) {
    ElMessage.error('加载服务列表失败: ' + (error.response?.data?.message || error.message))
  } finally {
    serviceListLoading.value = false
  }
}

// 控制服务
const controlService = async (service, action) => {
  controllingServiceId.value = service.id
  try {
    await axios.post('/api/windows/service/action', {
      service_name: service.service_name,
      action: action
    }, {
      params: {
        resource_id: serviceForm.value.resourceId
      }
    })
    ElMessage.success(`服务${action}成功`)
    loadServiceList()
  } catch (error) {
    ElMessage.error('操作失败: ' + (error.response?.data?.message || error.message))
  } finally {
    controllingServiceId.value = null
  }
}

// 执行文件操作
const executeFileOperation = async () => {
  if (!fileForm.value.resourceId) {
    ElMessage.warning('请选择服务器')
    return
  }
  if (!fileForm.value.filePath) {
    ElMessage.warning('请输入文件路径')
    return
  }

  fileOperating.value = true
  fileResult.value = ''
  try {
    const response = await axios.post('/api/windows/file/operation', {
      operation: fileForm.value.operation,
      file_path: fileForm.value.filePath
    }, {
      params: {
        resource_id: fileForm.value.resourceId
      }
    })
    fileResult.value = response.data.data.message || '文件操作成功'
    ElMessage.success('文件操作成功')
    loadFileAudit()
  } catch (error) {
    fileResult.value = `操作失败: ${error.response?.data?.message || error.message}`
    ElMessage.error('操作失败: ' + (error.response?.data?.message || error.message))
  } finally {
    fileOperating.value = false
  }
}

// 加载文件审计
const loadFileAudit = async () => {
  if (!fileForm.value.resourceId) return

  fileAuditLoading.value = true
  try {
    const response = await axios.get('/api/windows/file/audit', {
      params: {
        resource_id: fileForm.value.resourceId,
        limit: 20
      }
    })
    fileAuditList.value = response.data.data || []
  } catch (error) {
    ElMessage.error('加载审计日志失败: ' + (error.response?.data?.message || error.message))
  } finally {
    fileAuditLoading.value = false
  }
}

onMounted(() => {
  loadWindowsResources()
})
</script>

<style scoped>
.windows-management {
  padding: 20px;
}

.management-tabs {
  margin-top: 20px;
}

.box-card {
  margin-top: 10px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

pre {
  background-color: var(--bg-input);
  padding: 12px;
  border-radius: 4px;
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
}

h3 {
  margin: 20px 0 10px 0;
  font-size: 16px;
  font-weight: 600;
}
</style>
