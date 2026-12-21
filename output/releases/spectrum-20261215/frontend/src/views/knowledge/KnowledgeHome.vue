<template>
  <main class="knowledge-page">
    <header class="kc-header">
      <div>
        <h1>文档与知识库</h1>
        <p>查找团队运维手册、系统资料与故障处理经验。</p>
      </div>
      <div class="kc-header-actions">
        <el-button v-if="overview.capabilities.space_create" @click="spaceDialog = true">新建知识空间</el-button>
        <el-button v-if="overview.capabilities.write" type="primary" :icon="Plus" @click="router.push('/knowledge/documents/new')">新建文档</el-button>
      </div>
    </header>
    <el-alert v-if="error" title="首页加载失败，请重试" type="error" :closable="false" show-icon>
      <el-button link @click="load">重试</el-button>
    </el-alert>
    <form class="kc-search" role="search" @submit.prevent="search">
      <el-input v-model="query" :prefix-icon="Search" clearable size="large" aria-label="搜索知识库"
        placeholder="搜索运维手册、系统配置、故障现象、错误代码或技术关键词" />
      <el-button native-type="submit" size="large" :disabled="!query.trim()">搜索</el-button>
    </form>
    <section class="kc-stats" aria-label="知识库统计">
      <div><span>知识空间</span><b>{{ overview.stats.spaces ?? '—' }}</b></div>
      <div><span>已发布文档</span><b>{{ overview.stats.published ?? '—' }}</b></div>
      <div><span>本月更新</span><b>{{ overview.stats.updated_this_month ?? '—' }}</b></div>
      <router-link to="/knowledge/governance" title="进入知识治理">
        <span>待复核文档 <el-icon><ArrowRight /></el-icon></span>
        <b :class="{ 'review-due': overview.stats.review_due > 0 }">{{ overview.stats.review_due ?? '—' }}</b>
      </router-link>
    </section>
    <div v-if="!error" class="kc-content-grid">
      <div class="kc-primary-column">
        <section class="kc-section">
          <div class="section-heading">
            <h2>知识空间</h2>
            <router-link to="/knowledge/spaces">查看全部 <el-icon><ArrowRight /></el-icon></router-link>
          </div>
          <el-skeleton v-if="loading" :rows="1" animated />
          <div v-else-if="overview.spaces.length" class="space-grid">
            <router-link v-for="space in overview.spaces" :key="space.id" class="space-row" :to="`/knowledge/spaces/${space.id}`">
              <span class="space-icon"><el-icon><component :is="icons[space.icon] || Collection" /></el-icon></span>
              <span class="space-text">
                <strong>{{ space.name }}</strong>
                <small v-if="space.description || space.team">{{ space.description || space.team }}</small>
              </span>
              <span class="space-count">已发布 {{ space.document_count }} 篇</span>
              <el-icon><ArrowRight /></el-icon>
            </router-link>
          </div>
          <div v-else class="kc-empty">
            <el-icon><Collection /></el-icon>暂无可访问的知识空间
            <el-button v-if="overview.capabilities.space_create" link type="primary" @click="spaceDialog = true">创建知识空间</el-button>
          </div>
        </section>
        <section class="kc-section">
          <div class="section-heading">
            <h2>最近更新</h2>
            <router-link to="/knowledge/documents">全部文档 <el-icon><ArrowRight /></el-icon></router-link>
          </div>
          <DocumentRows :items="overview.updated" :loading="loading" />
        </section>
      </div>
      <aside class="kc-aside">
        <section class="kc-section">
          <h2>最近访问</h2>
          <DocumentRows v-if="loading || overview.recent.length" compact recent :items="overview.recent" :loading="loading" />
          <div v-else class="kc-empty"><el-icon><Clock /></el-icon>暂无最近访问记录</div>
        </section>
        <section class="kc-section kc-favorites">
          <h2>我的收藏</h2>
          <DocumentRows v-if="loading || overview.favorites.length" compact :items="overview.favorites" :loading="loading" />
          <div v-else class="kc-empty">
            <el-icon><Star /></el-icon>
            <div>暂无收藏文档<small>收藏常用运维手册，便于快速访问。</small></div>
          </div>
        </section>
        <section class="kc-section">
          <div class="section-heading">
            <h2>文档模板</h2>
            <router-link to="/knowledge/templates">全部模板 <el-icon><ArrowRight /></el-icon></router-link>
          </div>
          <div class="template-grid">
            <router-link v-for="tpl in overview.templates" :key="tpl.id" class="template-link"
              :to="overview.capabilities.write ? { path: '/knowledge/documents/new', query: { template: String(tpl.id) } } : '/knowledge/templates'">
              <el-icon><component :is="templateIcons[tpl.document_type] || Document" /></el-icon>
              <span>{{ tpl.name }}</span>
            </router-link>
          </div>
        </section>
      </aside>
    </div>
    <el-dialog v-model="spaceDialog" title="新建知识空间" width="520px">
      <el-form label-position="top">
        <el-form-item label="空间名称"><el-input v-model="spaceForm.name" maxlength="120" placeholder="如：平台工程、支付系统" /></el-form-item>
        <el-form-item label="团队 / 领域"><el-input v-model="spaceForm.team" maxlength="120" placeholder="如：SRE、业务系统名称" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="spaceForm.description" type="textarea" maxlength="4000" /></el-form-item>
        <el-form-item label="可见范围">
          <el-radio-group v-model="spaceForm.visibility">
            <el-radio value="private">仅空间成员（默认）</el-radio>
            <el-radio value="platform">平台可读（显式开放）</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="spaceDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!spaceForm.name.trim()" @click="create">创建</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowRight, Box, Clock, Collection, Document, FolderOpened, Plus, Reading, RefreshLeft, Search, Setting, Star, Tools } from '@element-plus/icons-vue'
