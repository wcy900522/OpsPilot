<template>
  <div class="table-actions">
    <!-- 内联主操作（数量固定，行高一致，不换行） -->
    <el-button
      v-for="action in inlineActions"
      :key="action.key"
      class="ta-btn"
      :type="action.type || 'default'"
      :link="action.link !== false"
      :disabled="action.disabled"
      :loading="action.loading"
      @click.stop="run(action)"
    >
      <el-icon v-if="action.icon" class="ta-btn-icon"><component :is="action.icon" /></el-icon>
      <span>{{ action.label }}</span>
    </el-button>

    <!-- 更多操作：统一「操作 ▼」入口，避免按钮横铺，杜绝纯图标歧义 -->
    <el-dropdown
      v-if="moreActions.length"
      trigger="click"
      placement="bottom-end"
      popper-class="ta-menu-popper"
      @command="onCommand"
    >
      <el-button class="ta-more" link type="primary" @click.stop>
        <span>操作</span>
        <el-icon class="ta-caret"><ArrowDown /></el-icon>
      </el-button>
      <template #dropdown>
        <el-dropdown-menu class="ta-menu">
          <el-dropdown-item
            v-for="action in moreActions"
            :key="action.key"
            :command="action"
            :disabled="action.disabled"
            :divided="action.divided"
            :class="{ 'ta-item-danger': action.type === 'danger' }"
          >
            <el-icon v-if="action.icon" class="ta-item-icon"><component :is="action.icon" /></el-icon>
            <span>{{ action.label }}</span>
          </el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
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
 *   - pinned  : true 时强制内联，不进入下拉
 *   - confirm : 传入文案则点击前弹出确认框
 *   - type    : 'primary' | 'success' | 'warning' | 'danger' | 'info'
 */
const props = defineProps({
  actions: { type: Array, default: () => [] },
  // 内联展示的最大主操作数（其余收进 ··· 下拉）
  max: { type: Number, default: 1 },
})

const visibleActions = computed(() =>
  props.actions
    .filter((a) => a && a.show !== false)
    .map((a, i) => ({ ...a, key: a.key ?? `${a.label}-${i}` })),
)

const pinned = computed(() => visibleActions.value.filter((a) => a.pinned))
const unpinned = computed(() => visibleActions.value.filter((a) => !a.pinned))

const inlineActions = computed(() => {
  const all = visibleActions.value
  // 操作很少时（≤ max+1）全部内联，绝不为一两个操作开 ··· 下拉。
  // 这样避免出现「编辑 ···」这种下拉里只藏一个操作的尴尬情况。
  if (all.length <= props.max + 1) {
    return all
  }
  const slots = Math.max(0, props.max - pinned.value.length)
  return [...pinned.value, ...unpinned.value.slice(0, slots)]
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
  gap: 4px;
  white-space: nowrap;
}

.ta-btn {
  height: 30px;
  padding: 0 8px;
  font-size: 13px;
}

.ta-btn-icon {
  margin-right: 4px;
}

.ta-more {
  height: 30px;
  padding: 0 6px;
  font-size: 13px;
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.ta-caret {
  font-size: 12px;
}

.ta-item-icon {
  margin-right: 8px;
  font-size: 14px;
}
</style>

<style>
/* 「操作 ▼」下拉浮层 —— Glass 风格，与 ResourceActionDropdown 统一 */
.ta-menu-popper.el-popper {
  background: var(--glass-bg-strong);
  backdrop-filter: blur(var(--glass-blur));
  -webkit-backdrop-filter: blur(var(--glass-blur));
  border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow);
  border-radius: var(--radius-md);
}

.ta-menu-popper .el-dropdown-menu {
  background: transparent;
  padding: 6px;
}

.ta-menu-popper .el-dropdown-menu__item {
  border-radius: var(--radius-btn);
  color: var(--text-secondary);
  padding: 8px 14px;
  margin: 1px 0;
}

.ta-menu-popper .el-dropdown-menu__item:not(.is-disabled):hover {
  background: rgba(77, 203, 255, 0.065);
  color: var(--text-primary);
}

.ta-menu-popper .el-dropdown-menu__item.ta-item-danger {
  color: var(--color-danger);
}

.ta-menu-popper .el-dropdown-menu__item.ta-item-danger:not(.is-disabled):hover {
  background: rgba(239, 68, 68, 0.1);
  color: var(--color-danger);
}
</style>
