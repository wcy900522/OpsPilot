import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

// Ignore older responses when filters, resource types, or pages change quickly.
export function useListQuery(fetcher, defaults = {}, { paged = true, routeKeys = [], onLoaded } = {}) {
  const query = reactive({ page: 1, page_size: 20, ...defaults })
  const initial = { ...query }
  const rows = ref([])
  const total = ref(null)
  const loading = ref(false)
  const error = ref('')
  const observedAt = ref(null)
  let version = 0

  async function loadData() {
    const request = ++version
    loading.value = true
    error.value = ''
    const params = Object.fromEntries(Object.entries(query).map(([key, value]) => [key, value === '' || value == null ? undefined : value]))
    try {
      const data = await fetcher(params)
      if (request !== version) return false
      const items = paged ? data?.items : data
      const count = paged ? data?.total : items?.length
      if (!Array.isArray(items) || !Number.isFinite(count) || count < 0) throw new Error('Invalid list response')
      rows.value = items
      total.value = count
      observedAt.value = new Date().toISOString()
      onLoaded?.(data)
      return true
    } catch (cause) {
      if (request !== version) return false
      rows.value = []
      total.value = null
      error.value = cause?.response?.status === 403
        ? '当前账号无权读取这些数据，请联系管理员核对权限。'
        : '数据读取失败，当前查询结果未知。请重试。'
      return false
    } finally {
      if (request === version) loading.value = false
    }
  }

  function applyFilters() { query.page = 1; return loadData() }
  function resetFilters() { Object.assign(query, initial, { page_size: query.page_size }); return applyFilters() }
  function changePage(page) { query.page = page; return loadData() }
  function changePageSize(size) { query.page_size = size; return applyFilters() }

  if (routeKeys.length) {
    const route = useRoute()
    const syncRoute = () => routeKeys.forEach(key => {
      const value = route.query[key]
      query[key] = value == null ? initial[key] : key.endsWith('_id') ? Number(value) || initial[key] : String(value)
    })
    syncRoute()
    watch(() => route.query, () => { syncRoute(); void applyFilters() })
  }
  onBeforeUnmount(() => { version++ })
  return { query, rows, total, loading, error, observedAt, loadData, applyFilters, resetFilters, changePage, changePageSize }
}