import * as api from '@/api/knowledge'
import DocumentRows from '@/components/knowledge/KnowledgeDocumentRows.vue'

const router = useRouter()
const loading = ref(true)
const error = ref(false)
const saving = ref(false)
const query = ref('')
const spaceDialog = ref(false)
const icons = { Collection, Document, FolderOpened, Reading, Tools, Box }
const templateIcons = { deployment: Box, incident: Tools, change: Setting, postmortem: RefreshLeft }
const overview = ref({ stats: {}, spaces: [], updated: [], recent: [], favorites: [], templates: [], capabilities: {} })
const spaceForm = reactive({ name: '', team: '', description: '', visibility: 'private', icon: 'Collection' })

async function load() {
  loading.value = true
  error.value = false
  try {
    overview.value = await api.getOverview()
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

function search() {
  const term = query.value.trim()
  if (term) router.push({ path: '/knowledge/search', query: { q: term } })
}

async function create() {
  saving.value = true
  try {
    const space = await api.createSpace(spaceForm)
    spaceDialog.value = false
    ElMessage.success('知识空间已创建')
    router.push(`/knowledge/spaces/${space.id}`)
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.knowledge-page { color: var(--text-primary); min-height: 100%; container-type: inline-size; }
.kc-header, .section-heading, .kc-stats > * { display: flex; align-items: center; justify-content: space-between; gap: var(--spacing-sm); }
.kc-header { flex-wrap: wrap; margin-bottom: var(--spacing-md); }
.kc-header h1 { margin: 0 0 4px; font-size: var(--font-size-page-title); line-height: 1.3; }
.kc-header p { margin: 0; color: var(--text-secondary); font-size: var(--font-size-caption); }
.kc-search { display: flex; gap: var(--spacing-sm); margin-bottom: var(--spacing); }
.kc-search .el-input { min-width: 0; flex: 1; }
.kc-search :deep(.el-input__wrapper) { background: var(--bg-container); border-radius: var(--radius-btn); }
.kc-search :deep(.el-input__wrapper:hover) { border-color: var(--color-primary); }
.kc-stats, .kc-content-grid, .kc-primary-column, .kc-aside, .space-grid, .template-grid { display: grid; }
.kc-stats { grid-template-columns: repeat(4,minmax(0,1fr)); gap: var(--spacing); margin-bottom: 20px; }
.kc-stats > *, .kc-section { border: 1px solid var(--border-color); background: var(--bg-container); border-radius: var(--radius-md); min-width: 0; }
.kc-stats > * { padding: 10px var(--spacing-md); }
.kc-stats span, .section-heading a { display: flex; align-items: center; gap: 4px; font-size: 13px; color: var(--text-secondary); }
.kc-stats b { font-size: 24px; line-height: 1.4; font-weight: 600; font-variant-numeric: tabular-nums; }
.review-due { color: var(--color-warning); }
.kc-content-grid { grid-template-columns: minmax(0,2fr) minmax(320px,1fr); gap: var(--spacing-lg); align-items: start; }
.kc-primary-column, .kc-aside { gap: 20px; min-width: 0; grid-template-columns: minmax(0,1fr); }
.kc-section { padding: var(--spacing-md); }
.kc-section h2 { margin: 0; font-size: 16px; line-height: 24px; }
.kc-section > h2, .section-heading { margin-bottom: var(--spacing); }
.knowledge-page a { text-decoration: none; }
.kc-stats a, .space-row, .template-link { color: inherit; transition: background .15s, border-color .15s; }
.kc-stats a:hover, .space-row:hover, .template-link:hover { border-color: var(--color-primary); background: var(--bg-container-strong); }
.section-heading a:hover, .kc-stats a:hover span, .space-row:hover strong, .template-link:hover { color: var(--color-primary); }
.space-grid { grid-template-columns: repeat(auto-fit,minmax(min(100%,320px),1fr)); gap: var(--spacing); }
.space-row, .template-link, .kc-empty { display: flex; align-items: center; gap: var(--spacing); min-width: 0; font-size: 13px; }
.space-row, .template-link { border: 1px solid var(--divider); border-radius: var(--radius-btn); background: var(--surface-muted); padding: var(--spacing); }
.space-icon { display: grid; place-items: center; width: 36px; height: 36px; border-radius: var(--radius-btn); background: var(--color-primary-soft); color: var(--color-primary); font-size: 18px; flex: none; }
.space-text { flex: 1; min-width: 0; }
.space-text strong, .space-text small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.space-text strong { font-size: 14px; }
.space-count, .space-row > .el-icon, .kc-empty, .knowledge-page small { color: var(--text-secondary); }
.space-count, .knowledge-page small { font-size: 12px; }
.knowledge-page small { display: block; margin-top: 4px; }
.kc-empty { min-height: 68px; flex-wrap: wrap; border-top: 1px solid var(--divider); padding-top: var(--spacing); }
.kc-empty > .el-icon { font-size: 18px; color: var(--text-tertiary); }
.template-grid { grid-template-columns: repeat(2,minmax(0,1fr)); gap: var(--spacing-sm); }
.template-link { gap: var(--spacing-sm); overflow-wrap: anywhere; padding: 10px; }
.template-link .el-icon { font-size: 16px; color: var(--color-primary); flex: none; }
.kc-section :deep(.kc-doc-row) { min-width: 0; padding: 12px 0; }
.kc-section :deep(.kc-doc-row:last-child) { padding-bottom: 0; }
.kc-section :deep(.kc-doc-row:hover) { background: var(--surface-muted); }
.kc-section :deep(.kc-doc-text strong) { font-size: 14px; line-height: 1.5; }
.kc-section :deep(.kc-doc-text p) { font-size: 13px; overflow-wrap: anywhere; }
.kc-section :deep(.kc-doc-meta) { font-size: 12px; color: var(--text-secondary); overflow-wrap: anywhere; }
.kc-section :deep(.kc-doc-icon) { color: var(--color-primary); }
@container (max-width: 840px) {
  .kc-content-grid { grid-template-columns: minmax(0,1fr); }
}
@container (max-width: 680px) {
  .kc-stats { grid-template-columns: repeat(2,minmax(0,1fr)); gap: var(--spacing-sm); }
  .kc-stats > * { padding: 8px 10px; }
  .kc-header { gap: var(--spacing); }
  .space-row { flex-wrap: wrap; gap: var(--spacing-sm); }
  .space-text { flex-basis: 100px; }
}
@container (max-width: 360px) {
  .kc-stats > * { flex-direction: column; align-items: start; gap: 0; }
  .template-link { padding: 8px; gap: 4px; }
}
</style>
