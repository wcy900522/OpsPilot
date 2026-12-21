<template>
  <article class="finops-metric" :class="[`tone-${tone}`, { featured }]">
    <div class="metric-head"><span>{{ label }}</span><slot name="badge" /></div>
    <strong :title="value">{{ value }}</strong><button v-if="value !== '—'" class="copy-value" type="button" :aria-label="`复制${label}完整值`" @click="copyValue">复制</button>
    <p>{{ hint }}</p>
  </article>
</template>
<script setup lang="ts">
import { ElMessage } from 'element-plus'
import type { FinOpsTone } from '@/types/finops-dashboard'
const props = withDefaults(defineProps<{ label:string; value:string; hint:string; tone?:FinOpsTone; featured?:boolean }>(),{tone:'neutral',featured:false})
async function copyValue(){try{await navigator.clipboard.writeText(props.value);ElMessage.success('已复制完整值')}catch{ElMessage.info('请选中数值后复制')}}
</script>
<style scoped>
.finops-metric {
  --signal: var(--text-tertiary);
  position: relative;
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  min-height: 142px;
  gap: 10px;
  padding: 16px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--bg-container);
  box-shadow: var(--shadow-panel);
}
.metric-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding-right: 34px;
  color: var(--text-secondary);
  font-size: var(--font-size-caption);
  font-weight: 500;
}
.metric-head > span:first-child::before {
  content: '';
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 8px;
  border-radius: 50%;
  background: var(--signal);
  vertical-align: 2px;
}
.finops-metric strong {
  color: var(--text-primary);
  font: 600 clamp(20px, 11cqw, 34px)/1.35 var(--font-sans);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
  user-select: all;
}
.finops-metric p {
  margin: auto 0 0;
  color: var(--text-tertiary);
  font-size: var(--font-size-caption);
  line-height: var(--line-height-body);
}
.tone-primary { --signal: var(--color-primary); }
.tone-success { --signal: var(--color-success); }
.tone-warning { --signal: var(--color-warning); }
.tone-danger { --signal: var(--color-danger); }
.copy-value {
  position: absolute;
  top: 13px;
  right: 10px;
  padding: 3px;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 12px;
}
.copy-value:hover { color: var(--color-primary-light); }
</style>
