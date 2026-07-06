<template>
  <div class="risk-card-list">
    <div
      v-for="item in items"
      :key="item.key"
      class="risk-item"
      :class="[`level-${item.level || 'info'}`, { clickable: !!item.route }]"
      @click="item.route && $router.push(item.route)"
    >
      <div class="risk-left">
        <div class="risk-icon-wrap" :class="`icon-${item.level || 'info'}`">
          <el-icon :size="16"><component :is="item.icon || 'Warning'" /></el-icon>
        </div>
        <div class="risk-meta">
          <div class="risk-label">{{ item.label }}</div>
          <div v-if="item.desc" class="risk-desc text-muted">{{ item.desc }}</div>
        </div>
      </div>
      <div class="risk-right">
        <span class="risk-value" :class="`val-${item.level || 'info'}`">
          {{ item.value ?? '—' }}
        </span>
        <el-icon v-if="item.route" class="risk-arrow text-muted"><ArrowRight /></el-icon>
      </div>
    </div>
    <div v-if="!items.length" class="risk-empty">
      <el-icon :size="28" style="color: var(--color-success)"><CircleCheck /></el-icon>
      <span>暂无风险资产</span>
    </div>
  </div>
</template>

<script setup>
import { ArrowRight, CircleCheck } from '@element-plus/icons-vue'

defineProps({
  items: {
    type: Array,
    default: () => [],
  },
})
</script>

<style scoped>
.risk-card-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.risk-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-radius: 8px;
  border: 1px solid var(--border-color);
  background: var(--surface-muted);
  transition: background 0.2s, border-color 0.2s, transform 0.15s;
}

.risk-item.clickable {
  cursor: pointer;
}

.risk-item.clickable:hover {
  background: rgba(79, 140, 255, 0.08);
  border-color: rgba(138, 180, 255, 0.34);
  transform: translateX(2px);
}

.risk-item.level-danger  { border-color: rgba(240, 93, 94, 0.34); }
.risk-item.level-warning { border-color: rgba(245, 176, 65, 0.34); }
.risk-item.level-info    { border-color: var(--border-color); }

.risk-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.risk-icon-wrap {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.icon-danger  { background: rgba(255, 107, 107, 0.14); color: var(--color-danger); }
.icon-warning { background: rgba(243, 182, 75, 0.14); color: var(--color-warning); }
.icon-info    { background: rgba(79, 140, 255, 0.14); color: var(--color-primary-light); }

.risk-meta {
  min-width: 0;
}

.risk-label {
  font-size: 13px;
  color: var(--text-primary);
  white-space: nowrap;
  font-weight: 500;
}

.risk-desc {
  font-size: 12px;
  margin-top: 2px;
  color: var(--text-tertiary);
}

.risk-right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.risk-value {
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.val-danger  { color: var(--color-danger); }
.val-warning { color: var(--color-warning); }
.val-info    { color: var(--text-tertiary); }

.risk-arrow { font-size: 14px; color: var(--text-tertiary); }

.risk-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 24px;
  color: var(--color-success);
  font-size: 13px;
}
</style>
