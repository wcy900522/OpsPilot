<template>
  <div class="session-replay ui-workbench">
    <PageHeader :title="&quot;会话回放&quot;" icon="Monitor" accent="var(--color-primary)" />
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <template #header><span>会话录像</span></template>
      <template #filters>
        <ListFilterBar>
            <el-input class="list-filter-search"
              v-model="searchKeyword"
              placeholder="搜索会话ID"
              clearable
              @keyup.enter="loadData"
            />
            <template #actions>
              <el-button @click="loadData">搜索</el-button>
            <el-button @click="refreshData">刷新</el-button>
            </template>
          </ListFilterBar>
      </template>

      <!-- 会话列表 -->
      <el-table class="list-data-table"
        v-loading="(loading) || pageQueryState.loading"
        :data="sessionList"
        stripe
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column v-bind="listColumns.key" prop="session_id" label="会话ID" />
        <el-table-column prop="user_id" label="用户ID" width="80" />
        <el-table-column prop="resource_id" label="资源ID" width="80" />
        <el-table-column v-bind="listColumns.date" prop="started_at" label="开始时间" />
        <el-table-column prop="duration_seconds" label="时长(秒)" width="100" />
        <el-table-column v-bind="listColumns.quantity" prop="command_count" label="命令数" />
        <el-table-column v-bind="listColumns.quantity" prop="record_count" label="录像片段" />
        <el-table-column label="来源" width="110">
          <template #default="{ row }">
            <el-tag :type="row.replay_source === 'terminal' ? 'success' : 'warning'" size="small">
              {{ row.replay_source === 'terminal' ? '终端录像' : '命令审计' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination v-model:page="currentPage" v-model:page-size="pageSize" :page-sizes="[10, 20, 50, 100]" :total="total" show-total jumper />
      </template>

    </DataTableCard>

    <!-- 播放器对话框 -->
    <el-dialog v-model="playerVisible" title="会话回放播放器" width="90%" @closed="stopSession">
      <div class="replay-player">
        <el-alert
          v-if="replaySource === 'command_audit'"
          type="warning"
          :closable="false"
          show-icon
          title="该历史会话没有终端录像，当前使用命令审计内容生成回放。新会话将自动录制终端输出。"
          style="margin-bottom: 12px"
        />
        <div class="video-container" id="replay-container">
          <div class="terminal-output">
            <pre>{{ terminalContent || '暂无可回放内容' }}</pre>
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
          <div style="text-align: center; color: var(--text-tertiary); font-size: 12px">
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
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListPagination from '@/components/common/ListPagination.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ref, onBeforeUnmount, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { DataAnalysis, VideoPlay, Download, View } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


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
const replayRecords = ref([])
const replaySource = ref('terminal')
let playbackTimer = null

const detailsVisible = ref(false)
const currentSession = ref(null)

const loadData = async () => {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {
sessionList.value=[]


  loading.value = true
  try {
    const response = await axios.get('/api/ops/session-records', {
      params: {
        page: currentPage.value,
        page_size: pageSize.value,
        keyword: searchKeyword.value || undefined,
      },
    })
 if (!_isCurrentQuery()) return;


    sessionList.value = response.data.data.items
    total.value = response.data.data.total
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadData", error);

    ElMessage.error('加载数据失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }

  })
}

const refreshData = () => {
  currentPage.value = 1
  loadData()
}

const playReplay = async (row) => {
  stopPlaybackTimer()
  currentSession.value = row
  playerVisible.value = true
  playerState.value = 'stopped'
  terminalContent.value = ''
  progressPercent.value = 0
  currentTime.value = '00:00:00'
  replaySource.value = row.replay_source || 'terminal'

  try {
    const response = await axios.get(`/api/ops/session-records/${row.id}`)
    const payload = response.data.data || {}
    replaySource.value = payload.replay_source || row.replay_source || 'terminal'
    replayRecords.value = normalizeReplayRecords(payload.records || [])

    const lastOffset = replayRecords.value.length
      ? replayRecords.value[replayRecords.value.length - 1].offset
      : 0
    const rawDuration = payload.duration_seconds || row.duration_seconds || 0
    const totalSeconds = replaySource.value === 'command_audit'
      ? Math.max(lastOffset, replayRecords.value.length ? 1 : 0)
      : Math.max(rawDuration, lastOffset)
    totalTime.value = formatTime(totalSeconds)
    currentSession.value = {
      ...row,
      duration_seconds: totalSeconds,
      record_count: payload.record_count ?? row.record_count,
      command_count: payload.command_count ?? row.command_count
    }

    if (!replayRecords.value.length) {
      ElMessage.warning('该会话没有可回放内容')
      return
    }
    playSession()
  } catch (error) {
    ElMessage.error('加载回放失败: ' + (error.response?.data?.message || error.message))
    playerState.value = 'stopped'
  }
}

const playSession = () => {
  if (!replayRecords.value.length) {
    ElMessage.warning('暂无可播放内容')
    return
  }
  playerState.value = 'playing'
  renderUntil(currentSeconds())
  startPlaybackTimer()
}

const pauseSession = () => {
  playerState.value = 'paused'
  stopPlaybackTimer()
}

const stopSession = () => {
  stopPlaybackTimer()
  playerState.value = 'stopped'
  progressPercent.value = 0
  currentTime.value = '00:00:00'
  terminalContent.value = ''
}

const seekProgress = (value) => {
  if (currentSession.value) {
    const totalSeconds = currentSession.value.duration_seconds || 0
    const seekSeconds = Math.floor((value / 100) * totalSeconds)
    currentTime.value = formatTime(seekSeconds)
    renderUntil(seekSeconds)
    if (playerState.value === 'playing') {
      startPlaybackTimer()
    }
  }
}

const normalizeReplayRecords = (records) => {
  const normalized = records
    .map((record, index) => ({
      ...record,
      offset: Number.isFinite(Number(record.offset))
        ? Number(record.offset)
        : index,
      data: record.data || ''
    }))
    .filter(record => record.data)
    .sort((a, b) => a.offset - b.offset)
  const firstOffset = normalized.length ? normalized[0].offset : 0
  return normalized.map(record => ({
    ...record,
    offset: Math.max(0, record.offset - firstOffset)
  }))
}

const startPlaybackTimer = () => {
  stopPlaybackTimer()
  const startedAt = Date.now()
  const baseSeconds = currentSeconds()
  playbackTimer = window.setInterval(() => {
    const elapsed = ((Date.now() - startedAt) / 1000) * Number(playbackSpeed.value || 1)
    const seconds = baseSeconds + elapsed
    renderUntil(seconds)
    updateProgress(seconds)
    if (seconds >= (currentSession.value?.duration_seconds || 0)) {
      stopPlaybackTimer()
      playerState.value = 'stopped'
    }
  }, 120)
}

const stopPlaybackTimer = () => {
  if (playbackTimer) {
    window.clearInterval(playbackTimer)
    playbackTimer = null
  }
}

const currentSeconds = () => {
  const totalSeconds = currentSession.value?.duration_seconds || 0
  return Math.floor((progressPercent.value / 100) * totalSeconds)
}

const renderUntil = (seconds) => {
  terminalContent.value = replayRecords.value
    .filter(record => record.offset <= seconds)
    .map(record => record.data)
    .join('')
}

const updateProgress = (seconds) => {
  const totalSeconds = currentSession.value?.duration_seconds || 0
  const clamped = Math.min(seconds, totalSeconds)
  currentTime.value = formatTime(Math.floor(clamped))
  progressPercent.value = totalSeconds ? Math.min(100, Math.round((clamped / totalSeconds) * 100)) : 0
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

const rowActions = (row) => [
  { label: '播放', icon: VideoPlay, onClick: () => playReplay(row), type: 'primary', pinned: true },
  { label: '下载', icon: Download, onClick: () => downloadReplay(row) },
  { label: '详情', icon: View, onClick: () => viewDetails(row) },
]

const formatTime = (seconds) => {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const secs = seconds % 60
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

onMounted(() => {
  loadData()
})

onBeforeUnmount(() => {
  stopPlaybackTimer()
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
