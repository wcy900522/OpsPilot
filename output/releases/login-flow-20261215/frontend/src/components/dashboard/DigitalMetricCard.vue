<template>
  <button type="button" class="metric-card" :class="[`tone-${tone}`, {updated}]" :title="context" @click="$emit('select')">
    <span class="metric-icon"><el-icon><component :is="icon" /></el-icon></span>
    <span class="metric-copy"><small>{{ label }}</small><strong>{{ display || (value == null ? '—' : value.toLocaleString('zh-CN')) }}</strong></span>
    <span class="metric-context">{{ context }}</span>
  </button>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import type { DashboardTone } from '@/types/dashboard'

const props = withDefaults(defineProps<{
  label: string
  value: number | null
  display?: string
  context?: string
  tone?: DashboardTone
  icon: unknown
}>(), { display: '', context: '', tone: 'neutral' })

defineEmits<{ select: [] }>()

const updated = ref(false)
let timer: ReturnType<typeof setTimeout>
watch(() => props.value, (next, previous) => {
  if (next === previous || previous == null) return
  updated.value = true
  clearTimeout(timer)
  timer = setTimeout(() => {updated.value = false}, 800)
})
onBeforeUnmount(() => clearTimeout(timer))
</script>

<style scoped>
.metric-card {
  --metric-color: var(--text-tertiary);
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 7px;
  min-width: 0;
  min-height: 106px;
  padding: 13px 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--bg-container);
  color: var(--text-secondary);
  box-shadow: var(--shadow-panel);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color var(--motion-fast), background-color var(--motion-fast);
}
.metric-card:hover {
  border-color: color-mix(in srgb, var(--metric-color) 45%, var(--border-color));
  background: var(--bg-container-strong);
}
.metric-card.updated { background: var(--bg-elevated); border-color: var(--metric-color); }
.metric-icon {
  display: grid;
  grid-column: 2;
  grid-row: 1;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: var(--radius);
  color: var(--metric-color);
  background: color-mix(in srgb, currentColor 11%, transparent);
  font-size: 16px;
}
.metric-copy { display: grid; gap: 6px; grid-column: 1; grid-row: 1; min-width: 0; }
.metric-copy small { font-size: var(--font-size-caption); font-weight: 500; }
.metric-copy strong {
  color: var(--text-primary);
  font-size: 28px;
  font-weight: 600;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.metric-context {
  grid-column: 1 / -1;
  color: var(--text-tertiary);
  overflow: hidden;
  font-size: 12px;
  line-height: var(--line-height-body);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tone-danger { --metric-color: var(--color-danger); }
.tone-warning { --metric-color: var(--color-warning); }
.tone-success { --metric-color: var(--color-success); }
.tone-info { --metric-color: var(--color-primary); }
:is(.tone-danger, .tone-warning) strong { color: var(--metric-color); }
@media (min-width: 1651px) {
  .metric-card { padding: 12px; }
  .metric-icon { display: none; }
  .metric-copy { grid-column: 1 / -1; }
}
@media (max-width: 600px) {
  .metric-card { min-height: 110px; padding: 12px; }
  .metric-copy strong { font-size: 26px; }
}
</style>
