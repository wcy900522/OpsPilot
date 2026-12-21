import { computed, readonly, ref, watchEffect } from 'vue'

export type MotionMode = 'work' | 'demo' | 'reduced'
export type Theme = 'dark' | 'light'
export type Density = 'standard' | 'compact'
const themeKey = 'ich-ui-theme'
const densityKey = 'ich-ui-density'
const theme = ref<Theme>('dark')
const density = ref<Density>('standard')

function applyTheme(value: string | null) {
  const next = value === 'light' ? 'light' : 'dark'
  // Canvas option factories read computed CSS during reactive updates.
  document.documentElement.dataset.theme = next
  theme.value = next
}

function applyDensity(value: string | null) {
  density.value = value === 'compact' ? 'compact' : 'standard'
  document.documentElement.dataset.tableDensity = density.value
}

function persist(key: string, value: string) {
  try { localStorage.setItem(key, value) } catch { /* Retain the in-memory preference. */ }
}

function setTheme(value: Theme) {
  applyTheme(value)
  persist(themeKey, theme.value)
}

function setDensity(value: Density) {
  applyDensity(value)
  persist(densityKey, density.value)
}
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
  applyTheme(document.documentElement.dataset.theme ?? null)
  applyDensity(document.documentElement.dataset.tableDensity ?? null)
  try {
    applyTheme(localStorage.getItem(themeKey))
    applyDensity(localStorage.getItem(densityKey))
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
    if (event.storageArea !== window.localStorage) return
    if (event.key === themeKey || event.key === null) applyTheme(event.newValue)
    if (event.key === densityKey || event.key === null) applyDensity(event.newValue)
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
    persist(key, value)
  }
  return { theme: readonly(theme), setTheme, density: readonly(density), setDensity,
    now: readonly(now), mode: readonly(mode), systemReduced: readonly(systemReduced), motionEnabled, decorativeMotion, setMotionMode }
}
