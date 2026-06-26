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
      <el-icon :size="28" style="color: #52c41a"><CircleCheck /></el-icon>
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
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: rgba(120, 160, 255, 0.04);
  transition: background 0.2s, border-color 0.2s, transform 0.15s;
}
.risk-item.clickable {
  cursor: pointer;
}
.risk-item.clickable:hover {
  background: rgba(120, 160, 255, 0.1);
  transform: translateX(3px);
}
.risk-item.level-danger  { border-color: rgba(255, 77, 79, 0.2); }
.risk-item.level-warning { border-color: rgba(250, 173, 20, 0.2); }
.risk-item.level-info    { border-color: var(--panel-border); }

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
.icon-danger  { background: rgba(255, 77, 79, 0.15); color: #ff4d4f; }
.icon-warning { background: rgba(250, 173, 20, 0.15); color: #faad14; }
.icon-info    { background: rgba(120, 160, 255, 0.12); color: var(--txt-muted); }

.risk-meta {
  min-width: 0;
}
.risk-label {
  font-size: 13px;
  color: var(--txt);
  white-space: nowrap;
}
.risk-desc {
  font-size: 11px;
  margin-top: 2px;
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
.val-danger  { color: #ff4d4f; }
.val-warning { color: #faad14; }
.val-info    { color: var(--txt-muted); }

.risk-arrow { font-size: 14px; }

.risk-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 24px;
  color: var(--txt-muted);
  font-size: 13px;
}
</style>
