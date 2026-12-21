<template>
  <header class="finops-page-header">
    <div class="header-mark" aria-hidden="true"><span>FO</span></div>
    <div class="header-copy">
      <span class="kicker">FINOPS COST OPERATIONS</span>
      <h1>{{ title }}</h1>
      <p>{{ subtitle }}</p>
    </div>
    <div class="header-context">
      <span class="live-state" :class="{missing:!observedAt}"><i />{{ observedAt ? '成本事实已读取' : '等待成本数据' }}</span>
      <span>观测 {{ observedTime(observedAt) }}</span>
    </div>
    <div class="header-actions"><slot name="actions" /></div>
    <div v-if="$slots.filters" class="header-filters"><slot name="filters" /></div>
  </header>
</template>

<script setup lang="ts">
import { observedTime } from '@/utils/finops-format'

defineProps<{ title: string; subtitle: string; observedAt?: string | null }>()
</script>

<style scoped>
.finops-page-header { position:relative; display:grid; grid-template-columns:auto minmax(320px,1fr) auto auto; align-items:center; gap:16px 22px; padding:20px 22px 18px; border:1px solid color-mix(in srgb,var(--border-color) 76%,rgba(77,203,255,.25)); background:radial-gradient(circle at 78% -18%,rgba(57,201,145,.16),transparent 33%),radial-gradient(circle at 12% 120%,rgba(77,203,255,.1),transparent 35%),repeating-linear-gradient(90deg,transparent 0 79px,rgba(77,203,255,.018) 79px 80px),linear-gradient(135deg,rgba(255,255,255,.018),transparent 52%),var(--bg-container); box-shadow:var(--shadow-panel),inset 0 1px 0 rgba(255,255,255,.035),0 0 28px rgba(57,201,145,.025); overflow:hidden; }
.finops-page-header::before,.finops-page-header::after { position:absolute; height:2px; content:''; }.finops-page-header::before { top:0; left:0; width:116px; background:linear-gradient(90deg,var(--color-success),transparent); box-shadow:0 0 16px rgba(57,201,145,.48); }.finops-page-header::after { right:0; bottom:0; width:104px; background:linear-gradient(90deg,transparent,var(--color-accent)); box-shadow:0 0 14px rgba(77,203,255,.36); }
.header-mark { position:relative; width:56px; height:56px; display:grid; place-items:center; border:1px solid rgba(57,201,145,.36); color:var(--color-success); background:radial-gradient(circle,rgba(57,201,145,.14),rgba(57,201,145,.045)); box-shadow:inset 0 0 18px rgba(57,201,145,.06),0 0 18px rgba(57,201,145,.06); clip-path:polygon(0 0,78% 0,100% 22%,100% 100%,22% 100%,0 78%); font:700 var(--font-size-caption) var(--font-mono); letter-spacing:.06em; }
.header-mark::before,.header-mark::after{position:absolute;content:'';pointer-events:none}.header-mark::before{inset:7px;border:1px solid rgba(57,201,145,.16)}.header-mark::after{left:8px;right:8px;bottom:7px;height:1px;background:repeating-linear-gradient(90deg,var(--color-success) 0 4px,transparent 4px 7px);box-shadow:0 0 8px rgba(57,201,145,.35)}
.header-copy { min-width:0; }.kicker { color:var(--color-success); font:700 var(--font-size-caption) var(--font-mono); letter-spacing:.15em; text-shadow:0 0 14px rgba(57,201,145,.25); }.header-copy h1 { position:relative; margin:4px 0 0; padding-bottom:3px; color:var(--text-primary); font-size:var(--font-size-page-title); line-height:var(--line-height-compact); letter-spacing:-.035em; text-wrap:balance; }.header-copy h1::after{position:absolute;left:0;bottom:0;width:84px;height:1px;background:linear-gradient(90deg,var(--color-success) 0 42%,transparent 42% 48%,var(--color-accent) 48% 72%,transparent 72%);box-shadow:0 0 9px rgba(57,201,145,.3);content:''}.header-copy p { max-width:76ch; margin:5px 0 0; color:var(--text-secondary); font-size:var(--font-size-body); line-height:var(--line-height-body); text-wrap:pretty; }
.header-context { display:grid; justify-items:end; gap:7px; color:var(--text-tertiary); font:var(--font-size-caption) var(--font-mono); }.live-state { padding:5px 9px; border:1px solid rgba(57,201,145,.16); color:var(--text-secondary); background:rgba(57,201,145,.055); }.live-state i { display:inline-block; width:7px; height:7px; margin-right:8px; border-radius:50%; background:var(--color-success); box-shadow:0 0 10px rgba(57,201,145,.9); }
.header-actions { display:flex; align-items:center; justify-content:flex-end; gap:9px; }.header-actions :deep(.el-button),.header-actions :deep(.el-input__wrapper){min-height:38px}.header-filters { grid-column:1/-1; padding-top:15px; border-top:1px solid var(--divider); }
@media(max-width:1100px){.finops-page-header{grid-template-columns:auto 1fr auto}.header-context{display:none}.header-actions{grid-column:3}}@media(max-width:720px){.finops-page-header{grid-template-columns:auto 1fr;padding:17px}.header-actions{grid-column:1/-1;justify-content:flex-start;flex-wrap:wrap}.header-mark{width:48px;height:48px}.header-copy p{display:none}}

.header-mark,.kicker{display:none}.finops-page-header{grid-template-columns:minmax(0,1fr) auto auto;padding:0 0 16px;border:0;border-bottom:1px solid var(--border-color);background:transparent;box-shadow:none;border-radius:0}.header-copy h1{margin:0}.finops-page-header::before,.finops-page-header::after,.header-copy h1::after{display:none}.live-state.missing i{background:var(--text-tertiary);box-shadow:none}
@media(max-width:1100px){.finops-page-header{grid-template-columns:1fr auto}.header-actions{grid-column:2}}
@media(max-width:720px){.finops-page-header{grid-template-columns:minmax(0,1fr);padding:0 0 16px}.header-actions{grid-column:1;max-width:100%}.header-actions :deep(.el-date-editor){width:170px}.header-copy p{display:block;font-size:13px}}
</style>
