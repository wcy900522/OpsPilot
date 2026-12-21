<template>
  <DataTableCard>
    <template #header><h3>分摊重算历史</h3></template>
    <template #filters>
      <ListFilterBar>
        <el-date-picker v-model="cycle" type="month" value-format="YYYY-MM" clearable
          aria-label="历史账期" placeholder="全部账期" @change="search" />
        <template #actions><el-button :loading="loading" @click="load">刷新历史</el-button></template>
      </ListFilterBar>
    </template>
    <el-table :data="rows" v-loading="loading" class="list-data-table" row-key="id" max-height="420">
      <el-table-column prop="billing_cycle" label="账期" width="110" />
      <el-table-column prop="calculation_version" label="版本" width="80" />
      <el-table-column prop="currency" label="币种" width="90" />
      <el-table-column label="总额" min-width="130" align="right"><template #default="{row}">{{ money(row.total_amount) }}</template></el-table-column>
      <el-table-column label="已分摊" min-width="130" align="right"><template #default="{row}">{{ money(row.allocated_amount) }}</template></el-table-column>
      <el-table-column label="待归属" min-width="130" align="right"><template #default="{row}">{{ money(row.unallocated_amount) }}</template></el-table-column>
      <el-table-column prop="source_line_count" label="资源账单" width="100" align="right" />
      <el-table-column label="重算时间" min-width="180"><template #default="{row}">{{ formatTime(row.created_at) }}</template></el-table-column>
      <template #empty><ListEmptyState :loading="loading" :error="error" title="当前账期尚未保存分摊快照" @retry="load" /></template>
    </el-table>
    <template #footer>
      <ListPagination :page="page" :page-size="pageSize" :total="total" :disabled="loading || !!error"
          :page-sizes="[10,20,50]" show-total @page-change="changePage" @size-change="changeSize" />
    </template>
  </DataTableCard>
</template>
<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { listAllocationRuns } from '@/api/finops'
import DataTableCard from '@/components/common/DataTableCard.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import { formatTime } from '@/utils/format'

const cycle = ref(''), page = ref(1), pageSize = ref(10)
const rows = ref([]), total = ref(0), loading = ref(false), error = ref('')
const money = value => value == null ? '—' : Number(value).toLocaleString('zh-CN', {minimumFractionDigits:2, maximumFractionDigits:2})
let version = 0
async function load() {
  const current = ++version
  loading.value = true
  error.value = ''
  try {
    const result = await listAllocationRuns({billing_cycle:cycle.value || undefined, page:page.value, page_size:pageSize.value})
    if (current !== version) return
    rows.value = result.items
    total.value = result.total
  } catch {
    if (current !== version) return
    rows.value = []
    total.value = 0
    error.value = '分摊历史读取失败，请重试。'
  } finally {
    if (current === version) loading.value = false
  }
}
function search() { page.value = 1; void load() }
function changePage(value) { page.value = value; void load() }
function changeSize(value) { pageSize.value = value; search() }
onMounted(load)
onBeforeUnmount(() => { version++ })
defineExpose({refresh:load})
</script>
