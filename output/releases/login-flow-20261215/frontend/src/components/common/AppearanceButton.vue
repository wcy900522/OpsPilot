<template>
  <button type="button" class="appearance-button" :aria-label="label" :title="label"
    @click="setTheme(theme === 'light' ? 'dark' : 'light')">
    <el-icon aria-hidden="true"><Moon v-if="theme === 'light'" /><Sunny v-else /></el-icon>
  </button>
</template>

<script setup>
import { computed } from 'vue'
import { Moon, Sunny } from '@element-plus/icons-vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
const { theme, setTheme } = useUiPreferences()
const label = computed(() => theme.value === 'light' ? '切换到深色主题' : '切换到浅色主题')
</script>

<style scoped>
.appearance-button {
  display: inline-grid;
  place-items: center;
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--text-primary);
  font-size: 20px;
  cursor: pointer;
  transition: background-color var(--motion-fast), color var(--motion-fast);
}
.appearance-button:is(:hover, :focus-visible) {
  background-color: color-mix(in srgb, currentColor 10%, transparent);
}
.appearance-button:focus-visible { outline: 2px solid currentColor; outline-offset: -3px; }
</style>
