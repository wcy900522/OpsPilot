<template>
  <div class="server-resources">
    <el-page-header :icon="DataAnalysis" title="服务器资源" content="运维中心" />

    <el-card class="box-card">
      <template #header>
        <div class="card-header">
          <span>服务器列表</span>
          <div class="header-actions">
            <el-input
              v-model="searchText"
              placeholder="搜索主机名/IP"
              style="width: 200px"
              clearable
              @keyup.enter="loadData"
            />
            <el-button type="primary" @click="loadData">搜索</el-button>
            <el-button type="default" @click="refreshData">刷新</el-button>
            <el-button type="primary" @click="showCredentialDialog">添加凭据</el-button>
          </div>
        </div>
      </template>

      <el-table
        v-loading="loading"
        :data="tableData"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="instance_name" label="主机名" min-width="180" />
        <el-table-column prop="private_ip" label="私有IP" width="140" />
        <el-table-column prop="public_ip" label="公有IP" width="140" />
        <el-table-column prop="cloud_type" label="云厂商" width="110" />
        <el-table-column prop="os_type" label="操作系统" width="110">
          <template #default="{ row }">
            <el-tag :type="row.os_type === 'windows' ? 'warning' : 'info'">
              {{ row.os_type === 'windows' ? 'Windows' : 'Linux' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="region" label="地域" width="110" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="isRunning(row.status) ? 'success' : 'info'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="[
              { label: 'RDP登录', icon: Monitor, type: 'primary', pinned: true, show: row.os_type === 'windows', onClick: () => openRDP(row) },
              { label: 'PowerShell', icon: Connection, show: row.os_type === 'windows', onClick: () => openWindowsTerminal(row) },
              { label: 'SSH登录', icon: Connection, type: 'primary', pinned: true, show: row.os_type !== 'windows', onClick: () => openTerminal(row) },
              { label: '文件管理', icon: FolderOpened, show: row.os_type !== 'windows', onClick: () => openFileManager(row) },
              { label: '凭据管理', icon: Key, divided: true, onClick: () => viewCredentials(row) },
            ]" />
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
    <el-dialog v-model="credentialDialogVisible" :title="`添加${credentialForm.osType === 'windows' ? 'Windows' : 'SSH'}凭据`" width="500px">
      <el-form ref="credentialFormRef" :model="credentialForm" label-width="100px">
        <el-form-item label="服务器" required>
          <el-select v-model="credentialForm.resourceId" placeholder="选择服务器" @change="onResourceChange">
            <el-option
              v-for="resource in tableData"
              :key="resource.id"
              :label="resource.instance_name"
              :value="resource.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="协议" required>
          <el-radio-group v-model="credentialForm.protocol" @change="onProtocolChange">
            <el-radio label="ssh">SSH</el-radio>
            <el-radio label="winrm">WinRM</el-radio>
            <el-radio label="rdp">RDP</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="用户名" required>
          <el-input v-model="credentialForm.username" :placeholder="credentialForm.protocol === 'ssh' ? '如: root' : '如: Administrator'" />
        </el-form-item>
        <el-form-item v-if="credentialForm.protocol === 'winrm'" label="域" required>
          <el-input v-model="credentialForm.domain" placeholder="如: DOMAIN 或 localhost" />
        </el-form-item>
        <el-form-item label="认证方式" required>
          <el-radio-group v-model="credentialForm.authType">
            <el-radio label="password">密码</el-radio>
            <el-radio v-if="credentialForm.protocol === 'ssh'" label="private_key">私钥</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="credentialForm.authType === 'password'" label="密码" required>
          <el-input
            v-model="credentialForm.password"
            type="password"
            show-password
            :placeholder="credentialForm.protocol === 'ssh' ? 'SSH密码' : 'Windows密码'"
          />
        </el-form-item>
        <el-form-item v-if="credentialForm.authType === 'private_key'" label="私钥" required>
          <el-input
            v-model="credentialForm.privateKey"
            type="textarea"
            rows="4"
            placeholder="粘贴SSH私钥内容"
          />
        </el-form-item>
        <el-form-item label="端口" required>
          <el-input-number v-model="credentialForm.port" :min="1" :max="65535" :step="1" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input
            v-model="credentialForm.remark"
            placeholder="可选的备注信息"
            maxlength="512"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="credentialDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="saveCredential" :loading="credentialSaving">
          保存
        </el-button>
        <el-button @click="testCredential" :loading="credentialTesting">
          测试连接
        </el-button>
      </template>
    </el-dialog>

    <!-- 凭据列表对话框 -->
    <el-dialog v-model="credentialListVisible" title="管理凭据" width="600px">
      <el-table
        v-loading="credentialListLoading"
        :data="credentialList"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="username" label="用户名" width="120" />
        <el-table-column prop="auth_type" label="认证方式" width="110">
          <template #default="{ row }">
            {{ row.auth_type === 'password' ? '密码' : '私钥' }}
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'info'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="last_used_at" label="最后使用" width="170" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="[
              { label: '测试', icon: MagicStick, type: 'primary', pinned: true, onClick: () => testCredentialConnection(row) },
              { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => deleteCredential(row) },
            ]" />
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- Windows管理对话框 -->
    <el-dialog v-model="windowsManagementVisible" title="Windows系统管理" width="700px">
      <el-tabs v-model="activeTab">
        <!-- PowerShell命令执行 -->
        <el-tab-pane label="PowerShell" name="powershell">
          <el-form :model="windowsCommandForm" label-width="100px">
            <el-form-item label="命令" required>
              <el-input
                v-model="windowsCommandForm.command"
                type="textarea"
                rows="4"
                placeholder="输入PowerShell命令，如: Get-Process"
              />
            </el-form-item>
            <el-form-item label="超时时间(秒)">
              <el-input-number v-model="windowsCommandForm.timeout" :min="1" :max="600" :step="1" />
            </el-form-item>
          </el-form>
          <el-button type="primary" @click="executeWindowsCommand" :loading="windowsCommandExecuting">
            执行命令
          </el-button>
          <el-alert v-if="windowsCommandResult" type="info" :closable="false" style="margin-top: 10px">
            <pre style="overflow-x: auto">{{ windowsCommandResult }}</pre>
          </el-alert>
        </el-tab-pane>

        <!-- Windows服务管理 -->
        <el-tab-pane label="服务管理" name="services">
          <el-button type="primary" @click="loadWindowsServices" :loading="windowsServicesLoading">
            刷新服务列表
          </el-button>
          <el-table
            v-loading="windowsServicesLoading"
            :data="windowsServiceList"
            stripe
            style="width: 100%; margin-top: 10px"
          >
            <el-table-column prop="service_name" label="服务名称" min-width="180" />
            <el-table-column prop="display_name" label="显示名称" min-width="160" show-overflow-tooltip />
            <el-table-column prop="state" label="状态" width="120">
              <template #default="{ row }">
                <el-tag :type="row.state === 'Running' ? 'success' : 'info'">
                  {{ row.state }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="startup_type" label="启动类型" width="110" />
            <el-table-column label="操作" width="120" fixed="right">
              <template #default="{ row }">
                <TableActions :max="1" :actions="[
                  { label: '停止', icon: VideoPause, type: 'warning', pinned: true, show: row.state === 'Running', onClick: () => controlService(row, 'stop') },
                  { label: '启动', icon: VideoPlay, type: 'success', pinned: true, show: row.state !== 'Running', onClick: () => controlService(row, 'start') },
                  { label: '重启', icon: RefreshRight, onClick: () => controlService(row, 'restart') },
                ]" />
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 文件管理 -->
        <el-tab-pane label="文件管理" name="files">
          <el-form :model="windowsFileForm" label-width="100px">
            <el-form-item label="操作" required>
              <el-select v-model="windowsFileForm.operation" placeholder="选择操作">
                <el-option label="列出文件夹" value="list" />
                <el-option label="读取文件" value="read" />
                <el-option label="上传文件" value="upload" />
                <el-option label="下载文件" value="download" />
                <el-option label="删除文件" value="delete" />
              </el-select>
            </el-form-item>
            <el-form-item label="文件路径" required>
              <el-input
                v-model="windowsFileForm.filePath"
                placeholder="如: C:\\Windows\Temp"
              />
            </el-form-item>
          </el-form>
          <el-button type="primary" @click="executeWindowsFileOperation" :loading="windowsFileOperating">
            执行操作
          </el-button>
          <el-alert v-if="windowsFileResult" type="info" :closable="false" style="margin-top: 10px">
            {{ windowsFileResult }}
          </el-alert>
        </el-tab-pane>
      </el-tabs>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataAnalysis, Monitor, Connection, FolderOpened, Key, MagicStick, Delete, VideoPause, VideoPlay, RefreshRight } from '@element-plus/icons-vue'
