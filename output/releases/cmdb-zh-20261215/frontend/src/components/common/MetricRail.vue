<template>
  <div class="metric-rail">
    <div v-for="item in items" :key="item.key || item.label" class="metric-rail__item">
      <span class="metric-rail__value" :class="item.tone ? `is-${item.tone}` : ''">{{ item.value }}</span>
      <span class="metric-rail__label">{{ item.label }}</span>
    </div>
    <div v-if="$slots.actions" class="metric-rail__actions">
      <slot name="actions" />
    </div>
  </div>
</template>

<script setup>
defineProps({
  items: { type: Array, default: () => [] },
})
</script>

<style scoped>
.metric-rail {
  position: relative;
  display: flex;
  align-items: stretch;
  min-height: 56px;
  overflow: hidden;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--bg-container);
  box-shadow: var(--shadow-panel);
}

.metric-rail::after {
  content: '';
  position: absolute;
  inset: 0 auto auto 0;
  width: 88px;
  height: 1px;
  background: var(--color-accent);
  box-shadow: 0 0 10px rgba(77, 203, 255, 0.46);
}

.metric-rail__item {
  display: flex;
  align-items: baseline;
  gap: 7px;
  min-width: 118px;
  padding: 11px 16px;
  border-left: 1px solid var(--divider);
  transition: background var(--motion-fast) var(--ease-out);
}

.metric-rail__item:hover { background: rgba(77, 203, 255, 0.035); }

.metric-rail__item:first-child { border-left: 0; }

.metric-rail__value {
  color: var(--text-primary);
  font-size: 20px;
  font-weight: 700;
  line-height: 1;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.metric-rail__value.is-accent { color: var(--color-accent); text-shadow: 0 0 14px rgba(77, 203, 255, 0.22); }
.metric-rail__value.is-success { color: var(--color-success); }
.metric-rail__value.is-warning { color: var(--color-warning); }
.metric-rail__value.is-danger { color: var(--color-danger); }

.metric-rail__label {
  color: var(--text-tertiary);
  font-size: 12px;
  white-space: nowrap;
}

.metric-rail__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  padding: 9px 12px;
  border-left: 1px solid var(--divider);
}

@media (max-width: 760px) {
  .metric-rail { flex-wrap: wrap; }
  .metric-rail__item { flex: 1 1 50%; border-bottom: 1px solid var(--divider); }
  .metric-rail__actions { width: 100%; border-left: 0; }
}
</style>
