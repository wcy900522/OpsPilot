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
  gap: 12px;
  min-height: 52px;
  padding: 0 0 14px;
  border-bottom: 1px solid var(--divider);
  flex-wrap: wrap;
}
.ph-icon-wrap {
  width: 34px;
  height: 34px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ph-accent, #59a4ff);
  background: color-mix(in srgb, var(--ph-accent, #59a4ff) 14%, transparent);
  border: 1px solid color-mix(in srgb, var(--ph-accent, #59a4ff) 24%, transparent);
  flex-shrink: 0;
  box-shadow: 0 0 16px color-mix(in srgb, var(--ph-accent, #59a4ff) 11%, transparent);
}
.ph-text {
  flex: 1;
  min-width: 0;
}
.ph-title {
  margin: 0;
  font-size: var(--font-size-page-title);
  font-weight: 700;
  color: var(--txt-strong);
  letter-spacing: 0;
}
.ph-desc {
  margin: 2px 0 0;
  font-size: 13px;
}
.ph-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  min-width: 0;
  max-width: 100%;
}
.ph-actions :deep(.el-button + .el-button) { margin-left: 0; }

@media (max-width: 640px) {
  .ph-actions { width: 100%; justify-content: flex-end; }
}
</style>
