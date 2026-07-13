<template>
  <div class="page-container">

    <!-- ── 页面标题 ── -->
    <PageHeader
      title="同步日志"
      description="查看所有云账号的资源同步记录与执行状态"
      icon="Refresh"
      accent="#21d4a8"
    />

    <!-- ── 统计栏 ── -->
    <div class="sync-stats-bar">
      <div class="ssb-item">
        <span class="ssb-value">{{ total }}</span>
        <span class="ssb-label text-muted">总记录数</span>
      </div>
      <div class="ssb-divider"></div>
      <div class="ssb-item">
        <span class="ssb-value text-success">{{ pageStats.success }}</span>
        <span class="ssb-label text-muted">成功</span>
      </div>
      <div class="ssb-divider"></div>
      <div class="ssb-item">
        <span class="ssb-value text-warning">{{ pageStats.partial }}</span>
        <span class="ssb-label text-muted">部分成功</span>
      </div>
      <div class="ssb-divider"></div>
      <div class="ssb-item">
        <span class="ssb-value text-danger">{{ pageStats.failed }}</span>
        <span class="ssb-label text-muted">失败</span>
      </div>
      <div class="ssb-divider"></div>
      <div class="ssb-item">
        <span class="ssb-value text-neon">{{ pageStats.rate }}</span>
        <span class="ssb-label text-muted">成功率</span>
      </div>
      <div class="grow"></div>
      <!-- 筛选 -->
      <el-select
        v-model="accountId"
        placeholder="按云账号筛选"
        clearable
        filterable
        style="width: 200px"
        @change="applyFilter"
      >
        <el-option v-for="a in accounts" :key="a.id" :label="a.name" :value="a.id" />
      </el-select>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <!-- ── 同步任务表格 ── -->
    <el-card shadow="never">
      <el-table v-loading="loading" :data="rows" stripe :max-height="600">
        <el-table-column prop="id" label="#" width="80" />
        <el-table-column label="云账号" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.account_name || `账号#${row.account_id}` }}</template>
        </el-table-column>
        <el-table-column label="云厂商" width="110">
          <template #default="{ row }">
            <el-tag v-if="row.cloud_type" :type="CLOUD_TAG_TYPE[row.cloud_type] || 'info'" effect="light" size="small">
              {{ cloudLabel(row.cloud_type) }}
            </el-tag>
            <span v-else class="text-muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="触发方式" width="110">
          <template #default="{ row }">
            <el-tag size="small" effect="plain" :type="row.trigger_type === 'auto' ? 'info' : 'primary'">
              {{ syncTriggerLabel(row.trigger_type) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status" :label="syncStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column label="资源数" width="100" align="right">
          <template #default="{ row }">
            <span class="text-neon fw-bold">{{ row.resource_count ?? 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column label="成功 / 失败" width="110" align="center">
          <template #default="{ row }">
            <span class="text-success">{{ row.success_count }}</span>
            <span class="text-muted"> / </span>
            <span :class="row.failed_count ? 'text-danger' : 'text-muted'">{{ row.failed_count }}</span>
          </template>
        </el-table-column>
        <el-table-column label="开始时间" width="170">
          <template #default="{ row }">{{ formatTime(row.start_time) }}</template>
        </el-table-column>
        <el-table-column label="耗时" width="100">
          <template #default="{ row }">
            <span class="text-muted">{{ formatDuration(row.start_time, row.end_time) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="错误信息" min-width="160">
          <template #default="{ row }">
            <el-tooltip v-if="row.error_message" :content="row.error_message" placement="top" :show-after="300">
              <div class="error-cell">
                <el-icon class="error-icon"><WarnTriangleFilled /></el-icon>
                <span class="error-msg">{{ row.error_message }}</span>
              </div>
            </el-tooltip>
            <span v-else class="text-muted">—</span>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无同步记录" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="load"
          @size-change="onSizeChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, shallowRef } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import * as syncTasksApi from '@/api/syncTasks'
import * as accountsApi from '@/api/accounts'
import {
  CLOUD_TAG_TYPE,
  cloudLabel,
  syncStatusLabel,
  syncTriggerLabel,
} from '@/constants'
import { formatDuration, formatTime } from '@/utils/format'
import StatusTag from '@/components/common/StatusTag.vue'
import PageHeader from '@/components/common/PageHeader.vue'

const loading = ref(false)
const rows = shallowRef([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const accountId = ref(null)
const accounts = shallowRef([])

// 当前页统计
const pageStats = computed(() => {
  const data = rows.value
  const success = data.filter((r) => r.status === 'success').length
  const partial = data.filter((r) => r.status === 'partial').length
  const failed  = data.filter((r) => r.status === 'failed').length
  const done = success + partial + failed
  const rate = done > 0 ? Math.round(((success + partial) / done) * 100) + '%' : '—'
  return { success, partial, failed, rate }
})

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize.value }
    if (accountId.value != null) params.account_id = accountId.value
    const data = await syncTasksApi.listSyncTasks(params)
    rows.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }
}

function applyFilter() {
  page.value = 1
  load()
}

function onSizeChange() {
  page.value = 1
  load()
}

async function init() {
  accounts.value = (await accountsApi.listAccounts()) || []
  await load()
}

onMounted(init)
</script>

<style scoped>
/* 统计栏 */
.sync-stats-bar {
  display: flex;
  align-items: center;
  gap: 0;
  background: var(--panel);
  border: 1px solid var(--panel-border);
  border-radius: var(--radius-lg);
  padding: 12px 18px;
  margin-bottom: 14px;
  backdrop-filter: blur(14px);
  flex-wrap: wrap;
  gap: 8px;
}
.ssb-item {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 0 14px;
}
.ssb-item:first-child { padding-left: 0; }
.ssb-value {
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--txt-strong);
}
.ssb-label { font-size: 12px; }
.ssb-divider {
  width: 1px;
  height: 22px;
  background: var(--panel-border);
  flex-shrink: 0;
}

/* 语义色工具类 */
.text-success { color: var(--color-success); }
.text-warning { color: var(--color-warning); }
.text-danger  { color: var(--color-danger); }
.fw-bold { font-weight: 700; }

/* 表格 */
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}

/* 错误单元格 */
.error-cell {
  display: flex;
  align-items: center;
  gap: 5px;
  cursor: help;
}
.error-icon {
  color: var(--color-danger);
  flex-shrink: 0;
  font-size: 14px;
}
.error-msg {
  color: var(--color-danger);
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}
</style>
