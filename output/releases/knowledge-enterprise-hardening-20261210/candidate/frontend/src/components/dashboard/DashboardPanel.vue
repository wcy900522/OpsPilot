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
.dashboard-panel {
  position: relative;
  min-width: 0;
  overflow: hidden;
  border: 1px solid color-mix(in srgb, var(--border-color) 72%, rgba(77, 203, 255, .26));
  background:
    radial-gradient(circle at 4% 0, rgba(57, 201, 145, .045), transparent 24%),
    linear-gradient(145deg, rgba(255, 255, 255, .014), transparent 42%),
    var(--bg-container);
  box-shadow: var(--shadow-panel), inset 0 1px 0 rgba(255, 255, 255, .025);
  transition: border-color var(--motion-slow) var(--ease-out), box-shadow var(--motion-slow) var(--ease-out);
}

.dashboard-panel::before {
  position: absolute;
  z-index: 2;
  top: 0;
  left: 0;
  width: 78px;
  height: 2px;
  background: linear-gradient(90deg, var(--color-success), rgba(77, 203, 255, .46), transparent);
  box-shadow: 0 0 14px rgba(57, 201, 145, .44);
  content: '';
}

.dashboard-panel::after {
  position: absolute;
  z-index: 2;
  inset: 5px;
  pointer-events: none;
  background:
    linear-gradient(90deg, rgba(77, 203, 255, .42), rgba(77, 203, 255, .42)) left top / 16px 1px no-repeat,
    linear-gradient(180deg, rgba(77, 203, 255, .42), rgba(77, 203, 255, .42)) left top / 1px 16px no-repeat,
    linear-gradient(90deg, rgba(77, 203, 255, .42), rgba(77, 203, 255, .42)) right top / 16px 1px no-repeat,
    linear-gradient(180deg, rgba(77, 203, 255, .42), rgba(77, 203, 255, .42)) right top / 1px 16px no-repeat,
    linear-gradient(90deg, rgba(77, 203, 255, .42), rgba(77, 203, 255, .42)) left bottom / 16px 1px no-repeat,
    linear-gradient(180deg, rgba(77, 203, 255, .42), rgba(77, 203, 255, .42)) left bottom / 1px 16px no-repeat,
    linear-gradient(90deg, rgba(77, 203, 255, .42), rgba(77, 203, 255, .42)) right bottom / 16px 1px no-repeat,
    linear-gradient(180deg, rgba(77, 203, 255, .42), rgba(77, 203, 255, .42)) right bottom / 1px 16px no-repeat;
  content: '';
  opacity: .68;
  transition: opacity var(--motion-slow) var(--ease-out);
}

.dashboard-panel:hover {
  border-color: color-mix(in srgb, var(--border-color) 52%, rgba(77, 203, 255, .42));
  box-shadow: 0 14px 34px rgba(2, 8, 18, .22), 0 0 24px rgba(77, 203, 255, .035), inset 0 1px 0 rgba(255, 255, 255, .035);
}

.dashboard-panel:hover::after { opacity: 1; }

.dashboard-panel__header {
  min-height: 68px;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 16px 18px 13px;
  border-bottom: 1px solid var(--divider);
  background: linear-gradient(90deg, rgba(57, 201, 145, .045), transparent 36%);
}

.dashboard-panel__heading { min-width: 0; }
.dashboard-panel__heading > span {
  color: var(--color-success);
  font: 700 var(--font-size-caption) var(--font-mono);
  letter-spacing: .145em;
  text-shadow: 0 0 13px rgba(57, 201, 145, .27);
}
.dashboard-panel__heading h2 {
  margin: 0;
  color: var(--text-primary);
  font-size: var(--font-size-panel-title);
  font-weight: 650;
  line-height: var(--line-height-compact);
  letter-spacing: -.02em;
}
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
