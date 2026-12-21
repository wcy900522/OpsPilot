<template>
  <section class="exec-audit-page ui-workbench">
    <PageHeader title="Kubernetes 终端审计" description="Pod Exec 会话、命令、来源地址与执行结果审计" icon="View" accent="var(--color-primary)">
      <template #actions><el-button :loading="loading" @click="load"><el-icon><Refresh /></el-icon>刷新</el-button></template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="audit-warning"><el-icon><WarningFilled /></el-icon><span>命令审计属于敏感数据，仅授予 <code>k8s:exec_audit</code> 的安全管理员可访问。</span></div>
    <ListFilterBar>
      <el-select v-model="clusterId" clearable placeholder="全部授权集群" @change="load">
        <el-option v-for="item in clusters" :key="item.id" :label="item.name" :value="item.id" />
      </el-select>
      <el-input class="list-filter-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索用户、Pod、Namespace、IP" />
      <el-select v-model="status" clearable placeholder="全部状态"><el-option v-for="item in statuses" :key="item" :label="item" :value="item" /></el-select>
      <span>当前 {{ pageQueryState.display(filtered.length,'load') }} 条</span>
    </ListFilterBar>

    <DataTableCard>
      <el-table class="list-data-table" :data="filtered" v-loading="pageQueryState.panel('load').loading" stripe @row-dblclick="openDetail">
        <el-table-column v-bind="listColumns.date" prop="started_at" label="开始时间"><template #default="{ row }">{{ formatTime(row.started_at) }}</template></el-table-column>
        <el-table-column v-bind="listColumns.name" prop="username" label="用户" />
        <el-table-column prop="namespace" label="Namespace" width="150" />
        <el-table-column prop="pod" label="Pod" min-width="230" />
        <el-table-column prop="container" label="Container" width="150" />
        <el-table-column prop="shell" label="Shell" width="100" />
        <el-table-column prop="client_ip" label="来源 IP" width="145" />
        <el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{ row }"><el-tag :type="row.status === 'failed' ? 'danger' : row.status === 'active' ? 'warning' : 'success'" effect="dark">{{ row.status }}</el-tag></template></el-table-column>
        <el-table-column prop="duration_seconds" label="时长" width="90"><template #default="{ row }">{{ row.duration_seconds == null ? '-' : `${row.duration_seconds}s` }}</template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{ row }"><TableActions :actions="[
            { label: '详情', type: 'primary', onClick: () => openDetail(row) },
          ]" /></template></el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </DataTableCard>

    <el-drawer v-model="detailVisible" title="Exec 会话审计详情" size="min(760px, 92vw)" destroy-on-close>
      <el-skeleton v-if="detailLoading" :rows="8" animated />
      <QueryFeedback v-else-if="pageQueryState.panel('openDetail').error" :state="pageQueryState.panel('openDetail')" />
      <template v-else>
        <el-descriptions :column="2" border>
          <el-descriptions-item label="用户">{{ detail?.username }}</el-descriptions-item>
          <el-descriptions-item label="来源 IP">{{ detail?.client_ip || '-' }}</el-descriptions-item>
          <el-descriptions-item label="Namespace">{{ detail?.namespace }}</el-descriptions-item>
          <el-descriptions-item label="Pod">{{ detail?.pod }}</el-descriptions-item>
          <el-descriptions-item label="Container">{{ detail?.container || '-' }}</el-descriptions-item>
          <el-descriptions-item label="Shell">{{ detail?.shell }}</el-descriptions-item>
          <el-descriptions-item label="开始">{{ formatTime(detail?.started_at) }}</el-descriptions-item>
          <el-descriptions-item label="结束">{{ formatTime(detail?.ended_at) }}</el-descriptions-item>
          <el-descriptions-item label="错误" :span="2">{{ detail?.error || '-' }}</el-descriptions-item>
        </el-descriptions>
        <h3 class="command-title">执行命令</h3>
        <div class="command-list">
          <div v-for="(item, index) in detail?.commands || []" :key="index"><time>{{ formatTime(item.executed_at) }}</time><code>{{ item.command }}</code></div>
          <div v-if="!detail?.commands?.length" class="empty-command">该会话没有已提交命令</div>
        </div>
      </template>
    </el-drawer>
  </section>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { Refresh, Search, WarningFilled } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import * as k8sApi from '@/api/kubernetes'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
const pageQueryState = usePageQuery()


const clusters = ref<any[]>([]), sessions = ref<any[]>([]), clusterId = ref<number | null>(null)
const keyword = ref(''), status = ref(''), loading = ref(false), detailVisible = ref(false), detailLoading = ref(false), detail = ref<any>(null)
const statuses = computed(() => [...new Set(sessions.value.map((item) => item.status).filter(Boolean))])
const filtered = computed(() => sessions.value.filter((item) => {
  if (status.value && item.status !== status.value) return false
  const target = `${item.username} ${item.namespace} ${item.pod} ${item.container || ''} ${item.client_ip || ''}`.toLowerCase()
  return !keyword.value || target.includes(keyword.value.toLowerCase())
}))

async function load() {
  return pageQueryState.run("load", async (_isCurrentQuery) => {
sessions.value=[]


  loading.value = true
  try { const data:any = await k8sApi.listExecSessions({ cluster_id: clusterId.value || undefined, limit: 500 });
 if (!_isCurrentQuery()) return;
 sessions.value = data.items || [] } finally { loading.value = false }

  })
}
async function openDetail(row:any) {
 return pageQueryState.run('openDetail',async _isCurrentQuery=>{
detail.value=null

  detailVisible.value = true; detailLoading.value = true; detail.value = null
  try { {const _queriedValue0 = await k8sApi.getExecSession(row.session_id);
 if (!_isCurrentQuery()) return;
 detail.value = _queriedValue0;}
if(!_isCurrentQuery())return;
 } finally { if(_isCurrentQuery())detailLoading.value = false }

 })
}
watch(detailVisible,open=>{if(!open){pageQueryState.clear('openDetail');detail.value=null;detailLoading.value=false}})
function formatTime(value:string) { return value ? new Date(value).toLocaleString() : '-' }
async function loadClusters(){return pageQueryState.run('loadClusters',async current=>{
clusters.value=[]
clusters.value=[];const data:any=await k8sApi.listClusters();if(current())clusters.value=data?.items||[]})}
onMounted(()=>Promise.allSettled([loadClusters(),load()]))
</script>

<style scoped>
.audit-warning { display:flex; align-items:center; gap:10px; margin:16px 0; padding:12px 14px; border:1px solid color-mix(in srgb, var(--color-warning) 28%, transparent); border-radius:var(--radius); background:color-mix(in srgb, var(--color-warning) 7%, transparent); color:var(--color-warning); font-size:12px; }.audit-warning code { color:inherit; }.command-title { margin:24px 0 10px; font-size:15px; }.command-list { overflow:hidden; border:1px solid var(--border-color); border-radius:var(--radius); background:#080c12; }.command-list > div { display:grid; grid-template-columns:180px 1fr; gap:14px; padding:11px 13px; border-bottom:1px solid #1a2532; }.command-list > div:last-child { border-bottom:0; }.command-list time { color:var(--text-tertiary); font:11px var(--font-mono); }.command-list code { color:#b8ee68; font:12px/1.5 var(--font-mono); overflow-wrap:anywhere; }.empty-command { display:block !important; color:var(--text-tertiary); text-align:center; }
</style>
