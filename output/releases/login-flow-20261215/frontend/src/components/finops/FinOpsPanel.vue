<template>
  <article class="finops-panel">
    <header>
      <div><h2>{{ title }}</h2><p v-if="description">{{ description }}</p></div>
      <div class="panel-meta"><slot name="meta">{{ meta }}</slot><slot name="actions" /></div>
    </header>
    <div v-loading="loading" class="panel-body"><slot /></div>
  </article>
</template>
<script setup lang="ts">
withDefaults(defineProps<{title:string;kicker?:string;description?:string;meta?:string;loading?:boolean}>(),{kicker:'',description:'',meta:'',loading:false})
</script>
<style scoped>
.finops-panel header p {
  max-width: 68ch;
  margin: 6px 0 0;
  color: var(--text-secondary);
  font-size: var(--font-size-caption);
  line-height: var(--line-height-body);
  text-wrap: pretty;
}
.panel-meta {
  display: flex;
  align-items: center;
  gap: 11px;
  color: var(--text-tertiary);
  font-size: var(--font-size-caption);
  white-space: nowrap;
}
.panel-body { position: relative; min-height: 92px; }
@media (max-width: 700px) {
  .finops-panel > header { flex-wrap: wrap; gap: 8px; }
  .panel-meta { white-space: normal; }
}
</style>
