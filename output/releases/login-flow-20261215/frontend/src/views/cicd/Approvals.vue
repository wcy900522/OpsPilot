<template>
  <ListWorkbench title="发布审批" description="核对发布上下文与审批步骤，处理待审批的发布申请。" icon="CircleCheckFilled" :total="total" :count="approvals.length" :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadApprovals">

    <template #filters>
      <el-select v-model="query.status" placeholder="审批状态" aria-label="审批状态" clearable @change="applyFilters">
        <el-option label="待审批" value="pending" />
        <el-option label="已批准" value="approved" />
        <el-option label="已拒绝" value="rejected" />
      </el-select>
      <el-input v-model="query.keyword" placeholder="应用 / 版本 / 流水线" aria-label="应用 / 版本 / 流水线" clearable class="list-filter-search" @keyup.enter="applyFilters" @clear="applyFilters" />
      <div class="list-filter-actions"><el-button @click="resetFilters">重置</el-button>
      <el-button type="primary" @click="applyFilters">查询</el-button></div>
    </template>

      <el-table class="list-data-table" :data="approvals" stripe v-loading="loading">
        <el-table-column v-bind="listColumns.name" label="发布">
          <template #default="{ row }">
            <div class="strong">{{ row.version || row.build_number || `#${row.id}` }}</div>
            <div class="muted">{{ row.application_name || row.application_id }} / {{ row.environment_name || row.environment_id }}</div>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.key" prop="pipeline_name" label="流水线" />
        <el-table-column v-bind="listColumns.status" label="发布状态">
          <template #default="{ row }"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="审批状态">
          <template #default="{ row }"><StatusTag :status="row.approval_status" /></template>
        </el-table-column>
        <el-table-column v-bind="listColumns.key" prop="creator_name" label="申请人" />
        <el-table-column v-bind="listColumns.date" label="申请时间"><template #default="{ row }">{{ formatTime(row.created_at) }}</template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="error" :loading="loading" :filtered="hasFilters" title="暂无发布审批记录" @retry="loadApprovals" @reset="resetFilters" /></template></el-table>
    <template #footer><ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" /></template>
    <template #overlays>

    <ReleaseDetailDrawer v-model="detailVisible" :release-id="detailId" title="审批详情" />
    </template>
  </ListWorkbench>
</template>

<script setup>
import { listColumns } from '@/components/common/listColumns'
import { computed } from 'vue'
import { useAuthStore } from '@/stores/auth'
const deliveryAuth=useAuthStore()
const canManageDelivery=computed(()=>['admin','operator'].includes(deliveryAuth.user?.role))
import { onMounted, reactive, ref } from 'vue'
import { Refresh, View, Check, Close } from '@element-plus/icons-vue'
import StatusTag from '@/components/common/StatusTag.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as cicdApi from '@/api/cicd'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import { useListQuery } from '@/composables/useListQuery'
import ReleaseDetailDrawer from '@/components/cicd/ReleaseDetailDrawer.vue'
import { useDeliveryActions } from '@/composables/useDeliveryActions'
import { formatTime } from '@/utils/format'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const { query, rows: approvals, total, loading, error, observedAt, loadData: loadApprovals, applyFilters, resetFilters, changePage, changePageSize } = useListQuery(cicdApi.listApprovals, { status: 'pending', keyword: '' }, { routeKeys: ['status', 'keyword'] })
const hasFilters = computed(() => !!(query.keyword || query.application_id || query.ci_platform_id || query.status || query.approval_status))

const detailVisible = ref(false)
const detailId = ref(null)

const { busy, approve, reject } = useDeliveryActions(loadApprovals)

const openDetail = (release) => { detailId.value = release.id; detailVisible.value = true }

const rowActions = (row) => [
  { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
  { label: '批准', icon: Check, type: 'success', disabled: busy.value != null, loading: busy.value === row.id, show: canManageDelivery.value && row.approval_status === 'pending', onClick: () => approve(row) },
  { label: '拒绝', icon: Close, type: 'danger', disabled: busy.value != null, loading: busy.value === row.id, show: canManageDelivery.value && row.approval_status === 'pending', onClick: () => reject(row) },
]

onMounted(loadApprovals)
</script>

<style scoped>
.strong{color:var(--text-primary);font-weight:600}.muted{color:var(--text-tertiary);font-size:12px;line-height:1.6}.w-full{width:100%}.log-box{max-height:60dvh;overflow:auto;padding:16px;background:var(--bg-input);border:1px solid var(--border-color);border-radius:var(--radius-sm);color:var(--text-secondary);font:12px/1.8 var(--font-mono);white-space:pre-wrap;overflow-wrap:anywhere}
</style>
