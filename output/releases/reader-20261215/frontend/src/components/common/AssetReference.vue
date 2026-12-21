<template>
  <router-link v-if="valid && can('cloud_resource:view')" :to="{name:'Assets',query:{resource_id:String(resourceId)}}" class="asset-ref" :aria-label="`查看 CMDB 资产 #${resourceId}`">{{ label || `资产 #${resourceId}` }}</router-link>
  <span v-else>{{ label || (valid ? `资产 #${resourceId}` : '未关联资产') }}</span>
</template>
<script setup>
import { computed } from 'vue'
import { usePermission } from '@/composables/usePermission'
const props=defineProps({resourceId:Number, label:String})
const {can}=usePermission()
const valid=computed(()=>Number.isSafeInteger(props.resourceId) && props.resourceId>0)
</script>
<style scoped>
.asset-ref{color:var(--color-primary-light);overflow-wrap:anywhere;text-underline-offset:3px}.asset-ref:focus-visible{outline:2px solid var(--color-primary)}
</style>
