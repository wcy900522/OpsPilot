<template>
  <ListWorkbench title="域名列表" icon="Link" unit="个" :total="total" :count="rows.length"
    :loading="loading" :error="error" :observed-at="observedAt" @refresh="loadData">
    <template #filters>
      <ListFilterBar as="form" nested @submit.prevent="applyFilters">
        <el-input class="list-filter-search" v-model="query.keyword" clearable aria-label="搜索域名" placeholder="按域名搜索" @clear="applyFilters" />
        <template #actions>
          <el-button @click="resetFilters">重置</el-button>
          <el-button type="primary" native-type="submit">查询</el-button>
        </template>
      </ListFilterBar>
    </template>

    <el-table class="list-data-table" v-loading="loading" :data="rows" row-key="id">
      <el-table-column v-bind="listColumns.name" label="域名" prop="instance_name" />
      <el-table-column v-bind="listColumns.location" label="云账号" prop="account_name" />
      <el-table-column v-bind="listColumns.date" label="注册时间">
        <template #default="{ row }">{{ domainDate(row.resource_summary?.registered_at) }}</template>
      </el-table-column>
      <el-table-column v-bind="listColumns.date" label="到期时间">
        <template #default="{ row }">
          <div>{{ domainDate(row.resource_summary?.expires_at) }}</div>
          <div v-if="expiryByDomain[row.id]" class="expiry-note" :class="expiryByDomain[row.id].tone">
            {{ expiryByDomain[row.id].label }}
          </div>
        </template>
      </el-table-column>
      <el-table-column label="自动续费" width="104">
        <template #default="{ row }">{{ renewalLabel(row.resource_summary?.auto_renew) }}</template>
      </el-table-column>
      <el-table-column label="DNS 服务器（NS）" min-width="190">
        <template #default="{ row }">
          <template v-if="row.resource_summary?.name_servers?.length">
            <div v-for="name in row.resource_summary.name_servers" :key="name" class="name-server">{{ name }}</div>
          </template>
          <span v-else>未采集</span>
        </template>
      </el-table-column>
      <el-table-column v-bind="listColumns.action" label="解析" fixed="right">
        <template #default="{ row }">
          <TableActions>
            <el-button link type="primary" @click="selectedDomain = row">查看解析</el-button>
          </TableActions>
          <div v-if="row.resource_summary?.dns_record_count != null" class="dns-count"
            :title="`DNS 库存同步于 ${formatTime(row.resource_summary.dns_synced_at)}`">
            {{ row.resource_summary.dns_record_count }} 条 · 同步
          </div>
          <div v-else class="dns-count">记录数未采集</div>
        </template>
      </el-table-column>
      <template #empty>
        <ListEmptyState :loading="loading" :error="error" :filtered="!!query.keyword" title="暂无已同步的注册域名"
          description="完成云账号同步后，可在这里查看注册域名。" @retry="loadData" @reset="resetFilters" />
      </template>
    </el-table>

    <template #footer>
      <ListPagination :page="query.page" :page-size="query.page_size" :total="total"
        :disabled="loading || !!error" @page-change="changePage" @size-change="changePageSize" />
    </template>
    <template #overlays>
      <DomainDnsDrawer v-if="selectedDomain" :domain="selectedDomain" @closed="selectedDomain = null" />
    </template>
  </ListWorkbench>
</template>

<script setup>
import TableActions from '@/components/common/TableActions.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { computed, onMounted, ref } from 'vue'
import { listResources } from '@/api/cloudResourceCenter'
import DomainDnsDrawer from '@/components/cloud/DomainDnsDrawer.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import { useListQuery } from '@/composables/useListQuery'
import { formatTime } from '@/utils/format'

const selectedDomain = ref(null)
const { query, rows, total, loading, error, observedAt, loadData, applyFilters, resetFilters, changePage, changePageSize } = useListQuery(
  params => listResources({ ...params, resource_type: 'DOMAIN', sort_by: 'instance_name', order: 'asc' }),
  { keyword: '', account_id: '' }, { routeKeys: ['keyword', 'account_id'] },
)

function domainDate(value) {
  if (!value) return '未采集'
  return value.length === 10 ? value : formatTime(value)
}

function renewalLabel(enabled) {
  if (enabled === true) return '已开启'
  if (enabled === false) return '未开启'
  return '未采集'
}

const dayInMilliseconds = 86_400_000
const calendarDay = date => Date.UTC(date.getFullYear(), date.getMonth(), date.getDate())

function describeExpiry(value, now) {
  if (!value) return null
  const dateOnly = value.length === 10
  const expiry = new Date(dateOnly ? `${value}T00:00:00` : value)
  if (Number.isNaN(expiry.getTime())) return null
  const days = (calendarDay(expiry) - calendarDay(now)) / dayInMilliseconds
  if (days < 0 || (!dateOnly && expiry <= now)) return { label: '已到期', tone: 'expired' }
  if (days === 0) return { label: '今天到期', tone: 'due-soon' }
  return { label: `剩余 ${days} 天`, tone: days <= 30 ? 'due-soon' : '' }
}

const expiryByDomain = computed(() => {
  const checkedAt = new Date(observedAt.value || Date.now())
  return Object.fromEntries(rows.value.map(row => [row.id, describeExpiry(row.resource_summary?.expires_at, checkedAt)]))
})

onMounted(loadData)
</script>

<style scoped>
.name-server { overflow-wrap: anywhere; }
.expiry-note, .dns-count { color: var(--text-secondary); font-size: 12px; }
.expiry-note.due-soon { color: var(--color-warning); }
.expiry-note.expired { color: var(--color-danger); }
@media (max-width: 360px) {
}
</style>
