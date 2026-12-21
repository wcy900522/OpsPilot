<template>
  <el-select class="motion-control" :model-value="mode" aria-label="视觉动效" @change="setMotionMode">
    <el-option label="工作模式" value="work" />
    <el-option label="演示模式" value="demo" />
    <el-option label="减少动态效果" value="reduced" />
  </el-select>
  <span v-if="systemReduced" class="motion-system-note">系统已减少动态效果</span>
</template>
<script setup lang="ts">
import { useUiPreferences } from '@/composables/useUiPreferences'
const { mode, systemReduced, setMotionMode } = useUiPreferences()
</script>
<style scoped>
.motion-control{width:142px;flex-shrink:0}.motion-system-note{color:var(--text-secondary);font-size:12px}
</style>
