<template>
  <div class="stat-card" :style="{ '--stat-accent': color }" @click="$emit('click')">
    <div class="stat-header">
      <div class="stat-icon" :style="{ background: `${color}18` }">
        <el-icon :size="20" :style="{ color }"><component :is="icon" /></el-icon>
      </div>
      <div v-if="badge" class="stat-badge" :class="`badge-${badgeType}`">{{ badge }}</div>
    </div>
    <div class="stat-body">
      <div class="stat-value">{{ display }}</div>
      <div class="stat-label">{{ label }}</div>
      <div v-if="trend !== 0" class="stat-trend" :class="`trend-${trend > 0 ? 'up' : 'down'}`">
        <el-icon :size="14"><component :is="trend > 0 ? 'ArrowUp' : 'ArrowDown'" /></el-icon>
        <span>{{ Math.abs(trend) }}%</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ArrowUp, ArrowDown } from '@element-plus/icons-vue'

const props = defineProps({
  value: { type: Number, default: 0 },
  label: { type: String, default: '' },
  icon: { type: String, default: 'Coin' },
  color: { type: String, default: '#4dcbff' },
  trend: { type: Number, default: 0 },
  badge: { type: [String, Number], default: '' },
  badgeType: { type: String, default: 'info' },
})

defineEmits(['click'])

const display = ref(0)

let raf = null
function animateTo(target) {
  cancelAnimationFrame(raf)
  const from = display.value
  const duration = 800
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
.stat-card {
  position: relative;
  background: var(--bg-container);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  padding: 14px 16px;
  cursor: pointer;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.18s ease, background 0.2s ease;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 108px;
  overflow: hidden;
  box-shadow: var(--shadow-panel);
}

.stat-card::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 2px;
  background: var(--stat-accent);
  opacity: 0.92;
  box-shadow: 0 0 12px color-mix(in srgb, var(--stat-accent) 32%, transparent);
}

.stat-card::after {
  content: '';
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: var(--surface-highlight);
  pointer-events: none;
}

.stat-card:hover {
  border-color: color-mix(in srgb, var(--stat-accent) 52%, transparent);
  background-color: var(--bg-container-strong);
  box-shadow: var(--shadow-panel), 0 0 18px color-mix(in srgb, var(--stat-accent) 8%, transparent);
}

.stat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.stat-icon {
  width: 34px;
  height: 34px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border: 1px solid color-mix(in srgb, var(--stat-accent) 26%, transparent);
  box-shadow: 0 0 14px color-mix(in srgb, var(--stat-accent) 10%, transparent);
}

.stat-badge {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
}

.badge-danger { background-color: rgba(240, 93, 94, 0.18); color: var(--color-danger); }
.badge-warning { background-color: rgba(245, 176, 65, 0.18); color: var(--color-warning); }
.badge-info { background-color: rgba(77, 203, 255, 0.14); color: var(--color-primary-light); }

.stat-body {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-value {
  font-size: 27px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1;
  font-variant-numeric: tabular-nums;
}

.stat-label {
  font-size: 12px;
  color: var(--text-tertiary);
  font-weight: 600;
}

.stat-trend {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 4px;
  width: fit-content;
}

.trend-up {
  color: var(--color-success);
  background-color: rgba(32, 201, 151, 0.14);
}

.trend-down {
  color: var(--color-danger);
  background-color: rgba(240, 93, 94, 0.14);
}
</style>
