<template>
  <el-drawer v-model="visible" title="产品详情" size="min(900px, 100vw)" destroy-on-close @closed="$emit('closed')">
    <div class="catalog-detail">
      <header>
        <p class="product-context">{{ cloudLabel(product.provider) }} · {{ category }}</p>
        <h2>{{ product.name }}</h2>
      </header>
      <el-alert v-if="detailError" title="产品详情读取失败" type="error" :closable="false">
        <el-button link type="primary" @click="loadDetail">重试</el-button>
      </el-alert>
      <template v-else-if="detail">
        <p v-if="detail.description">{{ detail.description }}</p>
        <dl class="product-fields">
          <div><dt>产品编码</dt><dd>{{ detail.official_code || detail.product_code }}</dd></div>
          <div v-if="detail.english_name"><dt>英文名称</dt><dd>{{ detail.english_name }}</dd></div>
          <div><dt>目录版本</dt><dd>{{ detail.catalog_version }}</dd></div>
          <div><dt>目录更新时间</dt><dd>{{ formatTime(detail.updated_at) }}</dd></div>
          <div><dt>地域支持</dt><dd>{{ detail.regions?.length ? detail.regions.join('、') : '待核验' }}</dd></div>
          <div v-if="detail.source_category"><dt>厂商分类</dt><dd>{{ detail.source_category }}</dd></div>
        </dl>
        <div class="product-links">
          <a v-if="detail.product_url" :href="detail.product_url" target="_blank" rel="noopener noreferrer">官方产品页</a>
          <a v-if="detail.documentation_url && detail.documentation_url !== detail.api_url"
            :href="detail.documentation_url" target="_blank" rel="noopener noreferrer">产品文档</a>
          <a v-if="detail.api_url" :href="detail.api_url" target="_blank" rel="noopener noreferrer">API 文档</a>
        </div>

        <section class="catalog-type-section" aria-label="资源类型与账号观测">
          <div class="type-heading">
            <h3>资源类型</h3>
            <el-select v-if="isAdmin && providerAccounts.length" v-model="accountId" clearable class="account-select"
              aria-label="查看云账号采集记录" placeholder="选择云账号">
              <el-option v-for="account in providerAccounts" :key="account.id" :label="account.name" :value="account.id" />
            </el-select>
          </div>
          <p v-if="isAdmin && accountsError" class="detail-hint" role="alert">{{ accountsError }}</p>
          <p v-else-if="isAdmin && accountsLoaded && !providerAccounts.length" class="detail-hint">该厂商暂无配置云账号</p>
          <p v-if="observationError" class="detail-hint" role="alert">{{ observationError }}</p>
          <p v-else-if="observationLoading" class="detail-hint" role="status">正在读取账号采集记录</p>

          <el-table v-if="detail.resource_types?.length" class="list-data-table" :data="detail.resource_types"
            row-key="resource_type_code">
            <el-table-column label="资源类型" min-width="146" prop="name" />
            <el-table-column label="列表 API" min-width="160" show-overflow-tooltip>
              <template #default="{ row }">
                <a v-if="row.api_url" :href="row.api_url" target="_blank" rel="noopener noreferrer">{{ row.list_action || 'API 文档' }}</a>
                <span v-else>{{ row.list_action || '待核验' }}</span>
                <small v-if="row.api_service || row.api_version" class="detail-hint api-summary">
                  {{ [row.api_service, row.api_version].filter(Boolean).join(' · ') }}
                </small>
              </template>
            </el-table-column>
            <el-table-column label="采集状态" min-width="140">
              <template #default="{ row }">
                <el-tag effect="plain" :type="observations[row.resource_type_code]?.status === 'access_denied' ? 'warning' : 'info'">
                  {{ statusLabel(row) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="实际资源" width="94" align="right">
              <template #default="{ row }">{{ observations[row.resource_type_code]?.resource_count ?? '—' }}</template>
            </el-table-column>
            <el-table-column v-if="accountId" label="观测时间" min-width="155">
              <template #default="{ row }">
                {{ observations[row.resource_type_code]?.observed_at ? formatTime(observations[row.resource_type_code].observed_at) : '—' }}
              </template>
            </el-table-column>
            <el-table-column v-if="accountId" label="库存" width="105">
              <template #default="{ row }">
                <TableActions v-if="row.cmdb_type && row.legacy_scan_type === row.cmdb_type">
                  <el-button link type="primary" @click="openInventory(row.cmdb_type)">查看库存</el-button>
                </TableActions>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="资源类型待核验" :image-size="64" />
        </section>
        <details v-if="detail.sources?.length" class="catalog-sources">
          <summary>目录来源</summary>
          <ul>
            <li v-for="source in detail.sources" :key="source.key">
              <a :href="source.url" target="_blank" rel="noopener noreferrer">{{ sourceLabels[source.role] || source.key }}</a>
              <time v-if="source.fetched_at">{{ formatTime(source.fetched_at) }}</time>
            </li>
          </ul>
        </details>
      </template>
      <el-skeleton v-else animated :rows="5" />
    </div>
    <template #footer><el-button @click="visible = false">关闭</el-button></template>
  </el-drawer>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { listAccounts } from '@/api/accounts'
import { getCatalogDiscovery, getCatalogProduct } from '@/api/cloudResourceCenter'
import TableActions from '@/components/common/TableActions.vue'
import { usePermission } from '@/composables/usePermission'
import { cloudLabel } from '@/constants'
import { formatTime } from '@/utils/format'

const props = defineProps({ product: { type: Object, required: true }, category: { type: String, default: '' } })
defineEmits(['closed'])
const router = useRouter()
const { isAdmin } = usePermission()
const visible = ref(true)
const detail = ref(null)
const detailError = ref(false)
const providerAccounts = ref([])
const accountsLoaded = ref(false)
const accountsError = ref('')
const accountId = ref(null)
const observations = ref({})
const observationLoading = ref(false)
const observationError = ref('')
const sourceLabels = { product_listing: '官方目录', product_reference: '产品参考', api_metadata: 'API 元数据' }
const adapterLabels = { dedicated: '已接入采集', cross_service_only: '跨服务补采', not_integrated: '暂未接入采集', unverified: '待核验' }
const observationLabels = {
  waiting_sync: '等待同步', observed: '采集成功', empty: '采集成功，0 资源',
  access_denied: '需要账号授权', not_enabled: '服务未开通', unavailable: 'API 调用失败',
  partial: '部分范围已采集', not_scanned: '范围未扫描', not_observed: '本次未发现',
  catalog_only: '仅类型目录', queued: '等待同步', running: '采集中', region_unsupported: '当前地域不支持',
  not_integrated: '暂未接入采集', unverified: '待核验',
}

function statusLabel(row) {
  const status = observations.value[row.resource_type_code]?.status
  return (status ? observationLabels[status] : adapterLabels[row.adapter_status]) || '待核验'
}

async function loadDetail() {
  detailError.value = false
  try {
    detail.value = await getCatalogProduct(props.product.provider, props.product.product_code)
  } catch {
    detailError.value = true
  }
}

async function loadAccounts() {
  if (!isAdmin.value) return
  try {
    const accounts = await listAccounts()
    providerAccounts.value = accounts.filter(account => account.cloud_type === props.product.provider)
    accountsLoaded.value = true
  } catch {
    accountsError.value = '云账号读取失败，产品资料仍可查看。'
  }
}

watch(computed(() => isAdmin.value ? accountId.value : null), async (id, _, onCleanup) => {
  observations.value = {}
  observationError.value = ''
  observationLoading.value = !!id
  if (!id) return
  let current = true
  onCleanup(() => { current = false })
  try {
    const response = await getCatalogDiscovery(props.product.provider, props.product.product_code, id)
    if (current) observations.value = Object.fromEntries(response.items.map(row => [row.resource_type_code, row]))
  } catch (error) {
    if (current) observationError.value = error?.response?.status === 403
      ? '当前用户无法查看此云账号的采集记录。' : '账号采集记录读取失败，当前资源数量未知。'
  } finally {
    if (current) observationLoading.value = false
  }
})

function openInventory(resourceType) {
  visible.value = false
  void router.push({
    path: '/cloud-resource-center/resources',
    query: { cloud_type: props.product.provider, account_id: accountId.value, resource_type: resourceType },
  })
}

onMounted(() => { void loadDetail(); void loadAccounts() })
</script>

<style scoped>
.catalog-detail { display: grid; gap: 16px; color: var(--text-secondary); }
.catalog-detail h2, .catalog-detail h3 { margin: 0; color: var(--text-primary); }
.product-context, .detail-hint { color: var(--text-tertiary); font-size: 12px; line-height: 1.6; }
.product-context { margin-bottom: 5px; }
.product-fields {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(min(180px, 100%), 1fr));
  gap: 14px 20px; padding: 12px 0; border-block: 1px solid var(--divider);
}
.product-fields dt { font-size: 12px; color: var(--text-tertiary); }
.product-fields dd { margin-top: 4px; overflow-wrap: anywhere; }
.product-links, .type-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; }
.catalog-detail a { color: var(--color-primary-light); text-decoration: none; }
.catalog-detail a:hover { text-decoration: underline; }
.type-heading { justify-content: space-between; }
.account-select { width: min(220px, 100%); }
.catalog-type-section { display: grid; gap: 10px; min-width: 0; }
.api-summary { display: block; }
.catalog-sources > summary { cursor: pointer; }
.catalog-sources li { display: flex; flex-wrap: wrap; gap: 6px 12px; margin-top: 8px; }
.catalog-sources time { color: var(--text-tertiary); }
</style>
