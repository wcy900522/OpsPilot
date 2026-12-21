<template>
  <div class="ssh-terminal">
    <el-page-header :icon="DataAnalysis" title="SSH终端" content="运维中心" />

    <el-card class="box-card">
      <template #header>
        <div class="card-header">
          <span>在线会话 ({{ activeSessions }})</span>
          <div class="header-actions">
            <el-button type="primary" @click="showNewSessionDialog">新建连接</el-button>
            <el-button @click="refreshSessions">刷新会话</el-button>
          </div>
        </div>
      </template>

      <el-tabs v-model="activeTab" type="card" closable @tab-remove="removeTab">
        <el-tab-pane
          v-for="tab in openTabs"
          :key="tab.id"
          :label="tab.name"
          :name="tab.id"
        >
          <div class="terminal-wrapper">
            <div :id="`terminal-${tab.id}`" class="terminal-container" />
          </div>
        </el-tab-pane>
        <template v-if="openTabs.length === 0">
          <div class="empty-state">
            <el-empty description="暂无连接，点击新建连接开始" />
          </div>
        </template>
      </el-tabs>
    </el-card>

    <!-- 新建连接对话框 -->
    <el-dialog v-model="dialogVisible" title="新建SSH连接" width="500px">
      <el-form :model="connectionForm" label-width="100px">
        <el-form-item label="服务器" required>
          <el-select
            v-model="connectionForm.resourceId"
            placeholder="选择服务器"
            filterable
            remote
            reserve-keyword
            :remote-method="loadResourceOptions"
            :loading="resourceLoading"
            @change="updateCredentials"
            @visible-change="visible => visible && loadResourceOptions()"
          >
            <el-option
              v-for="resource in availableResources"
              :key="resource.id"
              :label="formatResourceLabel(resource)"
              :value="resource.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="凭据" required>
          <el-select v-model="connectionForm.credentialId" placeholder="选择凭据">
            <el-option
              v-for="credential in availableCredentials"
              :key="credential.id"
              :label="`${credential.username} (${credential.auth_type})`"
              :value="credential.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="终端大小">
          <el-input-number
            v-model="connectionForm.cols"
            :min="80"
            :max="200"
            label="列数"
            style="width: 48%; margin-right: 2%"
          />
          <el-input-number
            v-model="connectionForm.rows"
            :min="24"
            :max="50"
            label="行数"
            style="width: 50%"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="createConnection" :loading="connectionLoading">
          连接
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataAnalysis } from '@element-plus/icons-vue'
import axios from 'axios'
import { Terminal } from 'xterm'
import { FitAddon } from 'xterm-addon-fit'
import 'xterm/css/xterm.css'

const route = useRoute()
const activeTab = ref('')
const openTabs = ref([])
const dialogVisible = ref(false)
const connectionLoading = ref(false)
const resourceLoading = ref(false)
const activeSessions = ref(0)

const connectionForm = ref({
  resourceId: null,
  credentialId: null,
  cols: 120,
  rows: 40
})

const availableResources = ref([])
const availableCredentials = ref([])

// WebSocket和xterm连接管理
const wsConnections = new Map()
const terminals = new Map()
const heartbeats = new Map()
const resizeObservers = new Map()
const userClosedSessions = new Set()
let refreshTimer = null

const getQueryResourceId = () => {
  const value = Number(route.query.resource_id)
  return Number.isInteger(value) && value > 0 ? value : null
}

const formatResourceLabel = (resource) => {
  const preferredIp = resource.private_ip || resource.public_ip || '-'
  return `${resource.instance_name} (${preferredIp})`
}

const loadResourceOptions = async (keyword = '') => {
  resourceLoading.value = true
  try {
    const response = await axios.get('/api/ops/resources', {
      params: {
        page: 1,
        page_size: 50,
        keyword: keyword || undefined
      }
    })
    availableResources.value = response.data.data.items || []
  } catch (error) {
    ElMessage.error('加载资源失败')
  } finally {
    resourceLoading.value = false
  }
}

const showNewSessionDialog = async (preselectResourceId = null) => {
  await loadResourceOptions()

  connectionForm.value = {
    resourceId: null,
    credentialId: null,
    cols: 120,
    rows: 40
  }

  if (preselectResourceId && !availableResources.value.some(resource => resource.id === preselectResourceId)) {
    try {
      const response = await axios.get(`/api/ops/resources/${preselectResourceId}`)
      const resource = response.data.data
      if (resource?.id) {
        availableResources.value = [resource, ...availableResources.value]
      }
    } catch {
      // Keep the dialog usable even if the preselected resource no longer exists.
    }
  }

  if (preselectResourceId && availableResources.value.some(resource => resource.id === preselectResourceId)) {
    connectionForm.value.resourceId = preselectResourceId
    await updateCredentials(preselectResourceId)
    if (availableCredentials.value.length === 1) {
      connectionForm.value.credentialId = availableCredentials.value[0].id
    }
  }

  dialogVisible.value = true
}

