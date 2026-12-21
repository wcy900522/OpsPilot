<template>
  <div class="table-actions">
    <slot>
      <el-button
        v-for="action in inlineActions"
        :key="action.key"
        :type="action.type || 'primary'"
        :link="action.link !== false"
        :disabled="action.disabled"
        :loading="action.loading"
        @click.stop="run(action)"
      >
        <span>{{ action.label }}</span>
      </el-button>

      <el-dropdown
        v-if="moreActions.length"
        trigger="click"
        placement="bottom-end"
        popper-class="ta-menu-popper"
        @command="onCommand"
      >
        <el-button class="ta-more" link type="primary" @click.stop>
          <span class="ta-more-label">
            更多
            <el-icon class="ta-caret" aria-hidden="true"><ArrowDown /></el-icon>
          </span>
        </el-button>
        <template #dropdown>
          <el-dropdown-menu class="ta-menu">
            <el-dropdown-item
              v-for="action in moreActions"
              :key="action.key"
              :command="action"
              :disabled="action.disabled || action.loading"
              :divided="action.divided"
              :class="[action.type && `ta-item-${action.type}`]"
            >
              <el-icon v-if="action.icon" class="ta-item-icon" aria-hidden="true"><component :is="action.icon" /></el-icon>
              <span>{{ action.label }}</span>
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </slot>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { ElMessageBox } from 'element-plus'
import { ArrowDown } from '@element-plus/icons-vue'

/**
 * 统一的表格操作列组件：主操作内联 + 更多操作下拉。
 *
 * action 结构：
 *   { label, icon?, onClick, type?, show?, pinned?, disabled?, loading?,
 *     divided?, confirm?, confirmTitle? }
 *   - show    : false 时隐藏该操作（默认 true）
 *   - pinned  : true 时优先占用内联位置
 *   - confirm : 传入文案则点击前弹出确认框
 *   - type    : 'primary' | 'success' | 'warning' | 'danger' | 'info'
 */
const props = defineProps({
  actions: { type: Array, default: () => [] },
  max: { type: Number, default: 1 },
})

const visibleActions = computed(() =>
  props.actions
    .filter((a) => a && a.show !== false)
    .map((a, i) => ({ ...a, key: a.key ?? `${a.label}-${i}` })),
)

const inlineActions = computed(() => {
  const actions = visibleActions.value
  const prioritized = [...actions.filter(action => action.pinned), ...actions.filter(action => !action.pinned)]
  return prioritized.slice(0, Math.min(2, Math.max(0, props.max)))
})

const moreActions = computed(() => {
  const inlineKeys = new Set(inlineActions.value.map((a) => a.key))
  return visibleActions.value.filter((a) => !inlineKeys.has(a.key))
})

async function run(action) {
  if (action.disabled || action.loading) return
  if (action.confirm) {
    try {
      await ElMessageBox.confirm(action.confirm, action.confirmTitle || '确认操作', {
        type: action.type === 'danger' ? 'warning' : 'info',
        confirmButtonText: '确定',
        cancelButtonText: '取消',
      })
    } catch {
      return
    }
  }
  action.onClick?.(action)
}

function onCommand(action) {
  run(action)
}
</script>

<style scoped>
.table-actions {
  display: inline-flex;
  align-items: center;
  vertical-align: middle;
  gap: 14px;
  white-space: nowrap;
}

.table-actions :deep(.el-button) {
  flex: none;
  height: 32px;
  min-width: 44px;
  margin: 0;
  font-size: 13px;
}

.table-actions :deep(.el-button:is(.is-link, .is-text)) {
  --table-action-color: var(--color-primary-light);
  padding-inline: 6px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--table-action-color);
  box-shadow: none;
}

.table-actions :deep(.el-button--danger:is(.is-link, .is-text)) {
  --table-action-color: var(--color-danger);
}

.table-actions :deep(.el-button--warning:is(.is-link, .is-text)) {
  --table-action-color: var(--color-warning);
}

.table-actions :deep(.el-button--success:is(.is-link, .is-text)) {
  --table-action-color: var(--color-success);
}

.table-actions :deep(.el-button:is(.is-link, .is-text):not(:disabled, .is-disabled, .is-loading):is(:hover, [aria-expanded="true"])) {
  background: color-mix(in srgb, var(--table-action-color) 12%, transparent);
  color: var(--table-action-color);
}

.table-actions :deep(.el-button:is(.is-link, .is-text):not(:disabled, .is-disabled, .is-loading):active) {
  background: color-mix(in srgb, var(--table-action-color) 22%, transparent);
}

.table-actions :deep(.el-button:focus-visible) {
  outline: 2px solid var(--table-action-color, var(--color-primary));
  outline-offset: -2px;
}

.table-actions :deep(.el-button:is(.is-link, .is-text):is(:disabled, .is-disabled):not(.is-loading)) {
  background: transparent;
  color: var(--text-disabled);
}

.ta-more-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.ta-caret {
  font-size: 11px;
}
</style>

<style>
.ta-menu-popper.el-popper {
  background: var(--bg-container-strong);
  border: 1px solid var(--border-color);
  box-shadow: var(--shadow-panel);
  border-radius: var(--radius-md);
}

.ta-menu-popper .el-dropdown-menu {
  min-width: 136px;
  padding: 5px;
  background: transparent;
}

.ta-menu-popper .el-dropdown-menu__item {
  gap: 8px;
  min-height: 32px;
  border-radius: var(--radius-btn);
  padding: 4px 10px;
}

.ta-menu-popper .el-dropdown-menu__item:not(.is-disabled) {
  color: var(--text-secondary);
}

.ta-menu-popper .el-dropdown-menu__item:not(.is-disabled):is(:hover, :focus) {
  background: var(--color-primary-soft);
  color: var(--text-primary);
}

.ta-menu-popper .el-dropdown-menu__item:not(.is-disabled):active {
  background: color-mix(in srgb, var(--color-primary) 22%, transparent);
}

.ta-menu-popper .el-dropdown-menu__item:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: -2px;
}

.ta-menu-popper .el-dropdown-menu__item.is-disabled {
  background: transparent;
  color: var(--text-disabled);
}

.ta-menu-popper .el-dropdown-menu__item.ta-item-danger:not(.is-disabled) {
  color: var(--color-danger);
}

.ta-menu-popper .el-dropdown-menu__item.ta-item-success:not(.is-disabled) {
  color: var(--color-success);
}

.ta-menu-popper .el-dropdown-menu__item.ta-item-warning:not(.is-disabled) {
  color: var(--color-warning);
}

.ta-menu-popper .ta-item-icon {
  margin: 0;
}
</style>
