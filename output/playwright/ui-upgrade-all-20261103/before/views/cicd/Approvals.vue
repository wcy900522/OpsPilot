<template>
  <div class="page-container cicd-page">
    <PageHeader title="发布审批" icon="CircleCheckFilled" accent="#35c98b">
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="loadApprovals">刷新</el-button>
      </template>
    </PageHeader>

    <div class="search-panel">
      <el-select v-model="query.status" placeholder="审批状态" clearable class="search-select-xs" @change="applyFilters">
        <el-option label="待审批" value="pending" />
        <el-option label="已批准" value="approved" />
        <el-option label="已拒绝" value="rejected" />
      </el-select>
      <el-input v-model="query.keyword" placeholder="应用 / 版本 / 流水线" clearable class="search-keyword" @keyup.enter="applyFilters" />
      <el-button @click="applyFilters">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
    </div>

    <div class="table-panel">
      <el-table :data="approvals" stripe v-loading="loading">
        <el-table-column label="发布" min-width="190">
          <template #default="{ row }">
            <div class="strong">{{ row.version || row.build_number || `#${row.id}` }}</div>
            <div class="muted">{{ row.application_name || row.application_id }} / {{ row.environment_name || row.environment_id }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="pipeline_name" label="流水线" min-width="160" />
        <el-table-column label="发布状态" width="110">
          <template #default="{ row }"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="审批状态" width="110">
          <template #default="{ row }"><StatusTag :status="row.approval_status" /></template>
        </el-table-column>
        <el-table-column prop="creator_name" label="申请人" width="120" />
        <el-table-column prop="created_at" label="申请时间" width="180" />
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
      <div class="pager">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          :page-sizes="[10, 20, 50]"
          :total="total"
          layout="total, sizes, prev, pager, next"
          @change="loadApprovals"
        />
      </div>
    </div>

    <el-drawer v-model="detailVisible" title="审批详情" size="640px">
      <template v-if="detail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="应用">{{ detail.application_name || detail.application_id }}</el-descriptions-item>
          <el-descriptions-item label="环境">{{ detail.environment_name || detail.environment_id }}</el-descriptions-item>
          <el-descriptions-item label="版本">{{ detail.version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="审批"><StatusTag :status="detail.approval_status" /></el-descriptions-item>
        </el-descriptions>
        <div class="history-title">审批流</div>
        <el-timeline v-if="detail.approval_flow?.steps?.length">
          <el-timeline-item v-for="step in detail.approval_flow.steps" :key="step.index" :timestamp="step.decided_at || step.index">
            <div class="strong">{{ step.index }}. {{ step.name }}</div>
            <div class="muted">{{ step.role || '-' }} / {{ step.approver || '-' }}</div>
            <div class="muted">{{ step.status }} {{ step.comment ? `- ${step.comment}` : '' }}</div>
          </el-timeline-item>
        </el-timeline>
        <el-empty v-else description="暂无审批步骤配置" />
        <div class="history-title">操作历史</div>
        <el-timeline>
          <el-timeline-item v-for="item in detail.history" :key="item.id" :timestamp="item.created_at">
            <div class="strong">{{ item.action }} / {{ item.status || '-' }}</div>
            <div class="muted">{{ item.message || '-' }}</div>
          </el-timeline-item>
        </el-timeline>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, View, Check, Close } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as cicdApi from '@/api/cicd'

const loading = ref(false)
const approvals = ref([])
const total = ref(0)
const detailVisible = ref(false)
const detail = ref(null)

const query = reactive({
  page: 1,
  page_size: 20,
  status: 'pending',
  keyword: '',
})

const cleanPayload = (payload) => Object.fromEntries(Object.entries(payload).filter(([, value]) => value !== '' && value !== null && value !== undefined))

const loadApprovals = async () => {
  loading.value = true
  try {
    const data = await cicdApi.listApprovals(cleanPayload({ ...query }))
    approvals.value = data.items || []
    total.value = data.total || 0
  } finally {
    loading.value = false
  }
}

const applyFilters = () => {
  query.page = 1
  loadApprovals()
}

const resetFilters = () => {
  query.status = 'pending'
  query.keyword = ''
  query.page = 1
  loadApprovals()
}

const approve = async (release) => {
  await cicdApi.approveRelease(release.id)
  ElMessage.success('审批已通过')
  await loadApprovals()
}

const reject = async (release) => {
  const result = await ElMessageBox.prompt('请输入拒绝原因', '拒绝审批', {
    confirmButtonText: '拒绝',
    cancelButtonText: '取消',
    inputType: 'textarea',
  }).catch(() => null)
  if (!result) return
  await cicdApi.rejectRelease(release.id, { message: result.value })
  ElMessage.success('审批已拒绝')
  await loadApprovals()
}

const openDetail = async (release) => {
  detail.value = await cicdApi.getRelease(release.id)
  detailVisible.value = true
}

const rowActions = (row) => [
  { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
  { label: '批准', icon: Check, type: 'success', show: row.approval_status === 'pending', onClick: () => approve(row) },
  { label: '拒绝', icon: Close, type: 'danger', show: row.approval_status === 'pending', onClick: () => reject(row) },
]

onMounted(loadApprovals)
</script>

<style scoped>
.cicd-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.search-panel,
.table-panel {
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.search-panel {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.search-keyword {
  width: 280px;
}
.search-select-xs {
  width: 150px;
}
.strong {
  color: var(--txt-strong);
  font-weight: 600;
}
.muted {
  color: var(--text-secondary);
  font-size: 12px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}
.history-title {
  margin: 18px 0 12px;
  color: var(--txt-strong);
  font-weight: 700;
}
@media (max-width: 768px) {
  .search-keyword,
  .search-select-xs {
    width: 100%;
  }
}
</style>
