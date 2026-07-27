<template>
  <section class="discovery-page">
    <PageHeader title="资源发现与同步" description="定期核对实时资源规模并保留发现记录，不缓存 Kubernetes 对象" icon="RefreshRight" accent="#4dcbff">
      <template #actions>
        <el-select v-model="clusterId" class="cluster-select" placeholder="选择集群" @change="loadRuns">
          <el-option v-for="cluster in clusters" :key="cluster.id" :label="cluster.name" :value="cluster.id" />
        </el-select>
        <el-button type="primary" :loading="running" :disabled="!canSync" @click="runNow">
          <el-icon><Refresh /></el-icon>立即发现
        </el-button>
      </template>
    </PageHeader>

    <div class="sync-note">
      <el-icon><InfoFilled /></el-icon>
      <div><strong>实时资源浏览不依赖同步</strong><span>发现任务仅保存 UID、ResourceVersion 和变更审计元数据，不缓存 Kubernetes 对象内容。</span></div>
    </div>

    <div class="summary-row">
      <div><span>最近状态</span><strong :class="latest?.status">{{ latest?.status || '—' }}</strong></div>
      <div><span>发现资源</span><strong class="mono">{{ latest?.resource_total ?? '—' }}</strong></div>
      <div><span>新增 / 更新</span><strong class="mono success-text">{{ latest ? `${latest.added} / ${latest.updated}` : '—' }}</strong></div>
      <div><span>删除 / 失败</span><strong class="mono" :class="{ danger: latest?.removed || latest?.failed }">{{ latest ? `${latest.removed} / ${latest.failed}` : '—' }}</strong></div>
      <div><span>耗时</span><strong class="mono">{{ latest?.duration_ms != null ? `${latest.duration_ms} ms` : '—' }}</strong></div>
    </div>

    <div class="history-shell">
      <header><div><span>DISCOVERY HISTORY</span><h3>发现记录</h3></div><el-button text :loading="loading" @click="loadRuns">刷新</el-button></header>
      <el-table :data="runs" v-loading="loading" stripe>
        <el-table-column prop="started_at" label="开始时间" width="190"><template #default="{ row }">{{ formatTime(row.started_at) }}</template></el-table-column>
        <el-table-column prop="trigger" label="触发方式" width="110" />
        <el-table-column prop="status" label="状态" width="110"><template #default="{ row }"><el-tag :type="statusType(row.status)" effect="dark">{{ row.status }}</el-tag></template></el-table-column>
        <el-table-column prop="duration_ms" label="耗时" width="120"><template #default="{ row }"><span class="mono">{{ row.duration_ms }} ms</span></template></el-table-column>
        <el-table-column prop="resource_total" label="资源数量" width="110" />
        <el-table-column label="变更" width="180"><template #default="{ row }"><span class="change-counts">+{{ row.added }} · ~{{ row.updated }} · -{{ row.removed }}</span></template></el-table-column>
        <el-table-column label="类型分布" min-width="340"><template #default="{ row }"><span class="distribution">{{ distribution(row.resource_counts) }}</span></template></el-table-column>
        <el-table-column label="失败" width="90"><template #default="{ row }"><span :class="{ danger: Object.keys(row.errors || {}).length }">{{ Object.keys(row.errors || {}).length }}</span></template></el-table-column>
        <el-table-column label="操作" width="90" fixed="right"><template #default="{ row }"><el-button text type="primary" @click="openDetail(row)">明细</el-button></template></el-table-column>
      </el-table>
    </div>

    <el-drawer v-model="detailVisible" size="82%" :destroy-on-close="true">
      <template #header><div class="drawer-title"><div><span>DISCOVERY RUN #{{ selectedRun?.id }}</span><h3>资源发现诊断明细</h3></div><el-tag :type="statusType(selectedRun?.status)" effect="dark">{{ selectedRun?.status }}</el-tag></div></template>

      <h4 class="detail-heading">资源类型结果</h4>
      <el-table :data="resourceResults" stripe max-height="390">
        <el-table-column prop="resource_key" label="资源类型" min-width="160" fixed />
        <el-table-column prop="status" label="状态" width="115"><template #default="{ row }"><el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag></template></el-table-column>
        <el-table-column prop="resource_count" label="数量" width="85" />
        <el-table-column prop="added" label="新增" width="75" />
        <el-table-column prop="updated" label="更新" width="75" />
        <el-table-column prop="removed" label="删除" width="75" />
        <el-table-column prop="unchanged" label="未变" width="75" />
        <el-table-column prop="api_latency_ms" label="API 延迟" width="110"><template #default="{ row }">{{ row.api_latency_ms }} ms</template></el-table-column>
        <el-table-column prop="pages" label="分页" width="70" />
        <el-table-column prop="error_category" label="诊断分类" width="170" />
        <el-table-column prop="error_message" label="诊断信息" min-width="240" show-overflow-tooltip />
      </el-table>

      <div class="change-toolbar">
        <h4>变更记录</h4>
        <el-select v-model="changeResource" placeholder="全部资源类型" clearable filterable @change="resetChanges"><el-option v-for="item in resourceResults" :key="item.resource_key" :label="item.resource_key" :value="item.resource_key" /></el-select>
        <el-select v-model="changeType" placeholder="全部变更" clearable @change="resetChanges"><el-option v-for="item in ['added','updated','removed','failed','unsupported']" :key="item" :label="item" :value="item" /></el-select>
      </div>
      <el-table :data="changes" v-loading="changesLoading" stripe max-height="410">
        <el-table-column prop="change_type" label="类型" width="115"><template #default="{ row }"><el-tag :type="changeTag(row.change_type)" size="small">{{ row.change_type }}</el-tag></template></el-table-column>
        <el-table-column prop="resource_key" label="资源类型" width="160" />
        <el-table-column prop="namespace" label="Namespace" width="150" />
        <el-table-column prop="name" label="名称" min-width="220" />
        <el-table-column prop="previous_resource_version" label="原版本" width="130" />
        <el-table-column prop="current_resource_version" label="当前版本" width="130" />
        <el-table-column prop="error_category" label="错误分类" width="170" />
        <el-table-column prop="error_message" label="错误信息" min-width="220" show-overflow-tooltip />
      </el-table>
      <el-pagination class="change-pagination" v-model:current-page="changePage" v-model:page-size="changePageSize" :total="changeTotal" layout="total, sizes, prev, pager, next" :page-sizes="[50,100,200,500]" @change="loadChanges" />
    </el-drawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { InfoFilled, Refresh } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import * as k8sApi from '@/api/kubernetes'

