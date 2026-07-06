<template>
  <div class="page-header">
    <div class="ph-icon-wrap" v-if="icon" :style="{ '--ph-accent': accent }">
      <el-icon :size="20"><component :is="icon" /></el-icon>
    </div>
    <div class="ph-text">
      <h2 class="ph-title">{{ title }}</h2>
      <p v-if="description" class="ph-desc text-muted">{{ description }}</p>
    </div>
    <div v-if="$slots.actions" class="ph-actions">
      <slot name="actions" />
    </div>
  </div>
</template>

<script setup>
defineProps({
  title:       { type: String, required: true },
  description: { type: String, default: '' },
  icon:        { type: String, default: '' },
  accent:      { type: String, default: '#59a4ff' },
})
</script>

<style scoped>
.page-header {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 20px;
  padding: 16px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.034), transparent 120px),
    var(--bg-container);
}
.ph-icon-wrap {
  width: 42px;
  height: 42px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ph-accent, #59a4ff);
  background: color-mix(in srgb, var(--ph-accent, #59a4ff) 14%, transparent);
  border: 1px solid color-mix(in srgb, var(--ph-accent, #59a4ff) 30%, transparent);
  flex-shrink: 0;
}
.ph-text {
  flex: 1;
  min-width: 0;
}
.ph-title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: var(--txt-strong);
  letter-spacing: 0;
}
.ph-desc {
  margin: 3px 0 0;
  font-size: 13px;
}
.ph-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
</style>
