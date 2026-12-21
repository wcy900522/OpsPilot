<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="page-header">
          <h1>{{ title }}</h1>
        </div>
      </template>
      <el-empty description="功能正在开发中..." :image-size="200" />
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()

const title = computed(() => {
  return route.meta?.title as string || '页面'
})
</script>

<style scoped lang="less">
.page-container {
  .page-header {
    h1 {
      font-size: 24px;
      font-weight: 600;
      color: var(--text-primary);
      margin: 0;
    }
  }
}
</style>
