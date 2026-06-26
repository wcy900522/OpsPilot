<template>
  <div class="scard tech-card" :style="entranceStyle" @click="$emit('click')">
    <div class="scard-icon" :style="{ '--accent': accent }">
      <el-icon :size="22"><component :is="icon" /></el-icon>
      <span class="orb-ring"></span>
    </div>
    <div class="scard-body">
      <div class="scard-value">{{ display }}</div>
      <div class="scard-label">{{ label }}</div>
      <div v-if="trendLabel" class="scard-trend" :class="trendClass">
        <el-icon v-if="trend > 0"><ArrowUp /></el-icon>
        <el-icon v-else-if="trend < 0"><ArrowDown /></el-icon>
        <span>{{ trendLabel }}</span>
      </div>
    </div>
    <div class="scard-spark" :style="{ '--accent': accent }"></div>
    <div v-if="badge" class="scard-badge" :class="badgeType">{{ badge }}</div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ArrowDown, ArrowUp } from '@element-plus/icons-vue'

const props = defineProps({
  value:      { type: Number, default: 0 },
  label:      { type: String, default: '' },
  icon:       { type: String, default: 'Coin' },
  accent:     { type: String, default: '#00d4ff' },
  index:      { type: Number, default: 0 },
  trend:      { type: Number, default: 0 },
  trendLabel: { type: String, default: '' },
  badge:      { type: [String, Number], default: '' },
  badgeType:  { type: String, default: 'info' },
})

defineEmits(['click'])

const display = ref(0)

const entranceStyle = computed(() => ({ animationDelay: `${props.index * 70}ms` }))

const trendClass = computed(() => {
  if (props.trend > 0) return 'trend-up'
  if (props.trend < 0) return 'trend-down'
  return 'trend-flat'
})

let raf = null
function animateTo(target) {
  cancelAnimationFrame(raf)
  const from = display.value
  const duration = 900
  const start = performance.now()
  const step = (now) => {
    const t = Math.min(1, (now - start) / duration)
    const eased = 1 - Math.pow(1 - t, 3)
    display.value = Math.round(from + (target - from) * eased)
    if (t < 1) raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}

onMounted(() => animateTo(props.value))
watch(() => props.value, (v) => animateTo(v))
</script>

<style scoped>
.scard {
  position: relative;
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 18px 20px;
  animation: fade-up 0.5s ease both;
  cursor: default;
  overflow: hidden;
}
.scard-icon {
  position: relative;
  width: 50px;
  height: 50px;
  border-radius: 13px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--accent);
  background: radial-gradient(
    circle at 30% 30%,
    color-mix(in srgb, var(--accent) 28%, transparent),
    color-mix(in srgb, var(--accent) 7%, transparent)
  );
  box-shadow: 0 0 16px color-mix(in srgb, var(--accent) 30%, transparent),
    inset 0 0 10px color-mix(in srgb, var(--accent) 15%, transparent);
  flex-shrink: 0;
}
.orb-ring {
  position: absolute;
  inset: -3px;
  border-radius: 15px;
  border: 1px solid color-mix(in srgb, var(--accent) 40%, transparent);
  opacity: 0.6;
  animation: pulse-glow 2.6s ease-in-out infinite;
}
.scard-body {
  min-width: 0;
  flex: 1;
}
.scard-value {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--txt-strong);
  font-variant-numeric: tabular-nums;
  text-shadow: 0 0 16px rgba(0, 212, 255, 0.2);
}
.scard-label {
  color: var(--txt-muted);
  font-size: 12px;
  margin-top: 4px;
  letter-spacing: 0.3px;
}
.scard-trend {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: 11px;
  margin-top: 4px;
  border-radius: 4px;
  padding: 1px 5px;
}
.trend-up   { color: #52c41a; background: rgba(82, 196, 26, 0.1); }
.trend-down { color: #ff4d4f; background: rgba(255, 77, 79, 0.1); }
.trend-flat { color: var(--txt-muted); }

.scard-spark {
  position: absolute;
  right: -28px;
  bottom: -28px;
  width: 100px;
  height: 100px;
  border-radius: 50%;
  background: radial-gradient(circle, var(--accent), transparent 70%);
  opacity: 0.1;
  pointer-events: none;
}
.scard-badge {
  position: absolute;
  top: 10px;
  right: 10px;
  font-size: 11px;
  font-weight: 700;
  padding: 1px 7px;
  border-radius: 10px;
}
.scard-badge.danger  { background: rgba(255, 77, 79, 0.18); color: #ff4d4f; }
.scard-badge.warning { background: rgba(250, 173, 20, 0.18); color: #faad14; }
.scard-badge.info    { background: rgba(120, 160, 255, 0.14); color: var(--txt-muted); }
</style>
