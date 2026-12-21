<template>
  <ListWorkbench title="标签管理" description="查看已同步资源的标签键、标签值与关联数量。" icon="PriceTag" :total="error || total == null ? null : filteredRows.length" :count="null" unit="组" :loading="loading" :error="error" :observed-at="observedAt" note="同一资源可能关联多个标签，标签资源数不可相加作为去重资源总数。当前页面提供只读查询。" @refresh="loadData">
    <template #filters><el-input v-model="keyword" clearable class="list-filter-search" placeholder="搜索标签键或标签值" aria-label="搜索标签" :prefix-icon="Search" /><div class="list-filter-actions"><el-button :disabled="!keyword" @click="keyword=''">清空筛选</el-button></div></template>
    <el-table class="list-data-table" :data="filteredRows" v-loading="loading" :max-height="560">
      <el-table-column v-bind="listColumns.key" prop="key" label="标签键"><template #default="{row}"><span class="tag-key">{{ row.key }}</span></template></el-table-column>
      <el-table-column prop="value" label="标签值" min-width="220"><template #default="{row}">{{ row.value == null || row.value === '' ? '全部值' : row.value }}</template></el-table-column>
      <el-table-column prop="count" label="关联资源数" width="160" align="right" />
      <template #empty><ListEmptyState :loading="loading" :error="error" :filtered="!!keyword" title="暂无标签数据" description="资源同步带回标签后，可在这里查看标签分布。" @retry="loadData" @reset="keyword=''" /></template>
    </el-table>
  </ListWorkbench>
</template>
<script setup>
import { listColumns } from '@/components/common/listColumns'
import { computed,onMounted,ref } from 'vue'
import { Search } from '@element-plus/icons-vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import { useListQuery } from '@/composables/useListQuery'
import * as api from '@/api/cloudResourceCenter'
const {rows,total,loading,error,observedAt,loadData}=useListQuery(api.listTags,{}, {paged:false})
const keyword=ref('')
const filteredRows=computed(()=>rows.value.filter(item=>`${item.key} ${item.value ?? ''}`.toLowerCase().includes(keyword.value.trim().toLowerCase())))
onMounted(loadData)
</script>
<style scoped>
.tag-key{font:500 13px var(--font-mono);color:var(--color-primary-light)}
</style>
