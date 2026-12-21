<template>
  <div class="page ui-workbench">
    <PageHeader :title="&quot;统一审计视图&quot;" :description="&quot;聚合操作日志、应用审计、命令审计、自动化、发布、资源和监控审计。&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel">
      <div class="toolbar">
        <el-input v-model="query.keyword" clearable placeholder="关键字" class="filter" @keyup.enter="loadData" />
        <el-select v-model="query.source" clearable placeholder="来源" class="filter" @change="loadData">
          <el-option label="资源变更" value="resource_change" />
          <el-option label="监控告警" value="monitoring" />
          <el-option label="发布" value="cicd" />
          <el-option label="自动化" value="automation" />
          <el-option label="日志中心" value="log_center" />
          <el-option label="操作日志" value="operation_log" />
          <el-option label="应用审计" value="application_audit" />
          <el-option label="统一命令审计" value="ops_unified" />
          <el-option label="发布历史" value="release_history" />
          <el-option label="监控注释" value="monitor_annotation" />
        </el-select>
        <el-select v-model="query.severity" clearable placeholder="级别" class="filter" @change="loadData">
          <el-option label="info" value="info" />
          <el-option label="warning" value="warning" />
          <el-option label="critical" value="critical" />
        </el-select>
      </div>
      <el-table v-loading="(loading) || pageQueryState.loading" :data="rows" height="620" empty-text="暂无审计记录">
        <el-table-column prop="created_at" label="时间" width="170" />
        <el-table-column prop="source" label="来源" width="110" />
        <el-table-column prop="event_type" label="事件类型" width="110" show-overflow-tooltip />
        <el-table-column prop="severity" label="级别" width="110">
          <template #default="{ row }">
            <el-tag :type="row.severity === 'critical' ? 'danger' : row.severity === 'warning' ? 'warning' : 'info'">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="标题" min-width="180" show-overflow-tooltip />
        <el-table-column prop="summary" label="摘要" min-width="160" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
        <el-table-column prop="actor_id" label="操作者" width="120" />
        <el-table-column label="详情" width="120" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="current = row; visible = true">查看</el-button>
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无审计记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <div class="footer">
        <ListPagination :page="query.page" :page-size="query.page_size" :total="pageQueryState.error ? null : (total)" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { query.page = value; loadData() }" @size-change="value => { query.page_size = value; query.page = 1; loadData() }" />
      </div>
    </section>
    <el-dialog v-model="visible" title="审计详情" width="760px">
      <pre class="json-view">{{ JSON.stringify(current, null, 2) }}</pre>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const rows = ref([])
const total = ref(0)
const visible = ref(false)
const current = ref(null)
const query = reactive({ page: 1, page_size: 20, keyword: '', source: '', severity: '' })

async function loadData() {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {

  loading.value = true
  try {
    const page = await api.listAuditViews({
      ...query,
      keyword: query.keyword || undefined,
      source: query.source || undefined,
      severity: query.severity || undefined,
    })
 if (!_isCurrentQuery()) return;

    rows.value = page?.items || []
    total.value = page?.total || 0
  } finally {
    loading.value = false
  }

  })
}

onMounted(loadData)
</script>

<style scoped>
.page { color: var(--text-secondary); }
.head { display:flex; justify-content:space-between; gap:16px; margin-bottom:16px; }
h2{margin:0;font-size:22px}
p{margin:6px 0 0;color:var(--text-tertiary)}
.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}
.toolbar { display:flex; flex-wrap:wrap; gap:10px; margin-bottom:14px; }
.filter { width: 180px; }
.footer { display:flex; justify-content:flex-end; margin-top:14px; }
.json-view { max-height: 520px; overflow:auto; padding:12px; border-radius:8px; background:var(--bg-container); color:#d7e3f4; font-size:12px; line-height:1.5; }
:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
