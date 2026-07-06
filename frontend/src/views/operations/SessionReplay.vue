<template>
  <div class="session-replay">
    <el-page-header :icon="DataAnalysis" title="会话回放" content="运维中心" />

    <el-card class="box-card">
      <template #header>
        <div class="card-header">
          <span>会话录像</span>
          <div class="header-actions">
            <el-input
              v-model="searchKeyword"
              placeholder="搜索会话ID"
              style="width: 200px"
              clearable
              @keyup.enter="loadData"
            />
            <el-button @click="loadData">搜索</el-button>
            <el-button @click="refreshData">刷新</el-button>
          </div>
        </div>
      </template>

      <!-- 会话列表 -->
      <el-table
        v-loading="loading"
        :data="sessionList"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="session_id" label="会话ID" width="180" show-overflow-tooltip />
        <el-table-column prop="user_id" label="用户ID" width="100" />
        <el-table-column prop="resource_id" label="资源ID" width="100" />
        <el-table-column prop="started_at" label="开始时间" width="180" />
        <el-table-column prop="duration_seconds" label="时长(秒)" width="120" />
        <el-table-column prop="command_count" label="命令数" width="100" />
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <el-button
              type="primary"
              size="small"
              @click="playReplay(row)"
            >
              播放
            </el-button>
            <el-button
              type="default"
              size="small"
              @click="downloadReplay(row)"
            >
              下载
            </el-button>
            <el-button
              type="info"
              size="small"
              @click="viewDetails(row)"
            >
              详情
            </el-button>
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

    <!-- 播放器对话框 -->
    <el-dialog v-model="playerVisible" title="会话回放播放器" width="90%">
      <div class="replay-player">
        <div class="video-container" id="replay-container">
          <div class="terminal-output">
            <pre>{{ terminalContent }}</pre>
          </div>
        </div>
        <div class="controls">
          <el-button @click="playSession" :disabled="playerState === 'playing'">
            <template v-if="playerState === 'playing'">播放中...</template>
            <template v-else>播放</template>
          </el-button>
          <el-button @click="pauseSession" :disabled="playerState !== 'playing'">暂停</el-button>
          <el-button @click="stopSession">停止</el-button>
          <span style="margin-left: 20px">速度: </span>
          <el-select v-model="playbackSpeed" style="width: 100px">
            <el-option label="0.5x" value="0.5" />
            <el-option label="1x" value="1" />
            <el-option label="1.5x" value="1.5" />
            <el-option label="2x" value="2" />
          </el-select>
          <el-slider
            v-model="progressPercent"
            style="margin: 20px 0"
            @change="seekProgress"
          />
          <div style="text-align: center; color: #666; font-size: 12px">
            {{ currentTime }} / {{ totalTime }}
          </div>
        </div>
      </div>
    </el-dialog>

    <!-- 详情对话框 -->
    <el-dialog v-model="detailsVisible" title="会话详情" width="700px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="会话ID">{{ currentSession?.session_id }}</el-descriptions-item>
        <el-descriptions-item label="用户ID">{{ currentSession?.user_id }}</el-descriptions-item>
        <el-descriptions-item label="资源ID">{{ currentSession?.resource_id }}</el-descriptions-item>
        <el-descriptions-item label="开始时间">{{ currentSession?.started_at }}</el-descriptions-item>
        <el-descriptions-item label="时长(秒)">{{ currentSession?.duration_seconds }}</el-descriptions-item>
        <el-descriptions-item label="命令数">{{ currentSession?.command_count }}</el-descriptions-item>
        <el-descriptions-item label="终端行">{{ currentSession?.terminal_rows }}</el-descriptions-item>
        <el-descriptions-item label="终端列">{{ currentSession?.terminal_cols }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { DataAnalysis } from '@element-plus/icons-vue'
import axios from 'axios'

const loading = ref(false)
const sessionList = ref([])
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)

const searchKeyword = ref('')

const playerVisible = ref(false)
const playerState = ref('stopped') // stopped, playing, paused
const playbackSpeed = ref('1')
const progressPercent = ref(0)
const currentTime = ref('00:00:00')
const totalTime = ref('00:00:00')
const terminalContent = ref('')

const detailsVisible = ref(false)
const currentSession = ref(null)

const loadData = async () => {
  loading.value = true
  try {
    const response = await axios.get('/api/ops/session-records', {
      params: {
        page: currentPage.value,
        page_size: pageSize.value,
        keyword: searchKeyword.value || undefined,
      },
    })

    sessionList.value = response.data.data.items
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

const playReplay = async (row) => {
  currentSession.value = row
  playerVisible.value = true
  playerState.value = 'playing'

  try {
    const response = await axios.get(`/api/ops/session-records/${row.id}`)
    const records = response.data.data.records || []

    // 模拟显示会话内容
    terminalContent.value = records
      .map(r => r.data || '')
      .join('')

    // 计算总时间
    const totalSeconds = row.duration_seconds || 0
    totalTime.value = formatTime(totalSeconds)
  } catch (error) {
    ElMessage.error('加载回放失败: ' + (error.response?.data?.message || error.message))
    playerState.value = 'stopped'
  }
}

const playSession = () => {
  playerState.value = 'playing'
  ElMessage.info('回放播放中...')
}

const pauseSession = () => {
  playerState.value = 'paused'
}

const stopSession = () => {
  playerState.value = 'stopped'
  progressPercent.value = 0
  currentTime.value = '00:00:00'
}

const seekProgress = (value) => {
  if (currentSession.value) {
    const totalSeconds = currentSession.value.duration_seconds || 0
    const seekSeconds = Math.floor((value / 100) * totalSeconds)
    currentTime.value = formatTime(seekSeconds)
  }
}

const downloadReplay = async (row) => {
  try {
    const response = await axios.get(`/api/ops/session-records/${row.id}/download`, {
      responseType: 'blob'
    })

    const url = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', `session-${row.id}.tar.gz`)
    document.body.appendChild(link)
    link.click()
    link.parentNode.removeChild(link)

    ElMessage.success('下载成功')
  } catch (error) {
    ElMessage.error('下载失败: ' + (error.response?.data?.message || error.message))
  }
}

const viewDetails = (row) => {
  currentSession.value = row
  detailsVisible.value = true
}

const formatTime = (seconds) => {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const secs = seconds % 60
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

onMounted(() => {
  loadData()
})
</script>

<style scoped>
.session-replay {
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

.replay-player {
  padding: 20px;
}

.video-container {
  border: 1px solid #dcdfe6;
  background-color: #000;
  padding: 20px;
  border-radius: 4px;
  margin-bottom: 20px;
}

.terminal-output {
  color: #0f0;
  font-family: 'Monaco', 'Menlo', 'Courier New', monospace;
  font-size: 12px;
  line-height: 1.5;
  overflow: auto;
  max-height: 500px;
}

.terminal-output pre {
  margin: 0;
  white-space: pre-wrap;
  word-wrap: break-word;
}

.controls {
  border-top: 1px solid #dcdfe6;
  padding-top: 20px;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
</style>
