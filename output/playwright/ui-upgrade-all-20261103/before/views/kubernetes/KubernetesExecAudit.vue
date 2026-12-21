<template>
  <section class="exec-audit-page">
    <PageHeader title="Kubernetes 终端审计" description="Pod Exec 会话、命令、来源地址与执行结果审计" icon="View" accent="#4dcbff">
      <template #actions><el-button :loading="loading" @click="load"><el-icon><Refresh /></el-icon>刷新</el-button></template>
    </PageHeader>

    <div class="audit-warning"><el-icon><WarningFilled /></el-icon><span>命令审计属于敏感数据，仅授予 <code>k8s:exec_audit</code> 的安全管理员可访问。</span></div>
    <div class="filters">
      <el-select v-model="clusterId" clearable placeholder="全部授权集群" @change="load">
        <el-option v-for="item in clusters" :key="item.id" :label="item.name" :value="item.id" />
      </el-select>
      <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索用户、Pod、Namespace、IP" />
      <el-select v-model="status" clearable placeholder="全部状态"><el-option v-for="item in statuses" :key="item" :label="item" :value="item" /></el-select>
      <span>当前 {{ filtered.length }} 条</span>
    </div>

    <div class="table-shell">
      <el-table :data="filtered" v-loading="loading" stripe @row-dblclick="openDetail">
        <el-table-column prop="started_at" label="开始时间" width="190"><template #default="{ row }">{{ formatTime(row.started_at) }}</template></el-table-column>
        <el-table-column prop="username" label="用户" width="120" />
        <el-table-column prop="namespace" label="Namespace" width="150" />
        <el-table-column prop="pod" label="Pod" min-width="230" />
        <el-table-column prop="container" label="Container" width="150" />
        <el-table-column prop="shell" label="Shell" width="100" />
        <el-table-column prop="client_ip" label="来源 IP" width="145" />
        <el-table-column prop="status" label="状态" width="105"><template #default="{ row }"><el-tag :type="row.status === 'failed' ? 'danger' : row.status === 'active' ? 'warning' : 'success'" effect="dark">{{ row.status }}</el-tag></template></el-table-column>
        <el-table-column prop="duration_seconds" label="时长" width="90"><template #default="{ row }">{{ row.duration_seconds == null ? '-' : `${row.duration_seconds}s` }}</template></el-table-column>
        <el-table-column label="操作" width="90" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openDetail(row)">详情</el-button></template></el-table-column>
      </el-table>
    </div>

    <el-drawer v-model="detailVisible" title="Exec 会话审计详情" size="min(760px, 92vw)" destroy-on-close>
      <el-skeleton v-if="detailLoading" :rows="8" animated />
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
import { computed, onMounted, ref } from 'vue'
import { Refresh, Search, WarningFilled } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import * as k8sApi from '@/api/kubernetes'

const clusters = ref<any[]>([]), sessions = ref<any[]>([]), clusterId = ref<number | null>(null)
const keyword = ref(''), status = ref(''), loading = ref(false), detailVisible = ref(false), detailLoading = ref(false), detail = ref<any>(null)
const statuses = computed(() => [...new Set(sessions.value.map((item) => item.status).filter(Boolean))])
const filtered = computed(() => sessions.value.filter((item) => {
  if (status.value && item.status !== status.value) return false
  const target = `${item.username} ${item.namespace} ${item.pod} ${item.container || ''} ${item.client_ip || ''}`.toLowerCase()
  return !keyword.value || target.includes(keyword.value.toLowerCase())
}))

async function load() {
  loading.value = true
  try { const data:any = await k8sApi.listExecSessions({ cluster_id: clusterId.value || undefined, limit: 500 }); sessions.value = data.items || [] } finally { loading.value = false }
}
async function openDetail(row:any) {
  detailVisible.value = true; detailLoading.value = true; detail.value = null
  try { detail.value = await k8sApi.getExecSession(row.session_id) } finally { detailLoading.value = false }
}
function formatTime(value:string) { return value ? new Date(value).toLocaleString() : '-' }
onMounted(async () => { const data:any = await k8sApi.listClusters(); clusters.value = data?.items || []; await load() })
</script>

<style scoped>
.audit-warning { display:flex; align-items:center; gap:10px; margin:16px 0; padding:12px 14px; border:1px solid color-mix(in srgb, var(--color-warning) 28%, transparent); border-radius:var(--radius); background:color-mix(in srgb, var(--color-warning) 7%, transparent); color:var(--color-warning); font-size:12px; }.audit-warning code { color:inherit; }
.filters { display:flex; align-items:center; gap:10px; margin-bottom:14px; }.filters .el-select { width:210px; }.filters .el-input { width:300px; }.filters > span { margin-left:auto; color:var(--text-tertiary); font-size:12px; }
.table-shell { overflow:hidden; border:1px solid var(--border-color); border-radius:var(--radius-card); background:var(--bg-container); box-shadow:var(--shadow-panel); }.command-title { margin:24px 0 10px; font-size:15px; }.command-list { overflow:hidden; border:1px solid var(--border-color); border-radius:var(--radius); background:#080c12; }.command-list > div { display:grid; grid-template-columns:180px 1fr; gap:14px; padding:11px 13px; border-bottom:1px solid #1a2532; }.command-list > div:last-child { border-bottom:0; }.command-list time { color:var(--text-tertiary); font:11px var(--font-mono); }.command-list code { color:#b8ee68; font:12px/1.5 var(--font-mono); overflow-wrap:anywhere; }.empty-command { display:block !important; color:var(--text-tertiary); text-align:center; }
</style>
