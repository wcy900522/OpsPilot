<template>
  <div class="resource-actions">
    <!-- 一级操作：详情，直接进入资源详情页 -->
    <el-button link type="primary" @click.stop="emit('detail', resource)">
      <el-icon><View /></el-icon>
      <span>详情</span>
    </el-button>

    <!-- 统一操作入口：操作 ▼（所有生命周期操作收纳于此） -->
    <el-dropdown
      v-if="menuItems.length"
      trigger="click"
      placement="bottom-end"
      popper-class="resource-action-menu"
      @command="onCommand"
    >
      <el-button link type="primary" class="ra-trigger" @click.stop>
        <span>操作</span>
        <el-icon class="ra-caret"><ArrowDown /></el-icon>
      </el-button>
      <template #dropdown>
        <el-dropdown-menu>
          <el-dropdown-item
            v-for="item in menuItems"
            :key="item.key"
            :command="item.key"
            :divided="item.divided"
            :class="{ 'ra-danger': item.danger, 'ra-run': item.tone === 'run', 'ra-stop': item.tone === 'stop' }"
          >
            <el-icon><component :is="item.icon" /></el-icon>
            <span>{{ item.label }}</span>
          </el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import {
  ArrowDown, View, VideoPlay, VideoPause, RefreshRight,
  Monitor, Connection, PriceTag, Tickets,
} from '@element-plus/icons-vue'
import { usePermission } from '@/composables/usePermission'

/**
 * 统一资源操作列组件（ResourceActionDropdown）。
 *
 * 交互：`详情` 一级按钮 + `操作 ▼` 统一下拉入口，杜绝多个「...」。
 * 菜单项按资源类型动态生成（见下方 ACTION_REGISTRY），后续新增资源
 * 操作只需在注册表增加条目，无需改动任何列表页布局。
 *
 * 重要：菜单只暴露后端真实支持的操作（ECS 启/停/重启/删除、对账、
 * SSH/RDP 连接、标签）。其余云厂商 OpenAPI 尚未接入，不做占位项，
 * 避免出现「点了没反应 / 已拒绝执行」的空实现。
 */
const props = defineProps({
  resource: { type: Object, required: true },
})

const emit = defineEmits([
  'detail', 'start', 'stop', 'restart', 'reconcile',
  'ssh', 'rdp', 'tags',
])

const { can } = usePermission()

const rtype = computed(() =>
  String(props.resource.resource_type || '').toUpperCase(),
)
const status = computed(() =>
  String(props.resource.status || '').toLowerCase(),
)
const osType = computed(() =>
  String(props.resource.os_type || '').toLowerCase(),
)

const isCompute = computed(() => ['ECS', 'CVM'].includes(rtype.value))

/**
 * 声明式操作注册表。每一项：
 *   key      —— command 标识 / emit 事件名
 *   label    —— 菜单文案
 *   icon     —— 图标组件
 *   perm     —— 所需权限码（后端真实存在的 code，缺失则整项隐藏而非置灰）
 *   show     —— 依据当前资源(类型/状态/系统)决定是否展示
 *   divided  —— 是否在其上方加分隔线
 *   danger   —— 危险操作（红色）
 *   tone     —— 'run'(绿) | 'stop'(橙)，用于视觉区分
 */
const ACTION_REGISTRY = [
  {
    key: 'start', label: '启动实例', icon: VideoPlay, perm: 'cloud_resource:lifecycle',
    tone: 'run',
    show: () => isCompute.value && ['stopped', 'expired'].includes(status.value),
  },
  {
    key: 'stop', label: '停止实例', icon: VideoPause, perm: 'cloud_resource:lifecycle',
    tone: 'stop',
    show: () => isCompute.value && status.value === 'running',
  },
  {
    key: 'restart', label: '重启实例', icon: RefreshRight, perm: 'cloud_resource:lifecycle',
    show: () => isCompute.value && status.value === 'running',
  },
  {
    key: 'ssh', label: 'SSH 连接', icon: Monitor, perm: 'cloud_resource:view',
    divided: true,
    show: () => isCompute.value && osType.value !== 'windows',
  },
  {
    key: 'rdp', label: 'RDP 连接', icon: Connection, perm: 'cloud_resource:view',
    divided: true,
    show: () => isCompute.value && osType.value === 'windows',
  },
  {
    key: 'reconcile', label: '资源对账', icon: Tickets, perm: 'cloud_resource:view',
    divided: true,
    show: () => true,
  },
  {
    key: 'tags', label: '管理标签', icon: PriceTag, perm: 'cloud_resource:tag',
    show: () => true,
  },
]

// 无权限 → 菜单隐藏（不是置灰）
const menuItems = computed(() =>
  ACTION_REGISTRY.filter((a) => a.show() && can(a.perm)),
)

function onCommand(key) {
  emit(key, props.resource)
}
</script>

<style scoped>
.resource-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  white-space: nowrap;
}

.ra-trigger {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.ra-caret {
  font-size: 12px;
}
</style>

<style>
/* Glass 风格下拉（全局，作用于 popper） */
.resource-action-menu.el-popper {
  background: var(--glass-bg-strong);
  backdrop-filter: blur(var(--glass-blur));
  -webkit-backdrop-filter: blur(var(--glass-blur));
  border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow);
  border-radius: var(--radius-md);
}

.resource-action-menu .el-dropdown-menu {
  background: transparent;
  padding: 6px;
}

.resource-action-menu .el-dropdown-menu__item {
  border-radius: var(--radius-btn);
  color: var(--text-secondary);
  gap: 8px;
  padding: 8px 14px;
  margin: 1px 0;
}

.resource-action-menu .el-dropdown-menu__item:not(.is-disabled):hover {
  background: rgba(59, 130, 246, 0.08);
  color: var(--text-primary);
}

.resource-action-menu .el-dropdown-menu__item.ra-run:not(.is-disabled):hover {
  background: rgba(34, 197, 94, 0.1);
  color: var(--color-success);
}

.resource-action-menu .el-dropdown-menu__item.ra-stop:not(.is-disabled):hover {
  background: rgba(245, 158, 11, 0.1);
  color: var(--color-warning);
}

.resource-action-menu .el-dropdown-menu__item.ra-danger {
  color: var(--color-danger);
}

.resource-action-menu .el-dropdown-menu__item.ra-danger:not(.is-disabled):hover {
  background: rgba(239, 68, 68, 0.1);
  color: var(--color-danger);
}
</style>
