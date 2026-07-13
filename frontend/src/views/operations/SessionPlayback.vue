<template>
  <div class="session-playback">
    <el-page-header :icon="VideoPlay" title="会话回放" content="运维中心" />

    <el-card class="box-card">
      <template #header>
        <div class="card-header">
          <span>录制列表</span>
          <div class="header-actions">
            <el-input
              v-model="searchText"
              placeholder="搜索录制"
              style="width: 200px"
              @input="searchRecordings"
            />
            <el-button @click="loadRecordings">刷新</el-button>
          </div>
        </div>
      </template>

      <el-table
        v-loading="loading"
        :data="recordings"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="session_id" label="会话 ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag
              :type="row.status === 'recording' ? 'warning' : 'success'"
            >
              {{ row.status === 'recording' ? '录制中' : '已停止' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="duration" label="时长" width="100">
          <template #default="{ row }">
            {{ formatDuration(row.duration) }}
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="170" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="recordingActions(row)" />
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-model:current-page="currentPage"
        v-model:page-size="pageSize"
        :page-sizes="[10, 20, 50, 100]"
        :total="total"
        layout="total, sizes, prev, pager, next, jumper"
        style="margin-top: 20px"
        @change="loadRecordings"
      />
    </el-card>

    <!-- 回放对话框 -->
    <el-dialog
      v-model="playbackDialogVisible"
      title="会话回放"
      width="90%"
      :fullscreen="fullscreen"
    >
      <div class="playback-container">
        <!-- 播放器 -->
        <div class="player">
          <div class="terminal-output" ref="terminalOutput">
            <div v-for="(cmd, idx) in currentPlayback" :key="idx" class="command-line">
              <span class="command">$ {{ cmd.command }}</span>
              <div v-if="cmd.output" class="output">{{ cmd.output }}</div>
            </div>
          </div>
        </div>

        <!-- 播放控制 -->
        <div class="controls">
          <div class="progress-bar">
            <el-slider
              v-model="playbackPosition"
              :max="playbackDuration"
              :step="1"
              @change="seekTo"
              style="flex: 1"
            />
            <span class="time-text">
              {{ formatTime(playbackPosition) }} / {{ formatTime(playbackDuration) }}
            </span>
          </div>

          <div class="button-group">
            <el-button-group>
              <el-button
                :icon="playbackPlaying ? Pause : VideoPlay"
                @click="togglePlayback"
              >
                {{ playbackPlaying ? '暂停' : '播放' }}
              </el-button>
              <el-button :icon="Stop" @click="stopPlayback">
                停止
              </el-button>
            </el-button-group>

            <el-select
              v-model="playbackSpeed"
              placeholder="播放速度"
              style="width: 120px"
              @change="changePlaybackSpeed"
            >
              <el-option label="0.5x" :value="0.5" />
              <el-option label="1x" :value="1" />
              <el-option label="1.5x" :value="1.5" />
              <el-option label="2x" :value="2" />
            </el-select>

            <el-button
              :icon="fullscreen ? Collapse : Expand"
              @click="toggleFullscreen"
            >
              {{ fullscreen ? '退出全屏' : '全屏' }}
            </el-button>
          </div>
        </div>

        <!-- 命令列表 -->
        <div class="command-list">
          <div class="title">命令时间轴</div>
          <div class="timeline">
            <div
              v-for="(cmd, idx) in playbackData.commands"
              :key="idx"
              class="timeline-item"
              :class="{ active: idx === currentCommandIndex }"
              @click="jumpToCommand(idx)"
            >
              <div class="time">{{ formatTime(cmd.timestamp) }}</div>
              <div class="command-text">{{ cmd.command }}</div>
              <el-tag
                :type="getRiskColor(cmd.risk_level)"
                size="small"
              >
                {{ cmd.risk_level }}
              </el-tag>
            </div>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { VideoPlay, Pause, Stop, Expand, Collapse, Delete } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const recordings = ref([])
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)
const searchText = ref('')

// 回放相关
const playbackDialogVisible = ref(false)
const playbackData = ref({})
const currentPlayback = ref([])
const playbackPosition = ref(0)
const playbackDuration = ref(0)
const playbackPlaying = ref(false)
const playbackSpeed = ref(1)
const fullscreen = ref(false)
const currentCommandIndex = ref(0)
const playbackInterval = ref(null)

const loadRecordings = async () => {
  loading.value = true
  try {
    const response = await axios.get('/api/ops/recordings', {
      params: {
        page: currentPage.value,
        page_size: pageSize.value,
      }
    })
    recordings.value = response.data.data.items
    total.value = response.data.data.total
  } catch (error) {
    ElMessage.error('加载录制失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }
}

const searchRecordings = async () => {
  currentPage.value = 1
  await loadRecordings()
}

const recordingActions = (row) => [
  {
    label: '播放',
    icon: VideoPlay,
    type: 'primary',
    pinned: true,
    onClick: () => playRecording(row),
  },
  {
    label: '删除',
    icon: Delete,
    type: 'danger',
    onClick: () => deleteRecording(row),
  },
]

const playRecording = async (row) => {
  try {
    const response = await axios.get(`/api/ops/recordings/${row.id}/playback`)
    playbackData.value = response.data.data
    playbackDuration.value = playbackData.value.duration || 3600
    playbackPosition.value = 0
    currentCommandIndex.value = 0
    currentPlayback.value = []
    playbackDialogVisible.value = true
  } catch (error) {
    ElMessage.error('加载回放数据失败')
  }
}

const togglePlayback = () => {
  playbackPlaying.value = !playbackPlaying.value
  if (playbackPlaying.value) {
    startPlayback()
  } else {
    stopPlaybackInterval()
  }
}

const stopPlayback = () => {
  playbackPlaying.value = false
  stopPlaybackInterval()
  playbackPosition.value = 0
  currentCommandIndex.value = 0
  currentPlayback.value = []
}

const startPlayback = () => {
  stopPlaybackInterval()
  playbackInterval.value = setInterval(() => {
    playbackPosition.value += 100 / playbackSpeed.value
    if (playbackPosition.value >= playbackDuration.value) {
      stopPlayback()
    } else {
      updatePlayback()
    }
  }, 100)
}

const stopPlaybackInterval = () => {
  if (playbackInterval.value) {
    clearInterval(playbackInterval.value)
    playbackInterval.value = null
  }
}

const seekTo = () => {
  updatePlayback()
}

const updatePlayback = () => {
  const pos = playbackPosition.value
  const commands = playbackData.value.commands || []
  const visibleCommands = commands.filter(c => c.timestamp <= pos)
  currentPlayback.value = visibleCommands
  currentCommandIndex.value = visibleCommands.length - 1
}

const jumpToCommand = (idx) => {
  const commands = playbackData.value.commands || []
  if (idx < commands.length) {
    playbackPosition.value = commands[idx].timestamp
    updatePlayback()
  }
}

const changePlaybackSpeed = () => {
  if (playbackPlaying.value) {
    stopPlaybackInterval()
    startPlayback()
  }
}

const toggleFullscreen = () => {
  fullscreen.value = !fullscreen.value
}

const deleteRecording = async (row) => {
  try {
    await ElMessageBox.confirm('确定删除该录制吗?', '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })

    await axios.delete(`/api/ops/recordings/${row.id}`)
    ElMessage.success('删除成功')
    await loadRecordings()
  } catch (error) {
    if (error.message !== 'cancel') {
      ElMessage.error('删除失败')
    }
  }
}

const formatDuration = (seconds) => {
  if (!seconds) return '-'
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const secs = seconds % 60
  return `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
}

const formatTime = (seconds) => {
  if (!seconds) return '00:00:00'
  return formatDuration(Math.floor(seconds))
}

const getRiskColor = (risk) => {
  const colors = {
    'low': 'success',
    'medium': 'warning',
    'high': 'danger',
    'critical': 'danger'
  }
  return colors[risk] || 'info'
}

onMounted(() => {
  loadRecordings()
})
</script>

<style scoped>
.session-playback {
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

.playback-container {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.player {
  background: #1e1e1e;
  color: #d4d4d4;
  padding: 20px;
  border-radius: 4px;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 12px;
  line-height: 1.5;
  max-height: 400px;
  overflow-y: auto;
  min-height: 200px;
}

.terminal-output {
  white-space: pre-wrap;
  word-break: break-all;
}

.command-line {
  margin-bottom: 10px;
}

.command {
  color: #4ec9b0;
  font-weight: bold;
}

.output {
  color: #d4d4d4;
  margin-top: 5px;
  margin-left: 20px;
  opacity: 0.8;
}

.controls {
  display: flex;
  flex-direction: column;
  gap: 15px;
}

.progress-bar {
  display: flex;
  align-items: center;
  gap: 10px;
}

.time-text {
  min-width: 120px;
  text-align: right;
  font-size: 12px;
}

.button-group {
  display: flex;
  gap: 10px;
  align-items: center;
}

.command-list {
  border-top: 1px solid #dcdfe6;
  padding-top: 15px;
}

.title {
  font-weight: bold;
  margin-bottom: 10px;
}

.timeline {
  max-height: 200px;
  overflow-y: auto;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  padding: 10px;
}

.timeline-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px;
  cursor: pointer;
  border-radius: 4px;
  transition: background-color 0.3s;
}

.timeline-item:hover,
.timeline-item.active {
  background-color: var(--menu-bg-hover);
}

.time {
  min-width: 70px;
  font-weight: bold;
  color: #409eff;
  font-size: 12px;
}

.command-text {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
}
</style>
