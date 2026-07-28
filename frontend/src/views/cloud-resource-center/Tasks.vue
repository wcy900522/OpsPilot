<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>异步任务中心</h2>
        <p>所有云资源生命周期操作都会形成任务记录，可追踪状态、结果和失败原因。</p>
      </div>
      <el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button>
    </div>
    <section class="panel">
      <div class="toolbar">
        <el-input v-model="query.status" clearable placeholder="状态" class="filter" @keyup.enter="loadData" />
        <el-input v-model="query.action" clearable placeholder="操作" class="filter" @keyup.enter="loadData" />
        <el-button :icon="Search" @click="loadData">查询</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" height="600" empty-text="暂无任务记录">
        <el-table-column prop="task_no" label="任务号" min-width="180" />
        <el-table-column prop="action" label="操作" width="120" />
        <el-table-column prop="resource_id" label="资源ID" width="100" />
        <el-table-column prop="cloud_type" label="云厂商" width="110" />
        <el-table-column prop="resource_type" label="类型" width="110" />
        <el-table-column prop="region" label="Region" width="110" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }"><el-tag :type="row.status === 'success' ? 'success' : row.status === 'failed' ? 'danger' : 'warning'">{{ row.status }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="duration_ms" label="耗时ms" width="100" />
        <el-table-column prop="error_message" label="失败原因" min-width="160" show-overflow-tooltip />
        <el-table-column prop="created_at" label="创建时间" width="170" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
      <div class="footer">
        <el-pagination v-model:current-page="query.page" v-model:page-size="query.page_size" background layout="total, sizes, prev, pager, next" :total="total" @current-change="loadData" @size-change="loadData" />
      </div>
    </section>
    <el-dialog v-model="visible" title="任务详情" width="760px">
      <pre class="json-view">{{ JSON.stringify(current, null, 2) }}</pre>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Search, RefreshRight, View } from '@element-plus/icons-vue'
import TableActions from '@/components/common/TableActions.vue'
import * as api from '@/api/cloudResourceCenter'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const visible = ref(false)
const current = ref(null)
const query = reactive({ page: 1, page_size: 20, status: '', action: '' })

const rowActions = (row) => [
  {
    label: '重试',
    icon: RefreshRight,
    type: 'primary',
    pinned: true,
    show: row.status === 'failed',
    confirm: `确认重试任务 ${row.task_no || row.id}？`,
    onClick: () => retry(row),
  },
  {
    label: '查看',
    icon: View,
    type: 'primary',
    pinned: true,
    onClick: () => { current.value = row; visible.value = true },
  },
]

async function loadData() {
  loading.value = true
  try {
    const page = await api.listTasks({ ...query, status: query.status || undefined, action: query.action || undefined })
    rows.value = page?.items || []
    total.value = page?.total || 0
  } finally {
    loading.value = false
  }
}

async function retry(row) {
  const task = await api.retryTask(row.id)
  ElMessage.success(`重试完成：${task.status}`)
  loadData()
}

onMounted(loadData)
</script>

<style scoped>
.cloud-page { display: flex; flex-direction: column; gap: 16px; }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.page-head h2 { margin: 0 0 4px; color: var(--text-primary); font-size: 20px; }
.page-head p { margin: 0; color: var(--text-tertiary); }
.panel { border: 1px solid var(--border-color); border-radius: var(--radius-card); background: var(--bg-container); padding: 16px; }
.toolbar { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }
.filter { width: 180px; }
.footer { display: flex; justify-content: flex-end; margin-top: 14px; }
.json-view { max-height: 520px; overflow: auto; padding: 12px; border: 1px solid var(--border-color); border-radius: var(--radius-card); background: var(--bg-input); color: var(--text-secondary); font: 12px/1.55 var(--font-mono); }
</style>
