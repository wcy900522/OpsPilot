<template>
  <p v-if="!allowed">当前账号无权查看应用。</p>
  <p v-else-if="loading" role="status">正在读取应用归属…</p>
  <div v-else-if="error" role="alert">{{ error }} <el-button link @click="loadData">重试</el-button></div>
  <template v-else>
    <ul v-if="rows.length" class="application-links">
      <li v-for="app in rows" :key="app.id">
        <router-link :to="{ name: 'Environments', query: { app_id: app.id } }">{{ app.name }} · {{ app.code }}</router-link>
      </li>
    </ul>
    <p v-else>当前权限范围内没有已确认的应用绑定。</p>
    <ListPagination v-if="total > query.page_size" :page="query.page" :page-size="query.page_size" :total="total" :show-sizes="false" @page-change="changePage" />
  </template>
</template>

<script setup>
import { computed, watch } from 'vue'
import { useListQuery } from '@/composables/useListQuery'
import { usePermission } from '@/composables/usePermission'
import { getResourceApplications } from '@/api/resources'
import ListPagination from '@/components/common/ListPagination.vue'

const props = defineProps({ resourceId: { type: Number, required: true } })
const { can } = usePermission()
const allowed = computed(() => can('app:read') && can('cloud_resource:view'))
const { query, rows, total, loading, error, loadData, changePage } = useListQuery(
  params => allowed.value ? getResourceApplications(props.resourceId, params) : { items: [], total: 0 },
)
watch([() => props.resourceId, allowed], () => changePage(1), { immediate: true })
</script>

<style scoped>
.application-links { display: grid; gap: 8px; padding-inline-start: 20px; overflow-wrap: anywhere; }
.application-links a { color: var(--color-primary-light); text-underline-offset: 3px; }
</style>
