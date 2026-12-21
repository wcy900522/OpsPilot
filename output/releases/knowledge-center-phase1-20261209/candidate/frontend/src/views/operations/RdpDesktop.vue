<template>
  <main class="rdp-page">
    <PageHeader title="Windows 远程桌面" icon="Monitor">
      <template #actions><el-button :icon="Back" @click="router.push({name:'OpsResources'})">主机工作台</el-button></template>
    </PageHeader>
    <QueryFeedback :state="query" />
    <section v-if="info">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="主机">{{ info.host }}</el-descriptions-item>
        <el-descriptions-item label="RDP 端口">{{ info.port }}</el-descriptions-item>
        <el-descriptions-item label="登录账号">{{ info.username }}</el-descriptions-item>
        <el-descriptions-item label="浏览器网关">{{ info.browser_url ? '已配置' : '未配置' }}</el-descriptions-item>
      </el-descriptions>
      <div class="rdp-actions">
        <el-button v-if="info.browser_url" type="primary" :icon="Monitor" @click="opened = !opened">{{ opened ? '关闭桌面视图' : '打开浏览器桌面' }}</el-button>
        <el-button :icon="Download" :loading="downloading" @click="download">下载 .rdp 文件</el-button>
        <a v-if="info.browser_url" :href="info.browser_url" target="_blank" rel="noopener noreferrer">在新窗口打开网关</a>
      </div>
      <iframe v-if="opened && info.browser_url" :src="info.browser_url" title="Windows 远程桌面会话" referrerpolicy="no-referrer" allowfullscreen />
    </section>
    <el-alert v-if="detailError" :closable="false" type="warning" :title="detailError" />
  </main>
</template>

<script setup>
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Back, Download, Monitor } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import request from '@/api/request'
import PageHeader from '@/components/common/PageHeader.vue'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import { useAuthStore } from '@/stores/auth'

const route = useRoute(), router = useRouter(), auth = useAuthStore()
const info = ref(null), opened = ref(false), downloading = ref(false), detailError = ref('')
const query = usePageQuery()
let version = 0
watch([() => route.params.resourceId, () => auth.user?.id, () => auth.user?.role,
  () => auth.user?.permissions?.join(',')], ([id]) => {
  version++
  query.clear('desktop'); info.value = null; opened.value = false; downloading.value = false; detailError.value = ''
  if (route.name !== 'OpsRdpDesktop') return
  if (typeof id !== 'string' || !/^[1-9]\d*$/.test(id) || !Number.isSafeInteger(Number(id))) {
    detailError.value = '主机标识无效'; return
  }
  query.run('desktop', async current => {
    detailError.value = ''
    try {
      const result = await request.get(`/windows/rdp/${id}`)
      if (current()) info.value = result
    } catch (e) {
      if (current()) detailError.value = e.response?.data?.message || '无法读取连接信息'
      throw e
    }
  })
}, {immediate:true})
async function download() {
  if (!info.value || downloading.value) return
  downloading.value = true
  const at = version
  try {
    const file = await request.get(`/windows/rdp/${route.params.resourceId}/file`, {responseType:'blob'})
    if (at !== version) return
    const link = document.createElement('a')
    link.href = URL.createObjectURL(file); link.download = info.value.filename
    document.body.appendChild(link); link.click(); link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  } catch { ElMessage.error('RDP 文件下载失败') }
  finally { if (at === version) downloading.value = false }
}
</script>
<style scoped>
.rdp-page { display: grid; gap: 16px; min-width: 0; }
.rdp-actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 16px 0; }
.rdp-actions a { color: var(--color-primary-light); }
iframe { display: block; width: 100%; height: 68dvh; border: 1px solid var(--border-color); }
</style>
