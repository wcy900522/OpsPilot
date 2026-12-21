<template>
  <template v-for="menu in menus" :key="menu.id">
    <el-sub-menu v-if="menu.children" :index="menu.id" :aria-label="menu.title">
      <template #title>
        <el-icon v-if="menu.icon"><component :is="getIcon(menu.icon)" /></el-icon>
        <span>{{ menu.title }}</span>
      </template>
      <MenuItemRenderer :menus="menu.children" />
    </el-sub-menu>

    <el-menu-item v-else :index="menu.id" :route="menu.path" :aria-label="menu.title">
      <el-icon v-if="menu.icon"><component :is="getIcon(menu.icon)" /></el-icon>
      <template #title>
        <span>{{ menu.title }}</span>
      </template>
    </el-menu-item>
  </template>
</template>

<script setup lang="ts">
import type { MenuItem } from '@/composables/useMenus'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

defineProps<{ menus: MenuItem[] }>()

const getIcon = (name: string) => ElementPlusIconsVue[name as keyof typeof ElementPlusIconsVue]
</script>