const updateCredentials = async (resourceId) => {
  if (!resourceId) {
    availableCredentials.value = []
    return
  }

  try {
    const response = await axios.get(`/api/ops/resources/${resourceId}/credentials`)
    availableCredentials.value = response.data.data
  } catch (error) {
    ElMessage.error('加载凭据失败')
  }
}

const createConnection = async () => {
  if (!connectionForm.value.resourceId) {
    ElMessage.warning('请选择服务器')
    return
  }
  if (!connectionForm.value.credentialId) {
    ElMessage.warning('请选择凭据')
    return
  }

  connectionLoading.value = true
  try {
    const response = await axios.post('/api/ops/terminal/connect', null, {
      params: {
        resource_id: connectionForm.value.resourceId,
        credential_id: connectionForm.value.credentialId,
        cols: connectionForm.value.cols,
        rows: connectionForm.value.rows
      }
    })

    const sessionId = response.data.data.session_id
    const resource = availableResources.value.find(r => r.id === connectionForm.value.resourceId)
    const tabName = `${resource.instance_name} (${sessionId.substring(0, 8)})`

    openTabs.value.push({
      id: sessionId,
      name: tabName,
      sessionId: sessionId,
      resourceId: connectionForm.value.resourceId,
      resourceName: resource.instance_name
    })

    activeTab.value = sessionId
    dialogVisible.value = false

    await nextTick()
    connectWebSocket(sessionId, connectionForm.value.cols, connectionForm.value.rows)

    ElMessage.success('连接成功')
  } catch (error) {
    ElMessage.error('连接失败: ' + (error.response?.data?.message || error.message))
  } finally {
    connectionLoading.value = false
  }
}

const connectWebSocket = (sessionId, cols, rows) => {
  try {
    const terminalElement = document.getElementById(`terminal-${sessionId}`)
    if (!terminalElement) {
      ElMessage.error('终端容器未找到')
      return
    }

    const terminal = new Terminal({
      cols: cols,
      rows: rows,
      cursorBlink: true,
      cursorStyle: 'block',
      scrollback: 1000,
      theme: {
        background: '#000000',
        foreground: '#00ff00',
        cursor: '#00ff00',
        selection: '#4a4a4a'
      }
    })

    const fitAddon = new FitAddon()
    terminal.loadAddon(fitAddon)
    terminal.open(terminalElement)
    fitAddon.fit()

    terminals.set(sessionId, { terminal, fitAddon })

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const token = sessionStorage.getItem('opspilot_token') || localStorage.getItem('opspilot_token') || localStorage.getItem('token') || ''
    if (token) {
      sessionStorage.setItem('opspilot_token', token)
      localStorage.removeItem('opspilot_token')
      localStorage.removeItem('token')
    }
    const wsUrl = `${protocol}//${window.location.host}/api/ops/terminal/ws/${sessionId}`

    let reconnectAttempts = 0
    const maxReconnectAttempts = 5

    const setupWebSocket = () => {
      const ws = new WebSocket(wsUrl)

      ws.onopen = () => {
        reconnectAttempts = 0
        ws.send(JSON.stringify({ type: 'auth', token }))
        terminal.writeln('✓ 终端通道已建立，正在连接服务器...')

        terminal.onData((data) => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'input', data: data }))
          }
        })

        const heartbeat = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'heartbeat' }))
          } else {
            clearInterval(heartbeat)
          }
        }, 30000)
        // 保存心跳句柄；重连时先清理上一轮心跳，避免叠加。
        const prevHeartbeat = heartbeats.get(sessionId)
        if (prevHeartbeat) clearInterval(prevHeartbeat)
        heartbeats.set(sessionId, heartbeat)

        const resizeObserver = new ResizeObserver(() => {
          try {
            fitAddon.fit()
            if (ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({
                type: 'resize',
                cols: terminal.cols,
                rows: terminal.rows
              }))
            }
          } catch (e) {
            console.warn('Resize error:', e)
          }
        })
        resizeObserver.observe(terminalElement)
        // 保存 Observer；重连时先断开上一轮，避免重复观察。
        const prevObserver = resizeObservers.get(sessionId)
        if (prevObserver) prevObserver.disconnect()
        resizeObservers.set(sessionId, resizeObserver)
      }

      ws.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data)
          if (message.type === 'output') {
            terminal.write(message.data)
          } else if (message.type === 'connected') {
            terminal.writeln('✓ SSH连接已建立')
            ElMessage.success(`会话 ${sessionId.substring(0, 8)} 已连接`)
          } else if (message.type === 'error') {
            terminal.writeln(`\x1b[31m✗ 错误: ${message.data}\x1b[0m`)
            ElMessage.error(message.data)
          }
        } catch (e) {
          console.error('Parse error:', e)
        }
      }

      ws.onerror = () => {
        terminal.writeln('\x1b[31m✗ WebSocket 连接错误\x1b[0m')
      }

      ws.onclose = (event) => {
        if (userClosedSessions.has(sessionId)) {
          wsConnections.delete(sessionId)
          return
        }

        terminal.writeln('\x1b[33m✗ 连接已断开\x1b[0m')

        if (event.code === 1008) {
          ElMessage.error(event.reason || 'WebSocket 鉴权失败，请重新登录')
          wsConnections.delete(sessionId)
        } else if (reconnectAttempts < maxReconnectAttempts) {
          const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), 10000)
          terminal.writeln(`\x1b[33m将在 ${(delay / 1000).toFixed(1)} 秒后尝试重新连接...\x1b[0m`)
          setTimeout(() => {
            // 组件卸载或用户主动关闭后不再重连。
            if (userClosedSessions.has(sessionId)) {
              wsConnections.delete(sessionId)
              return
            }
            reconnectAttempts++
            setupWebSocket()
          }, delay)
        } else {
          ElMessage.error('连接失败次数过多，请刷新后重试')
          wsConnections.delete(sessionId)
        }
      }

      wsConnections.set(sessionId, ws)
    }

    setupWebSocket()
  } catch (error) {
    ElMessage.error('连接失败: ' + error.message)
    console.error('Connection error:', error)
  }
}