const auth = useAuthStore()
const clusters = ref<any[]>([])
const clusterId = ref<number | null>(null)
const runs = ref<any[]>([])
const loading = ref(false)
const running = ref(false)
const detailVisible = ref(false)
const selectedRun = ref<any>(null)
const changes = ref<any[]>([])
const changesLoading = ref(false)
const changeResource = ref('')
const changeType = ref('')
const changePage = ref(1)
const changePageSize = ref(100)
const changeTotal = ref(0)
const latest = computed(() => runs.value[0])
const resourceResults = computed(() => Object.values(selectedRun.value?.resource_statuses || {}))
const canSync = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:sync'))

async function loadRuns() {
  if (!clusterId.value) return
  loading.value = true
  try {
    const data:any = await k8sApi.listDiscoveryRuns(clusterId.value)
    runs.value = data.items || []
  } finally { loading.value = false }
}

async function runNow() {
  if (!clusterId.value) return
  running.value = true
  try {
    const run:any = await k8sApi.runDiscovery(clusterId.value)
    ElMessage.success(`资源发现完成，共识别 ${run.resource_total} 个资源`)
    await loadRuns()
  } finally { running.value = false }
}

function formatTime(value:string) { return value ? new Date(value).toLocaleString() : '-' }
function statusType(status:string) { return status === 'succeeded' ? 'success' : status === 'partial' ? 'warning' : status === 'failed' ? 'danger' : 'info' }
function distribution(value:any) { return Object.entries(value || {}).filter(([, count]) => count != null).map(([key, count]) => `${key} ${count}`).join(' · ') || '-' }
function changeTag(value:string) { return value === 'added' ? 'success' : value === 'updated' ? 'warning' : ['removed','failed'].includes(value) ? 'danger' : 'info' }

