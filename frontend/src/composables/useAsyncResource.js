import { onBeforeUnmount, reactive } from 'vue'

// Each independent panel owns its loading/error state. Only its newest request
// can update the panel, including requests issued just before close or unmount.
export function useAsyncResource(fetcher, initial = null) {
  const state = reactive({ data: initial, loading: false, error: '', observedAt: null, hasData: false })
  let version = 0
  let lastArgs = []
  let disposed = false
  function clear() {
    version++
    Object.assign(state, { data: initial, loading: false, error: '', observedAt: null, hasData: false })
  }
  async function load(...args) {
    if (disposed) return false
    lastArgs = args
    const request = ++version
    Object.assign(state, { data: initial, loading: true, error: '', hasData: false })
    try {
      const data = await fetcher(...args)
      if (disposed || request !== version) return false
      Object.assign(state, { data, hasData: true, observedAt: new Date().toISOString() })
      return true
    } catch (cause) {
      if (disposed || request !== version) return false
      state.error = cause?.response?.status === 403
        ? '当前账号无权读取这些数据，请联系管理员核对权限。'
        : '数据读取失败，当前结果未知。请重新读取。'
      return false
    } finally {
      if (!disposed && request === version) state.loading = false
    }
  }
  onBeforeUnmount(() => { disposed = true; version++ })
  return Object.assign(state, { load, clear, retry: () => load(...lastArgs) })
}
