<template>
  <nav class="list-pagination" aria-label="列表分页">
    <span v-if="showTotal" class="list-pagination__total">共 {{ total == null ? '—' : total }} 条</span>
    <el-pagination
      :current-page="page" :page-size="pageSize" :page-sizes="pageSizes"
      :total="total ?? 0" :disabled="disabled" :pager-count="compact ? 5 : 7"
      :size="compact ? 'small' : 'default'" :layout="layout" background
      @update:current-page="$emit('update:page', $event)"
      @update:page-size="$emit('update:pageSize', $event)"
      @current-change="$emit('page-change', $event)"
      @size-change="$emit('size-change', $event)"
    />
  </nav>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({
  page: { type: Number, default: 1 },
  pageSize: { type: Number, default: 20 },
  pageSizes: { type: Array, default: () => [10, 20, 50, 100, 200] },
  total: { type: Number, default: 0 },
  disabled: Boolean,
  showTotal: Boolean,
  showSizes: { type: Boolean, default: true },
  jumper: Boolean,
})
defineEmits(['update:page', 'update:pageSize', 'page-change', 'size-change'])

const media = window.matchMedia('(max-width: 760px)')
const compact = ref(media.matches)
const layout = computed(() => [
  props.showSizes && 'sizes',
  'prev', 'pager', 'next',
  props.jumper && !compact.value && 'jumper',
].filter(Boolean).join(', '))

function onChange(event) {
  compact.value = event.matches
}

onMounted(() => media.addEventListener('change', onChange))
onBeforeUnmount(() => media.removeEventListener('change', onChange))
</script>

<style scoped>
.list-pagination {
  display: flex;
  flex: 1 1 auto;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 16px;
  min-width: 0;
}

.list-pagination__total {
  font-size: 13px;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
}

.list-pagination :deep(.el-pagination) {
  flex-wrap: wrap;
  gap: 6px;
  max-width: 100%;
  margin: 0 0 0 auto;
  padding: 0;
}
</style>