async function openDetail(run:any) {
  selectedRun.value = run
  detailVisible.value = true
  changeResource.value = ''
  changeType.value = ''
  changePage.value = 1
  await loadChanges()
}

async function loadChanges() {
  if (!clusterId.value || !selectedRun.value) return
  changesLoading.value = true
  try {
    const data:any = await k8sApi.listDiscoveryChanges(clusterId.value, selectedRun.value.id, {
      resource_key: changeResource.value || undefined,
      change_type: changeType.value || undefined,
      limit: changePageSize.value,
      offset: (changePage.value - 1) * changePageSize.value,
    })
    changes.value = data.items || []
    changeTotal.value = data.total || 0
  } finally { changesLoading.value = false }
}

function resetChanges() { changePage.value = 1; loadChanges() }

onMounted(async () => {
  const data:any = await k8sApi.listClusters()
  clusters.value = (data?.items || []).filter((item:any) => item.access_scope?.all_namespaces !== false)
  clusterId.value = clusters.value[0]?.id || null
  await loadRuns()
})
</script>

<style scoped>
.cluster-select { width: 220px; }.sync-note { display: flex; align-items: center; gap: 13px; margin: 16px 0; padding: 14px 16px; border: 1px solid var(--accent-border); border-radius: var(--radius-card); background: var(--color-primary-soft); color: var(--color-primary-light); }.sync-note > div { display: flex; flex-direction: column; gap: 3px; }.sync-note span { color: var(--text-secondary); font-size: 12px; }
.summary-row { display: grid; grid-template-columns: repeat(5, 1fr); margin-bottom: 16px; border: 1px solid var(--border-color); background: var(--divider); gap: 1px; }.summary-row > div { padding: 17px 18px; background: var(--bg-container); }.summary-row span { display: block; margin-bottom: 8px; color: var(--text-tertiary); font-size: 11px; }.summary-row strong { color: var(--text-primary); font-size: 19px; text-transform: capitalize; }.summary-row strong.succeeded, .success-text { color: var(--color-success); }.summary-row strong.partial { color: var(--color-warning); }.summary-row strong.failed, .danger { color: var(--color-danger); }
.history-shell { overflow: hidden; border: 1px solid var(--border-color); border-radius: var(--radius-card); background: var(--bg-container); box-shadow: var(--shadow-panel); }.history-shell > header { display: flex; align-items: center; justify-content: space-between; padding: 15px 17px; border-bottom: 1px solid var(--divider); }.history-shell header span { color: var(--color-primary); font: 600 10px var(--font-mono); letter-spacing: .12em; }.history-shell h3 { margin: 3px 0 0; font-size: 15px; }.distribution { color: var(--text-secondary); font: 11px/1.5 var(--font-mono); }
.change-counts { color:var(--text-secondary); font:11px var(--font-mono); }.drawer-title { display:flex; align-items:center; justify-content:space-between; width:100%; padding-right:16px; }.drawer-title span { color:var(--color-primary); font:600 10px var(--font-mono); letter-spacing:.12em; }.drawer-title h3 { margin:4px 0 0; font-size:18px; }.detail-heading,.change-toolbar h4 { margin:0; font-size:14px; }.detail-heading { margin-bottom:10px; }.change-toolbar { display:flex; align-items:center; gap:10px; margin:24px 0 10px; }.change-toolbar h4 { flex:1; }.change-toolbar .el-select { width:180px; }.change-pagination { justify-content:flex-end; margin-top:14px; }
@media (max-width: 800px) { .summary-row { grid-template-columns: repeat(2, 1fr); } }
</style>
