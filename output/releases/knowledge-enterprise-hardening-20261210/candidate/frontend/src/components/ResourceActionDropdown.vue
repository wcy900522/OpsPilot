<template>
  <TableActions :actions="actions" />
</template>

<script setup>
import { computed } from 'vue'
import {
  View, VideoPlay, VideoPause, RefreshRight,
  Monitor, Connection, PriceTag, Tickets,
} from '@element-plus/icons-vue'
import TableActions from '@/components/common/TableActions.vue'
import { usePermission } from '@/composables/usePermission'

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

const ACTION_REGISTRY = [
  {
    key: 'start', label: '启动实例', icon: VideoPlay, perm: 'cloud_resource:lifecycle',
    type: 'success',
    show: () => isCompute.value && ['stopped', 'expired'].includes(status.value),
  },
  {
    key: 'stop', label: '停止实例', icon: VideoPause, perm: 'cloud_resource:lifecycle',
    type: 'warning',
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

const actions = computed(() => [
  { key: 'detail', label: '详情', icon: View, onClick: () => emit('detail', props.resource) },
  ...ACTION_REGISTRY.filter(action => action.show() && can(action.perm)).map(action => ({
    ...action,
    show: true,
    onClick: () => emit(action.key, props.resource),
  })),
])
</script>
