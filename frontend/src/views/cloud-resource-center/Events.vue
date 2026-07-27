<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>运营事件流</h2>
        <p>汇总资源变更、告警、发布、自动化和日志归档事件。</p>
      </div>
      <div class="actions">
        <el-button :icon="Refresh" @click="loadData">刷新</el-button>
      </div>
    </div>
    <section class="panel">
      <div class="toolbar">
        <el-input v-model="query.keyword" clearable placeholder="关键字" class="filter" @keyup.enter="loadData" />
        <el-select v-model="query.source" clearable placeholder="来源" class="filter" @change="loadData">
          <el-option label="资源变更" value="resource_change" />
          <el-option label="云资源" value="cloud_resource" />
          <el-option label="监控" value="monitoring" />
          <el-option label="发布" value="cicd" />
          <el-option label="自动化" value="automation" />
          <el-option label="日志中心" value="log_center" />
        </el-select>
        <el-select v-model="query.severity" clearable placeholder="级别" class="filter" @change="loadData">
          <el-option label="info" value="info" />
          <el-option label="warning" value="warning" />
          <el-option label="critical" value="critical" />
        </el-select>
        <el-button :icon="Search" @click="loadData">查询</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" height="620" empty-text="暂无事件">
        <el-table-column prop="created_at" label="时间" width="170" />
        <el-table-column prop="source" label="来源" width="120" />
        <el-table-column prop="event_type" label="事件类型" width="140" />
        <el-table-column prop="severity" label="级别" width="100">
          <template #default="{ row }">
            <el-tag :type="row.severity === 'critical' ? 'danger' : row.severity === 'warning' ? 'warning' : 'info'">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="标题" min-width="180" show-overflow-tooltip />
        <el-table-column prop="summary" label="摘要" min-width="160" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="120" />
        <el-table-column label="详情" width="120" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="current = row; visible = true">查看</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="footer">
        <el-pagination v-model:current-page="query.page" v-model:page-size="query.page_size" background layout="total, sizes, prev, pager, next" :total="total" @current-change="loadData" @size-change="loadData" />
      </div>
    </section>
    <el-dialog v-model="visible" title="事件详情" width="760px">
      <pre class="json-view">{{ JSON.stringify(current, null, 2) }}</pre>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { Refresh, Search } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const visible = ref(false)
const current = ref(null)
const query = reactive({ page: 1, page_size: 20, keyword: '', source: '', severity: '' })

async function loadData() {
  loading.value = true
  try {
    const page = await api.listEvents({
      ...query,
      keyword: query.keyword || undefined,
      source: query.source || undefined,
      severity: query.severity || undefined,
    })
    rows.value = page?.items || []
    total.value = page?.total || 0
  } finally {
    loading.value = false
  }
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
