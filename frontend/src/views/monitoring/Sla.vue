<template>
  <div class="monitoring-page">
    <div class="page-head">
      <div>
        <h2>SLA统计</h2>
        <p>基于监控告警事件计算可用性、MTTR、MTBF 和故障次数</p>
      </div>
      <el-button :icon="DataAnalysis" type="primary" @click="compute">计算SLA</el-button>
    </div>

    <section class="panel filters">
      <el-select v-model="scopeType" placeholder="范围">
        <el-option label="全局" value="global" />
        <el-option label="资源" value="resource" />
        <el-option label="应用" value="application" />
        <el-option label="集群" value="cluster" />
      </el-select>
      <el-input-number v-model="scopeId" :disabled="scopeType === 'global'" :min="1" placeholder="范围ID" />
      <el-date-picker v-model="range" type="datetimerange" value-format="YYYY-MM-DDTHH:mm:ss" start-placeholder="开始时间" end-placeholder="结束时间" />
    </section>

    <section class="panel">
      <el-table v-loading="loading" :data="rows" empty-text="暂无SLA记录">
        <el-table-column prop="scope_type" label="范围" width="110" />
        <el-table-column prop="scope_id" label="范围ID" width="100" />
        <el-table-column prop="availability" label="可用性(%)" width="100" />
        <el-table-column prop="mttr_seconds" label="MTTR(s)" width="100" />
        <el-table-column prop="mtbf_seconds" label="MTBF(s)" width="100" />
        <el-table-column prop="incident_count" label="故障次数" width="100" />
        <el-table-column prop="alert_count" label="告警次数" width="100" />
        <el-table-column prop="period_start" label="开始" width="170" />
        <el-table-column prop="period_end" label="结束" min-width="170" />
      </el-table>
    </section>
  </div>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { DataAnalysis } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'

const loading = ref(false)
const rows = ref([])
const scopeType = ref('global')
const scopeId = ref(null)
const now = new Date()
const start = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000)
const range = ref([start.toISOString().slice(0, 19), now.toISOString().slice(0, 19)])

async function loadData() {
  loading.value = true
  try {
    const data = await api.listSla({ page_size: 100, scope_type: scopeType.value || undefined })
    rows.value = data?.items || []
  } finally {
    loading.value = false
  }
}

async function compute() {
  if (!range.value?.length) {
    ElMessage.error('请选择统计时间范围')
    return
  }
  await api.computeSla({
    scope_type: scopeType.value,
    scope_id: scopeType.value === 'global' ? null : scopeId.value,
    start: range.value[0],
    end: range.value[1],
  })
  ElMessage.success('SLA计算完成')
  loadData()
}

onMounted(loadData)
</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.panel { margin-bottom: 16px; padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.filters { display: flex; gap: 12px; flex-wrap: wrap; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
