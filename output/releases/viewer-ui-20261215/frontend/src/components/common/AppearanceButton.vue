<template>
  <el-popover trigger="click" placement="bottom-end" :width="236">
    <template #reference>
      <el-button class="appearance-button" circle :icon="theme === 'light' ? Sunny : Moon" aria-label="外观主题" title="外观主题" />
    </template>
    <ThemeControl />
  </el-popover>
</template>

<script setup>
import { Moon, Sunny } from '@element-plus/icons-vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
import ThemeControl from './ThemeControl.vue'
const { theme } = useUiPreferences()
</script>

<style scoped>
.appearance-button { width: 40px; height: 40px; flex-shrink: 0; }
</style>
