<template>
  <div class="monitoring-page">
    <div class="page-head">
      <div>
        <h2>告警中心</h2>
        <p>展示从 Prometheus 或 AlertManager 同步的真实告警事件</p>
      </div>
      <div class="actions">
        <el-input v-model="keyword" clearable placeholder="搜索告警名称或摘要" :prefix-icon="Search" @keyup.enter="loadData" />
        <el-select v-model="status" clearable placeholder="状态">
          <el-option label="firing" value="firing" />
          <el-option label="active" value="active" />
          <el-option label="acknowledged" value="acknowledged" />
          <el-option label="resolved" value="resolved" />
          <el-option label="closed" value="closed" />
        </el-select>
        <el-select v-model="severity" clearable placeholder="等级">
          <el-option label="critical" value="critical" />
          <el-option label="warning" value="warning" />
          <el-option label="info" value="info" />
        </el-select>
        <el-button :icon="Refresh" type="primary" @click="loadData">刷新</el-button>
      </div>
    </div>

    <section class="panel">
      <div class="bulk">
        <el-button :disabled="!selected.length" @click="runAction('ack')">确认</el-button>
        <el-button :disabled="!selected.length" @click="runAction('recover')">恢复</el-button>
        <el-button :disabled="!selected.length" type="danger" plain @click="runAction('close')">关闭</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" empty-text="暂无告警" @selection-change="selected = $event">
        <el-table-column type="selection" width="48" />
        <el-table-column prop="name" label="告警名称" min-width="180" />
        <el-table-column prop="severity" label="等级" width="110">
          <template #default="{ row }">
            <el-tag :type="severityType(row.severity)">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120" />
        <el-table-column prop="source" label="来源" width="120" />
        <el-table-column prop="summary" label="摘要" min-width="160" show-overflow-tooltip />
        <el-table-column prop="starts_at" label="开始时间" width="170" />
        <el-table-column prop="ends_at" label="恢复时间" width="170" />
      </el-table>
      <div class="pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100, 200]"
          layout="total, sizes, prev, pager, next"
          @size-change="loadData"
          @current-change="loadData"
        />
      </div>
    </section>
  </div>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { Refresh, Search } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'

const loading = ref(false)
const rows = ref([])
const selected = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')
const status = ref('')
const severity = ref('')

function severityType(value) {
  return ['critical', 'fatal'].includes(value) ? 'danger' : value === 'warning' ? 'warning' : 'info'
}

async function loadData() {
  loading.value = true
  try {
    const data = await api.listAlerts({
      page: page.value,
      page_size: pageSize.value,
      keyword: keyword.value || undefined,
      status: status.value || undefined,
      severity: severity.value || undefined,
    })
    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

async function runAction(action) {
  const ids = selected.value.map((item) => item.id)
  if (!ids.length) return
  if (action === 'ack') await api.ackAlerts(ids)
  if (action === 'recover') await api.recoverAlerts(ids)
  if (action === 'close') await api.closeAlerts(ids)
  ElMessage.success('操作完成')
  selected.value = []
  loadData()
}

onMounted(loadData)
</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 10px; }
.actions .el-input { width: 260px; }
.actions .el-select { width: 140px; }
.panel { padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.bulk { display: flex; gap: 10px; margin-bottom: 12px; }
.pagination { display: flex; justify-content: flex-end; padding-top: 16px; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
@media (max-width: 760px) {
  .page-head, .actions { flex-direction: column; align-items: stretch; }
  .actions .el-input, .actions .el-select { width: 100%; }
}
</style>
