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
  flex-wrap: wrap;
  min-height: 56px;
  overflow: hidden;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--bg-container);
  box-shadow: var(--shadow-panel);
}

.metric-rail__item {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  flex: 1 1 auto;
  gap: 7px;
  min-width: min(118px, 100%);
  max-width: 100%;
  padding: 11px 16px;
  border-left: 1px solid var(--divider);
}

.metric-rail__item:first-child { border-left: 0; }

.metric-rail__value {
  color: var(--text-primary);
  font-size: 20px;
  font-weight: 700;
  line-height: 1;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.metric-rail__value.is-accent { color: var(--color-accent); }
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
  flex-wrap: wrap;
  max-width: 100%;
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
