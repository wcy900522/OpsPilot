<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>资源变更历史</h2>
        <p>查看资源的历史变更记录与前后数据对比。</p>
      </div>
      <el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button>
    </div>
    <section class="panel">
      <div class="toolbar">
        <el-input v-model.number="query.resource_id" type="number" clearable placeholder="资源ID" class="filter" @keyup.enter="loadData" />
        <el-input v-model="query.event_type" clearable placeholder="事件类型" class="filter" @keyup.enter="loadData" />
        <el-button :icon="Search" @click="loadData">查询</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" height="620" empty-text="暂无资源变更记录">
        <el-table-column prop="created_at" label="时间" width="170" />
        <el-table-column prop="resource_id" label="资源ID" width="100" />
        <el-table-column prop="event_type" label="事件类型" min-width="180" />
        <el-table-column prop="operator_id" label="操作人" width="120" />
        <el-table-column label="前后数据" width="120">
          <template #default="{ row }">
            <el-button size="small" @click="current = row; visible = true">查看</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="footer">
        <el-pagination v-model:current-page="query.page" v-model:page-size="query.page_size" background layout="total, sizes, prev, pager, next" :total="total" @current-change="loadData" @size-change="loadData" />
      </div>
    </section>
    <el-dialog v-model="visible" title="变更详情" width="860px">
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
const query = reactive({ page: 1, page_size: 20, resource_id: undefined, event_type: '' })

async function loadData() {
  loading.value = true
  try {
    const page = await api.listHistory({
      ...query,
      resource_id: query.resource_id || undefined,
      event_type: query.event_type || undefined,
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
