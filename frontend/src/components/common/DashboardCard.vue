<template>
  <div class="db-card">
    <div v-if="title || $slots.extra" class="db-card-header">
      <div class="db-card-title-group">
        <span class="section-title">{{ title }}</span>
        <span v-if="subtitle" class="db-card-subtitle text-muted">{{ subtitle }}</span>
      </div>
      <div v-if="$slots.extra" class="db-card-extra">
        <slot name="extra" />
      </div>
    </div>
    <div class="db-card-body" v-loading="loading">
      <slot />
    </div>
  </div>
</template>

<script setup>
defineProps({
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  loading: { type: Boolean, default: false },
})
</script>

<style scoped>
.db-card {
  position: relative;
  background: var(--panel);
  border: 1px solid var(--panel-border);
  border-radius: var(--radius);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  box-shadow: var(--shadow-card);
  overflow: hidden;
  height: 100%;
  display: flex;
  flex-direction: column;
  transition: border-color 0.25s ease, box-shadow 0.25s ease;
}
.db-card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--tech-cyan), var(--tech-purple), transparent);
  opacity: 0.6;
}
.db-card:hover {
  border-color: rgba(0, 212, 255, 0.35);
  box-shadow: var(--shadow-card), 0 0 24px rgba(0, 212, 255, 0.12);
}
.db-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  border-bottom: 1px solid var(--panel-border);
  flex-shrink: 0;
}
.db-card-title-group {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.db-card-subtitle {
  font-size: 12px;
  font-weight: 400;
  white-space: nowrap;
}
.db-card-extra {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.db-card-body {
  padding: 16px 20px;
  flex: 1;
  min-height: 0;
}
</style>