import TableActions from '@/components/common/TableActions.vue'
import axios from 'axios'

const router = useRouter()
const loading = ref(false)
const tableData = ref([])
const searchText = ref('')
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)

const isRunning = (status) => String(status || '').toLowerCase() === 'running'

const credentialDialogVisible = ref(false)
const credentialSaving = ref(false)
const credentialTesting = ref(false)
const credentialForm = ref({
  resourceId: null,
  osType: 'linux',
  protocol: 'ssh',
  username: '',
  domain: '',
  authType: 'password',
  password: '',
  privateKey: '',
  port: null,
  remark: ''
})

const credentialListVisible = ref(false)
const credentialListLoading = ref(false)
const credentialList = ref([])
const currentResourceId = ref(null)

// Windows管理相关
const windowsManagementVisible = ref(false)
const activeTab = ref('powershell')
const currentSelectedResource = ref(null)

// PowerShell命令执行
const windowsCommandForm = ref({
  command: '',
  timeout: 30
})
const windowsCommandExecuting = ref(false)
const windowsCommandResult = ref('')

// Windows服务管理
const windowsServiceList = ref([])
const windowsServicesLoading = ref(false)

// Windows文件管理
const windowsFileForm = ref({
  operation: 'list',
  filePath: 'C:\\Windows'
})
const windowsFileOperating = ref(false)
const windowsFileResult = ref('')

