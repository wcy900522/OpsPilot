<template>
  <fieldset class="theme-control">
    <legend>外观主题</legend>
    <label v-for="item in themes" :key="item.value">
      <el-icon><component :is="item.icon" /></el-icon>
      {{ item.title }}
      <input type="radio" name="appearance" :value="item.value" :checked="theme === item.value" @change="setTheme(item.value)">
    </label>
  </fieldset>
</template>

<script setup lang="ts">
import { Moon, Sunny } from '@element-plus/icons-vue'
import { useUiPreferences } from '@/composables/useUiPreferences'

const { theme, setTheme } = useUiPreferences()
const themes = [
  { value: 'dark', title: 'Dark Intelligence', icon: Moon },
  { value: 'light', title: 'Enterprise Slate', icon: Sunny },
] as const
</script>

<style scoped>
.theme-control { min-width: 0; border: 0; }
legend { padding: 0 8px 6px; color: var(--text-tertiary); font-size: 13px; }
label { display: flex; align-items: center; gap: 10px; padding: 0 10px; min-height: 40px; border-radius: var(--radius); cursor: pointer; color: var(--text-primary); }
label:hover { background: var(--surface-hover); }
label:has(:checked) { background: var(--color-primary-soft); color: var(--color-primary-light); font-weight: 600; }
label:focus-within { outline: 2px solid var(--focus-color); }
input { margin-left: auto; accent-color: var(--color-primary); width: 16px; height: 16px; cursor: pointer; }
</style>
