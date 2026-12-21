import { computed, readonly, ref, watchEffect } from 'vue'

export type MotionMode = 'work' | 'demo' | 'reduced'
const key = 'ich-ui-motion'
const mode = ref<MotionMode>('work')
const hidden = ref(false)
const now = ref(Date.now())
const systemReduced = ref(false)
let initialized = false
const motionEnabled = computed(() => mode.value !== 'reduced' && !systemReduced.value && !hidden.value)
const decorativeMotion = computed(() => motionEnabled.value && mode.value === 'demo')

export function initializeUiPreferences() {
  if (initialized) return
  initialized = true
  try {
    const saved = localStorage.getItem(key)
    if (['work', 'demo', 'reduced'].includes(saved || '')) mode.value = saved as MotionMode
  } catch { /* Storage may be disabled by browser policy. */ }
  const media = window.matchMedia('(prefers-reduced-motion: reduce)')
  systemReduced.value = media.matches
  hidden.value = document.hidden
  window.setInterval(() => {if(!document.hidden) now.value = Date.now()},15000)
  media.addEventListener('change', event => { systemReduced.value = event.matches })
  document.addEventListener('visibilitychange', () => { hidden.value = document.hidden;now.value = Date.now() })
  window.addEventListener('storage', event => {
    if (event.key === key && ['work', 'demo', 'reduced'].includes(event.newValue || '')) mode.value = event.newValue as MotionMode
  })
  watchEffect(() => {
    document.documentElement.dataset.motion = mode.value
    document.documentElement.dataset.motionActive = String(motionEnabled.value)
    document.documentElement.dataset.decorativeMotion = String(decorativeMotion.value)
  })
}

export function useUiPreferences() {
  const setMotionMode = (value: MotionMode) => {
    mode.value = value
    try { localStorage.setItem(key, value) } catch { /* Keep in-memory preference. */ }
  }
  return { now: readonly(now), mode: readonly(mode), systemReduced: readonly(systemReduced), motionEnabled, decorativeMotion, setMotionMode }
}
