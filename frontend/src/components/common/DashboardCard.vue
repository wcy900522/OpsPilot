<template>
  <div class="dash-card">
    <div v-if="title || $slots.extra" class="dash-card-header">
      <div class="dash-card-title-group">
        <span class="dash-card-kicker"></span>
        <div class="dash-card-copy">
          <span class="dash-card-title">{{ title }}</span>
          <span v-if="subtitle" class="dash-card-subtitle">{{ subtitle }}</span>
        </div>
      </div>
      <div v-if="$slots.extra" class="dash-card-extra">
        <slot name="extra" />
      </div>
    </div>
    <div class="dash-card-body" v-loading="loading">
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
.dash-card {
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.034), transparent 130px),
    var(--bg-container);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  height: 100%;
  box-shadow: var(--shadow-sm);
  transition: border-color 0.2s ease, box-shadow 0.2s ease, background 0.2s ease;
}

.dash-card:hover {
  border-color: rgba(138, 180, 255, 0.34);
  box-shadow: var(--shadow-md);
}

.dash-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 60px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--divider);
  flex-shrink: 0;
  background: rgba(255, 255, 255, 0.016);
}

.dash-card-title-group {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.dash-card-kicker {
  width: 3px;
  height: 28px;
  border-radius: 999px;
  background: linear-gradient(180deg, var(--color-primary-light), var(--color-accent));
  flex-shrink: 0;
}

.dash-card-copy {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.dash-card-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.2;
}

.dash-card-subtitle {
  font-size: 12px;
  color: var(--text-tertiary);
  white-space: nowrap;
}

.dash-card-extra {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.dash-card-body {
  padding: 16px;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}
</style>
