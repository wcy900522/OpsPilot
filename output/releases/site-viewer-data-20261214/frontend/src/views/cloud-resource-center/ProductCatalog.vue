<template>
  <ListWorkbench title="产品目录" icon="Collection" unit="项" :total="total" :count="rows.length"
    :loading="loading" :error="error" :observed-at="observedAt" @refresh="refresh">
    <template #summary>
      <dl class="catalog-metrics" aria-label="产品目录统计">
        <div v-for="metric in metrics" :key="metric.label">
          <dt>{{ metric.label }}</dt>
          <dd>{{ metric.value == null ? '—' : metric.value.toLocaleString('zh-CN') }}</dd>
        </div>
      </dl>
    </template>
    <template #filters>
      <ListFilterBar as="form" nested @submit.prevent="applyFilters">
        <el-select v-model="query.provider" clearable aria-label="云厂商" placeholder="全部云厂商" @change="applyFilters">
          <el-option v-for="provider in providers" :key="provider" :label="cloudLabel(provider)" :value="provider" />
        </el-select>
        <el-select v-model="query.category" clearable aria-label="产品分类" placeholder="全部分类" @change="applyFilters">
          <el-option v-for="category in categories" :key="category.code" :label="category.name" :value="category.code" />
        </el-select>
        <el-select v-model="query.only_with_resources" aria-label="资源范围" @change="applyFilters">
          <el-option label="仅有资源的产品" :value="true" />
          <el-option label="全部产品" :value="false" />
        </el-select>
        <el-input v-model="query.keyword" class="list-filter-search" clearable maxlength="200"
          aria-label="搜索产品" placeholder="搜索产品名称或编码" @clear="applyFilters" />
        <template #actions>
          <el-button @click="resetFilters">重置</el-button>
          <el-button type="primary" native-type="submit">查询</el-button>
        </template>
      </ListFilterBar>
      <el-alert v-if="providerError" :title="providerError" type="warning" :closable="false" />
    </template>

    <el-table class="list-data-table" :data="rows" v-loading="loading" :row-key="row => `${row.provider}/${row.product_code}`">
      <el-table-column v-bind="listColumns.name" label="产品">
        <template #default="{ row }">
          <strong>{{ row.name }}</strong>
          <small class="product-code">{{ row.official_code || row.english_name || row.product_code }}</small>
        </template>
      </el-table-column>
      <el-table-column prop="provider" label="云厂商" width="120">
        <template #default="{ row }">{{ cloudLabel(row.provider) }}</template>
      </el-table-column>
      <el-table-column label="产品分类" min-width="150">
        <template #default="{ row }">{{ categoryName(row.category) }}</template>
      </el-table-column>
      <el-table-column label="资源类型" width="110" align="right">
        <template #default="{ row }">{{ row.resource_type_count || '待核验' }}</template>
      </el-table-column>
      <el-table-column label="采集支持" width="130">
        <template #default="{ row }">
          <el-tag effect="plain" :type="row.collection_status === 'supported' ? 'success' : 'info'">
            {{ collectionLabels[row.collection_status] || '待核验' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="实际资源" width="108" align="right">
        <template #default="{ row }">{{ row.resource_count ?? '—' }}</template>
      </el-table-column>
      <el-table-column label="地域支持" min-width="120" show-overflow-tooltip>
        <template #default="{ row }">{{ row.regions?.length ? row.regions.join('、') : '待核验' }}</template>
      </el-table-column>
      <el-table-column v-bind="listColumns.date" label="目录更新时间">
        <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
      </el-table-column>
      <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
        <template #default="{ row }">
          <TableActions>
            <el-button link type="primary" :aria-label="`查看${row.name}详情`" @click="selectedProduct = row">详情</el-button>
          </TableActions>
        </template>
      </el-table-column>
      <template #empty>
        <ListEmptyState :loading="loading" :error="error" :filtered="!!(query.provider || query.category || query.keyword)"
          :title="query.only_with_resources ? '暂无有资源的产品，可切换全部产品查看目录' : '暂无匹配产品'" @retry="loadData" @reset="resetFilters" />
      </template>
    </el-table>
    <template #footer>
      <ListPagination :page="query.page" :page-size="query.page_size" :total="total" :disabled="loading || !!error"
        @page-change="changePage" @size-change="changePageSize" />
    </template>
    <template #overlays>
      <ProductCatalogDrawer v-if="selectedProduct" :key="`${selectedProduct.provider}/${selectedProduct.product_code}`"
        :product="selectedProduct" :category="categoryName(selectedProduct.category)" @closed="selectedProduct = null" />
    </template>
  </ListWorkbench>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { listCatalogProducts, listCatalogVersions } from '@/api/cloudResourceCenter'
import ProductCatalogDrawer from '@/components/cloud/ProductCatalogDrawer.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import ListWorkbench from '@/components/common/ListWorkbench.vue'
import TableActions from '@/components/common/TableActions.vue'
import { listColumns } from '@/components/common/listColumns'
import { useListQuery } from '@/composables/useListQuery'
import { cloudLabel } from '@/constants'
import { formatTime } from '@/utils/format'

const selectedProduct = ref(null)
const providers = ref([])
const providerError = ref('')
const categories = ref([])
const summary = ref(null)

const collectionLabels = { supported: '已接入采集', not_integrated: '暂未接入采集', unverified: '待核验' }
const categoryName = code => categories.value.find(category => category.code === code)?.name || code
const { query, rows, total, loading, error, observedAt, loadData, applyFilters, resetFilters, changePage, changePageSize } =
  useListQuery(listCatalogProducts, { provider: '', category: '', keyword: '', only_with_resources: true }, {
    onLoaded(data) {
      categories.value = data.categories || []
      summary.value = data.summary || null
    },
  })

const metrics = computed(() => {
  const data = loading.value || error.value ? null : summary.value
  return [
    { label: '符合筛选的产品', value: data ? total.value : null },
    { label: '覆盖分类', value: data ? categories.value.filter(category => category.count > 0).length : null },
    { label: '资源类型', value: data?.resource_types },
    { label: '已接入采集', value: data?.supported_products },
    { label: '暂未接入采集', value: data?.not_integrated_products },
    { label: '采集成功率', value: data?.discovery_success_rate == null
      ? null : (data.discovery_success_rate * 100).toLocaleString('zh-CN', { maximumFractionDigits: 1 }) + '%' },
  ]
})

async function refresh() {
  providerError.value = ''
  await Promise.all([
    loadData(),
    listCatalogVersions()
      .then(versions => { providers.value = versions.map(version => version.provider) })
      .catch(() => { providerError.value = '厂商筛选项读取失败，请刷新重试。' }),
  ])
}

onMounted(refresh)
</script>

<style scoped>
.catalog-metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 1px;
  overflow: hidden;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--border-color);
}
.catalog-metrics > div { min-width: 0; padding: 14px 16px; background: var(--bg-container); }
.catalog-metrics dt, .product-code { color: var(--text-tertiary); font-size: 12px; }
.catalog-metrics dd { margin-top: 7px; color: var(--text-primary); font: 600 22px var(--font-mono); }
.product-code { display: block; padding-top: 3px; overflow-wrap: anywhere; }
@media (max-width: 460px) {
  .catalog-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .catalog-metrics > div { padding: 10px; }
}
</style>
