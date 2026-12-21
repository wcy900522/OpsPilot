<template>
  <article class="dashboard-panel">
    <header class="dashboard-panel__header">
      <div class="dashboard-panel__heading">
        
        <h2>{{ title }}</h2>
        <p v-if="description">{{ description }}</p>
      </div>
      <div class="dashboard-panel__meta">
        <slot name="meta">{{ meta }}</slot>
        <slot name="actions" />
      </div>
    </header>
    <div class="dashboard-panel__body"><slot /></div>
  </article>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  title: string
  kicker?: string
  description?: string
  meta?: string
}>(), { kicker: '', description: '', meta: '' })
</script>

<style scoped>
.dashboard-panel__heading { min-width: 0; }
.dashboard-panel__heading p {
  max-width: 66ch;
  margin: 6px 0 0;
  color: var(--text-secondary);
  font-size: var(--font-size-caption);
  line-height: var(--line-height-body);
}
.dashboard-panel__meta {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--text-tertiary);
  font-size: var(--font-size-caption);
  white-space: nowrap;
}
.dashboard-panel__body { position: relative; min-height: 90px; }

@media (max-width: 720px) {
  .dashboard-panel__header { min-height: 0; padding: 17px; }
  .dashboard-panel__header {flex-wrap:wrap;gap:8px;}
  .dashboard-panel__meta {white-space:normal;}
}
</style>
