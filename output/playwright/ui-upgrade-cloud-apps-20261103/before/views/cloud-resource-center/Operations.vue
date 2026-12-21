<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>操作记录</h2>
        <p>记录云资源操作人、请求参数、返回结果、RequestID、状态和耗时。</p>
      </div>
      <el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button>
    </div>
    <section class="panel">
      <div class="toolbar">
        <el-input v-model="query.keyword" clearable placeholder="关键字 / RequestID / 错误" class="search" @keyup.enter="loadData" />
        <el-input v-model="query.status" clearable placeholder="状态" class="filter" @keyup.enter="loadData" />
        <el-input v-model="query.operation" clearable placeholder="操作" class="filter" @keyup.enter="loadData" />
        <el-button :icon="Search" @click="loadData">查询</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" height="600" empty-text="暂无操作记录">
        <el-table-column prop="operation" label="操作" width="120" />
        <el-table-column prop="resource_id" label="资源ID" width="100" />
        <el-table-column prop="cloud_type" label="云厂商" width="110" />
        <el-table-column prop="region" label="Region" width="110" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }"><el-tag :type="row.status === 'success' ? 'success' : row.status === 'failed' ? 'danger' : 'warning'">{{ row.status }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="request_id" label="RequestID" width="160" show-overflow-tooltip />
        <el-table-column prop="duration_ms" label="耗时ms" width="100" />
        <el-table-column prop="error_message" label="错误信息" min-width="160" show-overflow-tooltip />
        <el-table-column prop="created_at" label="操作时间" width="170" />
        <el-table-column label="详情" width="120" fixed="right">
          <template #default="{ row }"><TableActions :max="1" :actions="rowActions(row)" /></template>
        </el-table-column>
      </el-table>
      <div class="footer">
        <el-pagination v-model:current-page="query.page" v-model:page-size="query.page_size" background layout="total, sizes, prev, pager, next" :total="total" @current-change="loadData" @size-change="loadData" />
      </div>
    </section>
    <el-dialog v-model="visible" title="操作详情" width="760px">
      <pre class="json-view">{{ JSON.stringify(current, null, 2) }}</pre>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { Refresh, Search, View } from '@element-plus/icons-vue'
import TableActions from '@/components/common/TableActions.vue'
import * as api from '@/api/cloudResourceCenter'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const visible = ref(false)
const current = ref(null)
const query = reactive({ page: 1, page_size: 20, keyword: '', status: '', operation: '' })

const rowActions = (row) => [
  { label: '查看', icon: View, type: 'primary', pinned: true, onClick: () => { current.value = row; visible.value = true } },
]

async function loadData() {
  loading.value = true
  try {
    const page = await api.listOperations({
      ...query,
      keyword: query.keyword || undefined,
      status: query.status || undefined,
      operation: query.operation || undefined,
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
.search { width: 280px; }
.filter { width: 160px; }
.footer { display: flex; justify-content: flex-end; margin-top: 14px; }
.json-view { max-height: 520px; overflow: auto; padding: 12px; border: 1px solid var(--border-color); border-radius: var(--radius-card); background: var(--bg-input); color: var(--text-secondary); font: 12px/1.55 var(--font-mono); }
</style>