const loadData = async () => {
  loading.value = true
  try {
    const response = await axios.get('/api/ops/resources', {
      params: {
        page: currentPage.value,
        page_size: pageSize.value,
        keyword: searchText.value || undefined
      }
    })
    tableData.value = response.data.data.items
    total.value = response.data.data.total
  } catch (error) {
    ElMessage.error('加载数据失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }
}

const refreshData = () => {
  currentPage.value = 1
  loadData()
}

const showCredentialDialog = () => {
  credentialForm.value = {
    resourceId: null,
    osType: 'linux',
    protocol: 'ssh',
    username: '',
    domain: '',
    authType: 'password',
    password: '',
    privateKey: '',
    port: 22,
    remark: ''
  }
  credentialDialogVisible.value = true
}

const onResourceChange = () => {
  if (credentialForm.value.resourceId) {
    const resource = tableData.value.find(r => r.id === credentialForm.value.resourceId)
    if (resource) {
      credentialForm.value.osType = resource.os_type || 'linux'
      credentialForm.value.protocol = resource.os_type === 'windows' ? 'winrm' : 'ssh'
      credentialForm.value.port = credentialForm.value.protocol === 'ssh' ? 22 : 5986
    }
  }
}

const onProtocolChange = (protocol) => {
  if (protocol === 'ssh') {
    credentialForm.value.port = 22
    return
  }
  if (protocol === 'rdp') {
    credentialForm.value.port = 3389
    credentialForm.value.authType = 'password'
    return
  }
  credentialForm.value.port = 5986
  credentialForm.value.authType = 'password'
}

const saveCredential = async () => {
  if (!credentialForm.value.resourceId) {
    ElMessage.warning('请选择服务器')
    return
  }
  if (!credentialForm.value.username) {
    ElMessage.warning('请输入用户名')
    return
  }

  credentialSaving.value = true
  try {
    const payload = {
      resource_id: credentialForm.value.resourceId,
      username: credentialForm.value.username,
      auth_type: credentialForm.value.authType,
      protocol: credentialForm.value.protocol,
      domain: credentialForm.value.domain || undefined,
      port: credentialForm.value.port,
      remark: credentialForm.value.remark
    }

    if (credentialForm.value.authType === 'password') {
      payload.password = credentialForm.value.password
    } else {
      payload.private_key = credentialForm.value.privateKey
    }

    await axios.post('/api/ops/credentials', payload, {
      params: { resource_id: credentialForm.value.resourceId }
    })
    ElMessage.success('凭据保存成功')
    credentialDialogVisible.value = false
    loadData()
  } catch (error) {
    ElMessage.error('保存失败: ' + (error.response?.data?.message || error.message))
  } finally {
    credentialSaving.value = false
  }
}

const testCredential = async () => {
  if (!credentialForm.value.resourceId) {
    ElMessage.warning('请先选择服务器')
    return
  }
  if (!credentialForm.value.username) {
    ElMessage.warning('请输入用户名')
    return
  }

  credentialTesting.value = true
  try {
    const payload = {
      resource_id: credentialForm.value.resourceId,
      username: credentialForm.value.username,
      auth_type: credentialForm.value.authType,
      protocol: credentialForm.value.protocol,
      domain: credentialForm.value.domain || undefined,
      port: credentialForm.value.port,
      remark: credentialForm.value.remark
    }

    if (credentialForm.value.authType === 'password') {
      payload.password = credentialForm.value.password
    } else {
      payload.private_key = credentialForm.value.privateKey
    }

    const response = await axios.post('/api/ops/credentials', payload, {
      params: { resource_id: credentialForm.value.resourceId }
    })

    const credentialId = response.data.data.id
    const testResult = await axios.post(`/api/ops/credentials/${credentialId}/test-connection`)

    if (testResult.data.data.success) {
      ElMessage.success('连接成功!')
    } else {
      ElMessage.error('连接失败: ' + (testResult.data.data.error || testResult.data.data.message))
    }
  } catch (error) {
    ElMessage.error('测试失败: ' + (error.response?.data?.message || error.message))
  } finally {
    credentialTesting.value = false
  }
}

const viewCredentials = async (row) => {
  currentResourceId.value = row.id
  credentialListLoading.value = true
  try {
    const response = await axios.get(`/api/ops/resources/${row.id}/credentials`)
    credentialList.value = response.data.data
    credentialListVisible.value = true
  } catch (error) {
    ElMessage.error('加载凭据失败: ' + (error.response?.data?.message || error.message))
  } finally {
    credentialListLoading.value = false
  }
}

const testCredentialConnection = async (credential) => {
  try {
    const result = await axios.post(`/api/ops/credentials/${credential.id}/test-connection`)
    if (result.data.data.success) {
      ElMessage.success('连接成功!')
    } else {
      ElMessage.error('连接失败: ' + (result.data.data.error || result.data.data.message))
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
    viewCredentials({ id: currentResourceId.value })
  } catch (error) {
    if (error.message !== 'cancel') {
      ElMessage.error('删除失败: ' + (error.response?.data?.message || error.message))
    }
  }
}

const openTerminal = (row) => {
  router.push({
    name: 'OpsSshTerminal',
    query: { resource_id: row.id }
  })
}

const openFileManager = (row) => {
  router.push({
    name: 'OpsFiles',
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

const showWindowsManagement = (row) => {
  currentSelectedResource.value = row
  windowsManagementVisible.value = true
  activeTab.value = 'powershell'
}

const openWindowsTerminal = (row) => {
  currentSelectedResource.value = row
  windowsManagementVisible.value = true
  activeTab.value = 'powershell'
}

const executeWindowsCommand = async () => {
  if (!windowsCommandForm.value.command) {
    ElMessage.warning('请输入命令')
    return
  }

  windowsCommandExecuting.value = true
  windowsCommandResult.value = ''
  try {
    const response = await axios.post('/api/windows/command/execute', {
      resource_id: currentSelectedResource.value.id,
      command: windowsCommandForm.value.command,
      timeout_seconds: windowsCommandForm.value.timeout
    })
    windowsCommandResult.value = response.data.data.result || '命令执行成功'
    ElMessage.success('命令执行成功')
  } catch (error) {
    windowsCommandResult.value = `执行失败: ${error.response?.data?.message || error.message}`
    ElMessage.error('执行失败: ' + (error.response?.data?.message || error.message))
  } finally {
    windowsCommandExecuting.value = false
  }
}

const loadWindowsServices = async () => {
  windowsServicesLoading.value = true
  try {
    const response = await axios.get('/api/windows/service/list', {
      params: {
        resource_id: currentSelectedResource.value.id
      }
    })
    windowsServiceList.value = response.data.data
  } catch (error) {
    ElMessage.error('加载服务列表失败: ' + (error.response?.data?.message || error.message))
  } finally {
    windowsServicesLoading.value = false
  }
}

const controlService = async (service, action) => {
  try {
    const response = await axios.post('/api/windows/service/action', {
      service_name: service.service_name,
      action: action
    }, {
      params: {
        resource_id: currentSelectedResource.value.id
      }
    })
    ElMessage.success(`服务${action}成功`)
    await loadWindowsServices()
  } catch (error) {
    ElMessage.error('操作失败: ' + (error.response?.data?.message || error.message))
  }
}

const executeWindowsFileOperation = async () => {
  if (!windowsFileForm.value.filePath) {
    ElMessage.warning('请输入文件路径')
    return
  }

  windowsFileOperating.value = true
  windowsFileResult.value = ''
  try {
    const response = await axios.post('/api/windows/file/operation', {
      operation: windowsFileForm.value.operation,
      file_path: windowsFileForm.value.filePath
    }, {
      params: {
        resource_id: currentSelectedResource.value.id
      }
    })
    windowsFileResult.value = response.data.data.message || '文件操作成功'
    ElMessage.success('文件操作成功')
  } catch (error) {
    windowsFileResult.value = `操作失败: ${error.response?.data?.message || error.message}`
    ElMessage.error('操作失败: ' + (error.response?.data?.message || error.message))
  } finally {
    windowsFileOperating.value = false
  }
}

onMounted(() => {
  loadData()
})
</script>

<style scoped>
.server-resources {
  padding: 20px;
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
