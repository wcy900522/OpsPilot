<template>
  <el-skeleton v-if="loading" :rows="compact ? 3 : 6" animated />
  <el-empty v-else-if="!items?.length" description="暂无可访问的文档" :image-size="compact ? 45 : 70" />
  <div v-else class="kc-doc-rows" :class="{compact}">
    <router-link v-for="item in items" :key="item.id" :to="`/knowledge/documents/${item.id}`" class="kc-doc-row">
      <el-icon class="kc-doc-icon"><Document /></el-icon>
      <div class="kc-doc-text">
        <strong><KnowledgeHighlight :text="item.title" :query="query" /></strong>
        <p v-if="!compact && item.snippet"><KnowledgeHighlight :text="item.snippet" :query="query" /></p>
        <div class="kc-doc-meta">
          <span>{{ item.space_name }}</span>
          <span>{{ types[item.document_type] || '通用文档' }}</span>
          <span v-if="recent && item.visited_at">访问于 {{ time(item.visited_at) }}</span>
          <span v-else>{{ recent ? '更新于 ' : '' }}{{ time(item.updated_at) }}</span>
          <el-tag v-if="item.status !== 'published'" size="small" type="info">{{ states[item.status] }}</el-tag>
        </div>
      </div>
      <el-icon class="kc-row-arrow"><ArrowRight /></el-icon>
    </router-link>
  </div>
</template>
<script setup>
import { Document,ArrowRight } from '@element-plus/icons-vue'
import KnowledgeHighlight from './KnowledgeHighlight.vue'
import { types,states,time } from './shared'
defineProps({items:Array,compact:Boolean,recent:Boolean,loading:Boolean,query:{type:String,default:''}})
defineEmits(['open'])
</script>
<style scoped>
.kc-doc-row{display:flex;gap:12px;align-items:flex-start;padding:17px 2px;border-top:1px solid var(--divider);color:var(--text-primary);text-decoration:none}.kc-doc-row:hover strong{color:var(--color-primary)}.kc-doc-icon{margin-top:3px;font-size:17px;color:var(--text-tertiary);flex:none}.kc-doc-text{flex:1;min-width:0}.kc-doc-text strong{font-size:14px;font-weight:600;overflow-wrap:anywhere}.kc-doc-text p{font-size:12px;line-height:1.7;color:var(--text-secondary);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;margin:6px 0}.kc-doc-meta{display:flex;gap:9px;flex-wrap:wrap;color:var(--text-tertiary);font-size:11px;margin-top:7px}.kc-row-arrow{margin-top:5px;color:var(--text-tertiary);font-size:13px}.compact .kc-doc-row{padding:11px 0;gap:9px}.compact .kc-doc-text strong{font-size:12px}.compact .kc-doc-meta{font-size:10px;gap:7px}.compact .kc-doc-meta span:nth-child(2){display:none}
</style>
