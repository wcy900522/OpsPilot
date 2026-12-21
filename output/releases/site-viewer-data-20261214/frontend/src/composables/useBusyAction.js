import { ref } from 'vue'

// Keep a page's submitted action single-flight, including confirmation dialogs.
export function useBusyAction() {
  const busy = ref('')
  async function run(key, callback) {
    if (busy.value) return false
    busy.value = key
    try { await callback(); return true }
    catch { return false /* API errors are displayed by the request interceptor. */ }
    finally { busy.value = '' }
  }
  return { busy, run }
}
