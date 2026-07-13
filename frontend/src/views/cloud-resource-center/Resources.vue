<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>{{ title }}</h2>
        <p>资源来自 CMDB 云同步结果，生命周期操作通过云厂商 OpenAPI 执行并写入审计。</p>
      </div>
      <div class="head-actions">
        <el-button :icon="Search" @click="scanDrift">漂移检查</el-button>
        <el-button :icon="Refresh" type="primary" @click="loadData">刷新</el-button>
      </div>
    </div>

    <section class="panel">
      <div class="toolbar">
        <el-input v-model="query.keyword" clearable placeholder="搜索名称 / 实例ID / IP" class="search" @keyup.enter="loadData" />
        <el-select v-model="query.cloud_type" clearable placeholder="云厂商" class="filter">
          <el-option label="阿里云" value="aliyun" />
          <el-option label="腾讯云" value="tencent" />
        </el-select>
        <el-input v-model="query.region" clearable placeholder="Region" class="filter" @keyup.enter="loadData" />
        <el-input v-model="query.status" clearable placeholder="状态" class="filter" @keyup.enter="loadData" />
        <el-button :icon="Search" @click="loadData">查询</el-button>
      </div>

      <el-table
        v-loading="loading"
        :data="rows"
        height="560"
        empty-text="暂无真实云资源数据，请先在 CMDB 云账号完成同步"
        @selection-change="selected = $event"
      >
        <el-table-column type="selection" width="44" />
        <el-table-column prop="instance_name" label="名称" min-width="180" show-overflow-tooltip />
        <el-table-column prop="instance_id" label="实例ID" width="160" show-overflow-tooltip />
        <el-table-column prop="cloud_type" label="云厂商" width="110" />
        <el-table-column prop="resource_type" label="类型" width="110" />
        <el-table-column prop="region" label="Region" width="110" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ row.status || 'Unknown' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="secondaryColumn.label" width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ secondaryValue(row) }}</template>
        </el-table-column>
        <el-table-column :label="extraColumn.label" width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ extraValue(row) }}</template>
        </el-table-column>
        <el-table-column prop="sync_time" label="同步时间" width="170" />
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <ResourceActionDropdown
              :resource="row"
              @detail="openDetail"
              @start="(r) => runAction(r, 'start')"
              @stop="(r) => runAction(r, 'stop')"
              @restart="(r) => runAction(r, 'restart')"
              @reconcile="reconcile"
              @ssh="openTerminal"
              @rdp="openTerminal"
              @tags="openTags"
            />
          </template>
        </el-table-column>
      </el-table>

      <div class="footer">
        <div class="batch-actions">
          <el-button :disabled="!selected.length" @click="runBatch('start')">批量启动</el-button>
          <el-button :disabled="!selected.length" @click="runBatch('stop')">批量停止</el-button>
          <el-button :disabled="!selected.length" @click="runBatch('restart')">批量重启</el-button>
        </div>
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          background
          layout="total, sizes, prev, pager, next"
          :total="total"
          @current-change="loadData"
          @size-change="loadData"
        />
      </div>
    </section>

    <el-drawer v-model="detailVisible" size="50%" title="资源详情">
      <el-descriptions v-if="detail" :column="2" border>
        <el-descriptions-item label="名称">{{ detail.instance_name || '-' }}</el-descriptions-item>
        <el-descriptions-item label="实例ID">{{ detail.instance_id }}</el-descriptions-item>
        <el-descriptions-item label="云厂商">{{ detail.cloud_type }}</el-descriptions-item>
        <el-descriptions-item label="类型">{{ detail.resource_type }}</el-descriptions-item>
        <el-descriptions-item label="Region">{{ detail.region || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Zone">{{ detail.zone || '-' }}</el-descriptions-item>
        <el-descriptions-item label="内网IP">{{ detail.private_ip || '-' }}</el-descriptions-item>
        <el-descriptions-item label="公网IP">{{ detail.public_ip || '-' }}</el-descriptions-item>
      </el-descriptions>
      <pre class="json-view">{{ JSON.stringify(detail?.raw_data || {}, null, 2) }}</pre>
    </el-drawer>

    <el-drawer v-model="driftVisible" size="52%" title="资源漂移检查">
      <div class="drift-summary" v-if="drift">
        <el-tag type="info">扫描 {{ drift.scanned }}</el-tag>
        <el-tag type="danger">漂移 {{ drift.drifted }}</el-tag>
        <el-tag type="success">一致 {{ drift.matched }}</el-tag>
      </div>
      <el-table :data="drift?.items || []" empty-text="暂无漂移结果">
        <el-table-column prop="instance_id" label="实例ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="resource_type" label="类型" width="110" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'drifted' ? 'danger' : 'success'">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="drift_count" label="差异" width="100" />
        <el-table-column label="详情" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">
            <code>{{ JSON.stringify(row.details || {}) }}</code>
          </template>
        </el-table-column>
      </el-table>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'
import ResourceActionDropdown from '@/components/ResourceActionDropdown.vue'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const rows = ref([])
const total = ref(0)
const selected = ref([])
const detail = ref(null)
const detailVisible = ref(false)
const drift = ref(null)
const driftVisible = ref(false)

const title = computed(() => route.meta.title || '云资源')
const fixedType = computed(() => route.meta.resourceType || '')

const secondaryColumn = computed(() => {
  if (fixedType.value === 'DISK') return { label: '挂载实例' }
  if (fixedType.value === 'SNAPSHOT') return { label: '源云盘' }
  if (fixedType.value === 'IMAGE') return { label: '系统/平台' }
  return { label: '内网IP' }
})
const extraColumn = computed(() => {
  if (fixedType.value === 'DISK') return { label: '容量/类型' }
  if (fixedType.value === 'SNAPSHOT') return { label: '进度/容量' }
  if (fixedType.value === 'IMAGE') return { label: '镜像类型' }
  return { label: '公网IP' }
})

const query = reactive({
  page: 1,
  page_size: 20,
  keyword: '',
  cloud_type: '',
  region: '',
  status: '',
})

function statusType(status) {
  const value = String(status || '').toLowerCase()
  if (value.includes('run') || value.includes('available')) return 'success'
  if (value.includes('stop')) return 'info'
  if (value.includes('error') || value.includes('fail')) return 'danger'
  return 'warning'
}

function buildQuery() {
  return {
    ...query,
    resource_type: fixedType.value || undefined,
    keyword: query.keyword || undefined,
    cloud_type: query.cloud_type || undefined,
    region: query.region || undefined,
    status: query.status || undefined,
  }
}

function secondaryValue(row) {
  if (['DISK', 'SNAPSHOT', 'IMAGE'].includes(row.resource_type)) {
    return row.private_ip || '-'
  }
  return row.private_ip || '-'
}

function extraValue(row) {
  const raw = row.resource_summary || {}
  if (row.resource_type === 'DISK') {
    const size = raw.size_gb
    const type = raw.category
    return [size ? `${size}GB` : '', type || ''].filter(Boolean).join(' / ') || '-'
  }
  if (row.resource_type === 'SNAPSHOT') {
    const progress = raw.progress
    const size = raw.size_gb
    return [progress ? `${progress}` : '', size ? `${size}GB` : ''].filter(Boolean).join(' / ') || '-'
  }
  if (row.resource_type === 'IMAGE') {
    return raw.image_type || raw.architecture || '-'
  }
  return row.public_ip || '-'
}

async function loadData() {
  loading.value = true
  try {
    const page = await api.listResources(buildQuery())
    rows.value = page?.items || []
    total.value = page?.total || 0
  } finally {
    loading.value = false
  }
}

async function openDetail(row) {
  detail.value = await api.getResource(row.id)
  detailVisible.value = true
}

async function scanDrift() {
  drift.value = await api.listDrift({
    page: 1,
    page_size: 100,
    cloud_type: query.cloud_type || undefined,
    resource_type: fixedType.value || undefined,
  })
  driftVisible.value = true
}

async function reconcile(row) {
  const result = await api.reconcileResource(row.id)
  ElMessage[result.status === 'drifted' ? 'warning' : 'success'](`对账完成：${result.drift_count} 项差异`)
}

const ACTION_LABELS = { start: '启动', stop: '停止', restart: '重启' }

async function runAction(row, action) {
  const label = ACTION_LABELS[action] || action
  await ElMessageBox.confirm(
    `确认${label}实例 ${row.instance_name || row.instance_id}？操作将异步提交至任务中心执行。`,
    `${label}确认`,
    { type: 'warning', confirmButtonText: `确认${label}`, cancelButtonText: '取消' },
  )
  const task = await api.lifecycle(row.id, { action })
  ElMessage.success(`任务已提交：${task.task_no}（状态：${task.status}）`)
  loadData()
}

// SSH / RDP：跳转运维终端页，带上实例检索信息
function openTerminal(row) {
  router.push({
    name: 'OpsSshTerminal',
    query: { instance_id: row.instance_id, keyword: row.instance_name || row.instance_id },
  })
}

// 管理标签：跳转标签管理页并按实例检索
function openTags(row) {
  router.push({ name: 'CloudTags', query: { keyword: row.instance_name || row.instance_id } })
}

async function runBatch(action) {
  const ecsRows = selected.value.filter((row) => row.resource_type === 'ECS')
  if (!ecsRows.length) {
    ElMessage.warning('当前选择中没有可执行生命周期操作的 ECS/CVM 资源')
    return
  }
  await ElMessageBox.confirm(`确认对 ${ecsRows.length} 台 ECS/CVM 执行 ${action}？`, '批量操作', { type: 'warning' })
  const tasks = await api.batchLifecycle({ action, resource_ids: ecsRows.map((row) => row.id) })
  ElMessage.success(`已创建 ${tasks.length} 个任务`)
  loadData()
}

watch(() => route.fullPath, () => {
  query.page = 1
  loadData()
})

onMounted(loadData)
</script>

<style scoped>
.cloud-page { display: flex; flex-direction: column; gap: 16px; }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.head-actions { display: flex; flex-wrap: wrap; gap: 10px; justify-content: flex-end; }
.page-head h2 { margin: 0 0 6px; color: #f8fafc; font-size: 22px; }
.page-head p { margin: 0; color: #8ea4bf; }
.panel { border: 1px solid rgba(148, 163, 184, .18); border-radius: 8px; background: #101827; padding: 16px; }
.toolbar { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }
.search { width: 280px; }
.filter { width: 160px; }
.footer { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-top: 14px; }
.batch-actions { display: flex; gap: 8px; }
.json-view { margin-top: 16px; max-height: 420px; overflow: auto; padding: 12px; border-radius: 8px; background: #0b1220; color: #d7e3f4; font-size: 12px; line-height: 1.5; }
.drift-summary { display: flex; gap: 10px; margin-bottom: 14px; }
code { color: #bae6fd; white-space: nowrap; }
</style>
