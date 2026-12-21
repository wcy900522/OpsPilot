import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

export function useAutoRefresh(callback: (signal: AbortSignal) => Promise<unknown> | unknown, intervalMs = 60_000) {
  const remainingSeconds = ref(Math.ceil(intervalMs / 1000))
  const paused = ref(false)
  let tickTimer: number | undefined
  let activeController: AbortController | undefined
  let inFlight = false
  let disposed = false
  let deadline = Date.now() + intervalMs

  const reset = () => {
    deadline = Date.now() + intervalMs
    remainingSeconds.value = Math.ceil(intervalMs / 1000)
  }

  const run = async (manual = false) => {
    if (disposed || inFlight || (!manual && (paused.value || document.hidden))) return
    inFlight = true
    activeController = new AbortController()
    try {
      await callback(activeController.signal)
    } catch {
      // Request helpers already surface failures; timer callbacks must settle.
    } finally {
      inFlight = false
      activeController = undefined
      if (!disposed) reset()
    }
  }

  const tick = () => {
    if (document.hidden || paused.value) return
    const remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000))
    remainingSeconds.value = remaining
    if (remaining === 0) void run()
  }

  const onVisibilityChange = () => {
    if (document.hidden) return
    if (Date.now() >= deadline) void run()
    else tick()
  }

  onMounted(() => {
    tickTimer = window.setInterval(tick, 1000)
    document.addEventListener('visibilitychange', onVisibilityChange)
  })

  onBeforeUnmount(() => {
    disposed = true
    activeController?.abort()
    if (tickTimer !== undefined) window.clearInterval(tickTimer)
    document.removeEventListener('visibilitychange', onVisibilityChange)
  })

  watch(paused, reset)

  return { remainingSeconds, paused, reset, refreshNow: () => run(true) }
}
