<template>
  <component :is="as" class="list-filter-bar" :class="{ 'list-filter-bar--nested': nested }"
    :role="nested && as !== 'form' ? 'group' : 'search'" :aria-label="label">
    <slot />
    <div v-if="$slots.actions" class="list-filter-actions"><slot name="actions" /></div>
    <slot name="extra" />
  </component>
</template>

<script setup>
defineProps({
  as: { type: String, default: 'div' },
  label: { type: String, default: '列表筛选' },
  nested: Boolean,
})
</script>
