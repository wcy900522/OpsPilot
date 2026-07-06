<template>
  <template v-for="menu in menus" :key="menu.path">
    <!-- 有子菜单的组 -->
    <el-sub-menu v-if="menu.children && menu.children.length > 0" :index="menu.path">
      <template #title>
        <el-icon v-if="menu.icon"><component :is="getIcon(menu.icon)" /></el-icon>
        <span>{{ menu.title }}</span>
      </template>
      <MenuItemRenderer :menus="menu.children" />
    </el-sub-menu>

    <!-- 单个菜单项 -->
    <el-menu-item v-else :index="menu.path">
      <template #title>
        <el-icon v-if="menu.icon"><component :is="getIcon(menu.icon)" /></el-icon>
        <span>{{ menu.title }}</span>
      </template>
    </el-menu-item>
  </template>
</template>

<script setup lang="ts">
import { defineProps, onMounted } from 'vue'
import type { MenuItem } from '@/composables/useMenus'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

const props = defineProps<{
  menus: MenuItem[]
}>()

/**
 * 根据icon名称获取Element Plus icon组件
 */
const getIcon = (iconName: string) => {
  return (ElementPlusIconsVue as Record<string, any>)[iconName] || null
}

onMounted(() => {
  if (import.meta.env.DEV) {
    console.log('[MenuItemRenderer] menu total:', props.menus.length)
    props.menus.forEach((m, i) => {
      console.log(`  ${i}. ${m.title} (children=${m.children?.length || 0})`)
    })
  }
})
</script>

<style scoped lang="less">
</style>