const removeTab = async (targetId) => {
  try {
    await ElMessageBox.confirm('是否关闭此连接？', '确认', {
      confirmButtonText: '是',
      cancelButtonText: '否'
    })

    const index = openTabs.value.findIndex(tab => tab.id === targetId)
    if (index > -1) {
      userClosedSessions.add(targetId)

      // 关闭WebSocket
      const ws = wsConnections.get(targetId)
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close(1000, 'user closed')
      }
      wsConnections.delete(targetId)

      // 清理心跳与 ResizeObserver
      const heartbeat = heartbeats.get(targetId)
      if (heartbeat) {
        clearInterval(heartbeat)
        heartbeats.delete(targetId)
      }
      const observer = resizeObservers.get(targetId)
      if (observer) {
        observer.disconnect()
        resizeObservers.delete(targetId)
      }

      // 销毁terminal
      const termInfo = terminals.get(targetId)
      if (termInfo) {
        termInfo.terminal.dispose()
        terminals.delete(targetId)
      }

      openTabs.value.splice(index, 1)
      ElMessage.success('连接已关闭')
    }
  } catch (error) {
    if (error.message !== 'cancel') {
      console.error('关闭连接时出错:', error)
    }
  }
}

const refreshSessions = async () => {
  try {
    const response = await axios.get('/api/ops/terminal/sessions', { params: { page_size: 100 } })
    activeSessions.value = response.data.data.items.filter(s => s.status === 'online').length
  } catch (error) {
    console.error('刷新失败:', error)
  }
}

onMounted(async () => {
  refreshSessions()
  refreshTimer = setInterval(refreshSessions, 10000)

  const resourceId = getQueryResourceId()
  if (resourceId) {
    await showNewSessionDialog(resourceId)
  }
})

onBeforeUnmount(() => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
  // 先标记所有会话为主动关闭，阻止 onclose 触发重连与错误提示。
  for (const sessionId of wsConnections.keys()) {
    userClosedSessions.add(sessionId)
  }
  // 关闭所有 WebSocket 连接。
  for (const ws of wsConnections.values()) {
    try {
      if (ws && ws.readyState < WebSocket.CLOSING) ws.close(1000, 'component unmounted')
    } catch (e) {
      console.warn('WebSocket close error:', e)
    }
  }
  wsConnections.clear()
  // 清理所有心跳定时器。
  for (const heartbeat of heartbeats.values()) clearInterval(heartbeat)
  heartbeats.clear()
  // 断开所有 ResizeObserver。
  for (const observer of resizeObservers.values()) observer.disconnect()
  resizeObservers.clear()
  // 销毁所有终端实例。
  for (const termInfo of terminals.values()) {
    try {
      termInfo.terminal.dispose()
    } catch (e) {
      console.warn('Terminal dispose error:', e)
    }
  }
  terminals.clear()
})
</script>

<style scoped>
.ssh-terminal {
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
}

.terminal-wrapper {
  padding: 10px;
  background-color: #000;
  border-radius: 4px;
}

.terminal-container {
  width: 100%;
  height: 600px;
  border: 1px solid #dcdfe6;
  background-color: #000;
  color: #0f0;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 14px;
  overflow: auto;
}

.empty-state {
  padding: 40px;
  text-align: center;
}

:deep(.el-tabs__nav-wrap) {
  background-color: var(--bg-container-strong);
}

:deep(.el-tabs__nav-prev),
:deep(.el-tabs__nav-next) {
  background-color: var(--bg-container-strong);
  color: var(--text-secondary);
}
</style>
