import { onBeforeUnmount, reactive } from 'vue'

// Pages with several independent readers keep their own business layout. This
// state records failures per reader and makes superseded results discardable.
export function usePageQuery() {
  const readers = new Map()
  const panels = reactive({})
  let disposed = false
  const state = reactive({ loading: false, error: '', observedAt: null, hasData: false })
  function update() {
    state.loading = [...readers.values()].some(reader => reader.loading)
    state.error = [...new Set([...readers.values()].map(reader => reader.error).filter(Boolean))].join(' ')
  }
  function fail(key, cause) {
    const reader = readers.get(key)
    if (!reader || disposed) return
    reader.error = cause?.response?.status === 403
      ? '当前账号无权读取部分数据，请核对访问权限。'
      : '部分数据读取失败，当前结果不能视为正常或零记录。请重新读取。'
    update()
  }
  async function run(key, callback) {
    if (disposed) return
    const previous = readers.get(key)
    const reader = reactive({ version: (previous?.version || 0) + 1, loading: true, error: '', callback,
      hasData: false, observedAt: previous?.observedAt || null, retry: () => run(key, callback) })
    readers.set(key, reader)
    panels[key] = reader
    const current = () => !disposed && readers.get(key) === reader
    update()
    try {
      const value = await callback(current)
      if (current() && !reader.error) {
        reader.observedAt = new Date().toISOString()
        reader.hasData = true
        state.observedAt = reader.observedAt
        state.hasData = true
      }
      return value
    } catch (cause) {
      if (current()) fail(key, cause)
    } finally {
      if (current()) { reader.loading = false; update() }
    }
  }
  function retry() {
    const failed = [...readers.entries()].filter(([, reader]) => reader.error)
    return Promise.allSettled(failed.map(([key, reader]) => run(key, reader.callback)))
  }
  const waiting = { loading: false, error: '', observedAt: null, hasData: false, retry: () => {} }
  function panel(key) { return panels[key] || waiting }
  function clear(key) { readers.delete(key); delete panels[key]; update() }
  function display(value, key) {
    const source = key ? panel(key) : state
    return source.error || source.loading || !source.hasData || value == null || value === '' ? '—' : value
  }
  onBeforeUnmount(() => { disposed = true; readers.clear() })
  return Object.assign(state, { run, fail, retry, display, panel, clear })
}
