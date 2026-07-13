<template>
  <div class="server-management">
    <el-page-header :icon="Monitor" title="服务器管理" content="运维中心" />

    <el-card class="box-card">
      <template #header>
        <div class="card-header">
          <span>统一服务器管理</span>
          <div class="header-actions">
            <el-input
              v-model="searchText"
              placeholder="搜索主机名/IP"
              style="width: 200px"
              clearable
              @keyup.enter="loadData"
            />
            <el-select v-model="filters.osType" placeholder="操作系统" style="width: 120px" clearable>
              <el-option label="Linux" value="linux" />
              <el-option label="Windows" value="windows" />
            </el-select>
            <el-select v-model="filters.status" placeholder="状态" style="width: 100px" clearable>
              <el-option label="在线" value="running" />
              <el-option label="离线" value="stopped" />
            </el-select>
            <el-button type="primary" @click="loadData">搜索</el-button>
            <el-button @click="loadData">刷新</el-button>
          </div>
        </div>
      </template>

      <!-- 统计卡片 -->
      <el-row :gutter="20" style="margin-bottom: 20px">
        <el-col :xs="12" :sm="6">
          <div class="stat-card">
            <div class="stat-value">{{ statistics.total_servers }}</div>
            <div class="stat-label">服务器总数</div>
          </div>
        </el-col>
        <el-col :xs="12" :sm="6">
          <div class="stat-card">
            <div class="stat-value linux">{{ statistics.linux_servers }}</div>
            <div class="stat-label">Linux 服务器</div>
          </div>
        </el-col>
        <el-col :xs="12" :sm="6">
          <div class="stat-card">
            <div class="stat-value windows">{{ statistics.windows_servers }}</div>
            <div class="stat-label">Windows 服务器</div>
          </div>
        </el-col>
        <el-col :xs="12" :sm="6">
          <div class="stat-card">
            <div class="stat-value">{{ statistics.active_sessions }}</div>
            <div class="stat-label">活跃会话</div>
          </div>
        </el-col>
      </el-row>

      <!-- 服务器表格 -->
      <el-table
        v-loading="loading"
        :data="tableData"
        stripe
        style="width: 100%"
        row-key="id"
      >
        <el-table-column prop="instance_name" label="主机名" min-width="180" />
        <el-table-column prop="private_ip" label="私有IP" width="140" />
        <el-table-column prop="public_ip" label="公有IP" width="140" />
        <el-table-column prop="os_type" label="操作系统" width="110">
          <template #default="{ row }">
            <el-tag :type="row.os_type === 'windows' ? 'warning' : 'info'">
              {{ row.os_type === 'windows' ? 'Windows' : 'Linux' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="cloud_type" label="云厂商" width="110" />
        <el-table-column prop="region" label="地域" width="110" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="isRunning(row.status) ? 'success' : 'info'">
              {{ isRunning(row.status) ? '在线' : '离线' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-model:current-page="currentPage"
        v-model:page-size="pageSize"
        :page-sizes="[10, 20, 50, 100]"
        :total="total"
        layout="total, sizes, prev, pager, next, jumper"
        style="margin-top: 20px; text-align: right"
      />
    </el-card>

    <!-- 凭据管理对话框 -->
    <el-dialog v-model="credentialDialogVisible" title="凭据管理" width="600px">
      <el-table
        v-loading="credentialListLoading"
        :data="credentialList"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="username" label="用户名" width="120" />
        <el-table-column prop="protocol" label="协议" width="110" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'info'">
              {{ row.status === 'active' ? '活跃' : '禁用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="端口" width="100">
          <template #default="{ row }">
            {{ row.protocol === 'ssh' ? (row.ssh_port || 22) : (row.rdp_port || 3389) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="[
              { label: '测试', icon: MagicStick, type: 'primary', pinned: true, onClick: () => testCredential(row) },
              { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => deleteCredential(row) },
            ]" />
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 审计记录对话框 -->
    <el-dialog v-model="auditDialogVisible" title="审计记录" width="700px">
      <el-tabs>
        <el-tab-pane label="会话历史" name="sessions">
          <el-table
            v-loading="auditLoading"
            :data="sessionAuditList"
            stripe
            style="width: 100%; margin-top: 10px"
          >
            <el-table-column prop="session_id" label="会话ID" width="150" show-overflow-tooltip />
            <el-table-column prop="session_type" label="类型" width="110">
              <template #default="{ row }">
                <el-tag>{{ row.session_type.toUpperCase() }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="120" />
            <el-table-column prop="started_at" label="开始时间" width="170" />
            <el-table-column prop="duration_seconds" label="时长(秒)" width="100" />
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="命令审计" name="commands">
          <el-table
            v-loading="auditLoading"
            :data="commandAuditList"
            stripe
            style="width: 100%; margin-top: 10px"
          >
            <el-table-column prop="command" label="命令" min-width="160" show-overflow-tooltip />
            <el-table-column prop="risk_level" label="风险等级" width="110">
              <template #default="{ row }">
                <el-tag :type="row.risk_level === 'critical' ? 'danger' : 'info'">
                  {{ row.risk_level }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="exit_code" label="退出码" width="100" />
            <el-table-column prop="created_at" label="执行时间" width="170" />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Monitor, Connection, Key, Document, MagicStick, Delete } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const router = useRouter()
const loading = ref(false)
const tableData = ref([])
const searchText = ref('')
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)

const isRunning = (status) => String(status || '').toLowerCase() === 'running'

const rowActions = (row) => {
  const isWindows = row.os_type === 'windows'
  return [
    isWindows
      ? { label: '远程桌面', icon: Monitor, type: 'primary', pinned: true, onClick: () => openRDP(row) }
      : { label: '终端连接', icon: Connection, type: 'primary', pinned: true, onClick: () => openTerminal(row) },
    { label: '凭据管理', icon: Key, onClick: () => viewCredentials(row) },
    { label: '审计记录', icon: Document, onClick: () => viewAudit(row) },
  ]
}

const filters = ref({
  osType: null,
  status: null,
})

const statistics = ref({
  total_servers: 0,
  linux_servers: 0,
  windows_servers: 0,
  active_sessions: 0,
  ssh_sessions: 0,
  rdp_sessions: 0,
  critical_commands: 0,
})

// 凭据管理
const credentialDialogVisible = ref(false)
const credentialListLoading = ref(false)
const credentialList = ref([])
const currentResourceId = ref(null)

// 审计记录
const auditDialogVisible = ref(false)
const auditLoading = ref(false)
const sessionAuditList = ref([])
const commandAuditList = ref([])

const loadData = async () => {
  loading.value = true
  try {
    const response = await axios.get('/api/ops/resources', {
      params: {
        page: currentPage.value,
        page_size: pageSize.value,
        keyword: searchText.value || undefined,
        status: filters.value.status || undefined,
      }
    })
    const items = response.data.data.items || []
    tableData.value = filters.value.osType
      ? items.filter(item => (item.os_type || 'linux').toLowerCase() === filters.value.osType)
      : items
    total.value = filters.value.osType ? tableData.value.length : (response.data.data.total || 0)
  } catch (error) {
    ElMessage.error('加载服务器列表失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }

  // 加载统计
  loadStatistics()
}

const loadStatistics = async () => {
  try {
    const response = await axios.get('/api/ops/statistics')
    statistics.value = response.data.data
  } catch (error) {
    try {
      const response = await axios.get('/api/ops/resources', {
        params: { page: 1, page_size: 200 }
      })
      const items = response.data.data.items || []
      const running = items.filter(item => isRunning(item.status)).length
      statistics.value = {
        ...statistics.value,
        total_servers: response.data.data.total || items.length,
        linux_servers: items.filter(item => (item.os_type || 'linux').toLowerCase() !== 'windows').length,
        windows_servers: items.filter(item => (item.os_type || '').toLowerCase() === 'windows').length,
        online_servers: running,
        offline_servers: Math.max((response.data.data.total || items.length) - running, 0),
      }
    } catch {
      ElMessage.error('加载统计信息失败')
    }
  }
}

const openTerminal = (row) => {
  router.push({
    name: 'OpsSshTerminal',
    query: { resource_id: row.id }
  })
}

const openRDP = async (row) => {
  try {
    const response = await axios.get(`/api/windows/rdp/${row.id}/file`, {
      responseType: 'blob'
    })
    const url = window.URL.createObjectURL(new Blob([response.data], { type: 'application/x-rdp' }))
    const link = document.createElement('a')
    link.href = url
    link.download = `${row.instance_name || row.instance_id || 'server'}.rdp`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error('RDP连接文件生成失败: ' + (error.response?.data?.message || error.message))
  }
}

const viewCredentials = async (row) => {
  currentResourceId.value = row.id
  credentialListLoading.value = true
  try {
    const response = await axios.get(`/api/ops/resources/${row.id}/credentials`)
    credentialList.value = response.data.data || []
    credentialDialogVisible.value = true
  } catch (error) {
    ElMessage.error('加载凭据失败: ' + (error.response?.data?.message || error.message))
  } finally {
    credentialListLoading.value = false
  }
}

const testCredential = async (credential) => {
  try {
    const result = await axios.post(`/api/ops/credentials/${credential.id}/test-connection`)
    if (result.data.data.success) {
      ElMessage.success('连接测试成功')
    } else {
      ElMessage.error('连接测试失败: ' + (result.data.data.error || result.data.data.message))
    }
  } catch (error) {
    ElMessage.error('测试失败: ' + (error.response?.data?.message || error.message))
  }
}

const deleteCredential = async (credential) => {
  try {
    await ElMessageBox.confirm(
      `确定删除凭据 ${credential.username} 吗?`,
      '警告',
      { confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning' }
    )
    await axios.delete(`/api/ops/credentials/${credential.id}`)
    ElMessage.success('删除成功')
    await viewCredentials({ id: currentResourceId.value })
  } catch (error) {
    if (error.message !== 'cancel') {
      ElMessage.error('删除失败: ' + (error.response?.data?.message || error.message))
    }
  }
}

const viewAudit = async (row) => {
  auditLoading.value = true
  try {
    // 加载会话审计
    const sessionsResponse = await axios.get('/api/ops/sessions', {
      params: {
        limit: 10,
      }
    })
    sessionAuditList.value = sessionsResponse.data.data.items || []

    // 加载命令审计
    const commandsResponse = await axios.get('/api/ops/commands', {
      params: {
        resource_id: row.id,
        limit: 10,
      }
    })
    commandAuditList.value = commandsResponse.data.data.items || []

    auditDialogVisible.value = true
  } catch (error) {
    ElMessage.error('加载审计记录失败: ' + (error.response?.data?.message || error.message))
  } finally {
    auditLoading.value = false
  }
}

onMounted(() => {
  loadData()
})
</script>

<style scoped>
.server-management {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.header-actions {
  display: flex;
  gap: 10px;
  align-items: center;
}

.stat-card {
  background: var(--surface-muted);
  border-radius: 4px;
  padding: 20px;
  text-align: center;
  border: 1px solid var(--border-color);
  border-left: 4px solid var(--color-primary);
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: var(--text-primary);
}

.stat-value.linux {
  color: #f39c12;
}

.stat-value.windows {
  color: #0078d4;
}

.stat-label {
  font-size: 12px;
  color: #909399;
  margin-top: 8px;
}

.box-card {
  margin-top: 20px;
}
</style>
