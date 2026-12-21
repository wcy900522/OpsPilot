<!--
  StatCard — 科技风统计卡。
  Glowing icon orb, count-up animated value, entrance fade-up, hover lift.
  Pure CSS + a tiny rAF counter; no animation libs.
-->
<template>
  <div class="stat-card tech-card" :style="entranceStyle">
    <div class="stat-icon" :style="{ '--accent': accent }">
      <el-icon :size="24"><component :is="icon" /></el-icon>
      <span class="orb-ring"></span>
    </div>
    <div class="stat-body">
      <div class="stat-value">{{ display }}</div>
      <div class="stat-label">{{ label }}</div>
    </div>
    <div class="spark" :style="{ '--accent': accent }"></div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useUiPreferences } from '@/composables/useUiPreferences'

const props = defineProps({
  value: { type: Number, default: 0 },
  label: { type: String, default: '' },
  icon: { type: String, default: 'Coin' },
  accent: { type: String, default: '#59a4ff' },
  index: { type: Number, default: 0 },
})

const { decorativeMotion } = useUiPreferences()
const display = ref(props.value)

// Stagger entrance per card index.
const entranceStyle = computed(() => ({
  animationDelay: `${props.index * 80}ms`,
}))

let raf = null
function animateTo(target) {
  if (raf !== null) cancelAnimationFrame(raf)
  raf = null
  if (!decorativeMotion.value || target === display.value) {display.value=target;return}
  const from = display.value
  const duration = 900
  const start = performance.now()
  const step = (now) => {
    const t = Math.min(1, (now - start) / duration)
    // easeOutCubic
    const eased = 1 - Math.pow(1 - t, 3)
    display.value = Math.round(from + (target - from) * eased)
    if (t < 1) raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}

watch([() => props.value, decorativeMotion], ([value]) => animateTo(value))
onBeforeUnmount(() => {if (raf !== null) cancelAnimationFrame(raf)})
</script>

<style scoped>
.stat-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 20px;
  animation: fade-up 0.5s ease both;
}

.stat-icon {
  position: relative;
  width: 54px;
  height: 54px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--accent);
  background: radial-gradient(
    circle at 30% 30%,
    color-mix(in srgb, var(--accent) 30%, transparent),
    color-mix(in srgb, var(--accent) 8%, transparent)
  );
  box-shadow: 0 0 18px color-mix(in srgb, var(--accent) 35%, transparent),
    inset 0 0 12px color-mix(in srgb, var(--accent) 18%, transparent);
  flex-shrink: 0;
}
.orb-ring {
  position: absolute;
  inset: -4px;
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--accent) 45%, transparent);
  opacity: 0.6;
}
@media(prefers-reduced-motion:no-preference){html[data-decorative-motion="true"] .orb-ring{animation:pulse-glow 2.6s ease-in-out infinite}}
@keyframes pulse-glow{50%{opacity:.25}}

.stat-body {
  min-width: 0;
}
.stat-value {
  font-size: 30px;
  font-weight: 700;
  line-height: 1.05;
  color: var(--txt-strong);
  font-variant-numeric: tabular-nums;
}
.stat-label {
  color: var(--txt-muted);
  font-size: 13px;
  margin-top: 6px;
  letter-spacing: 0.3px;
}

.spark {
  display: none;
}
</style>
